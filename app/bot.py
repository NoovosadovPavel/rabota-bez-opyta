"""Логика Telegram-бота: приём админ-постов и автопубликация вакансий."""

from __future__ import annotations

import asyncio
import logging
import math
import time

import httpx

from .config import Config
from .format import make_admin_post, make_post_keyboard, make_vacancy_post
from .models import clean_text
from .rules import ADMIN_HELP, USER_REPLY
from .sources import enrich_praca, fetch_all
from .store import SeenStore, save_state
from .telegram import (
    TelegramError,
    delete_webhook,
    edit_message_reply_markup,
    get_updates,
    send_message,
    send_photo,
)

log = logging.getLogger("rabota")

COMMANDS = {
    "vacancy": "vacancy",
    "вакансия": "vacancy",
    "resume": "resume",
    "резюме": "resume",
}


def parse_admin_post(text: str) -> tuple[str, str, str] | None:
    """Разбирает '/vacancy Минск' + текст на следующей строке."""
    lines = (text or "").strip().splitlines()
    if not lines:
        return None
    first = lines[0].strip()
    parts = first.split(maxsplit=1)
    if not parts:
        return None
    cmd = parts[0].lstrip("/").split("@", 1)[0].lower()
    if cmd not in COMMANDS:
        return None
    city = parts[1].strip().lstrip("#").strip() if len(parts) > 1 else ""
    body = "\n".join(lines[1:]).strip()
    return COMMANDS[cmd], city, body


class BotApp:
    def __init__(
        self,
        cfg: Config,
        client: httpx.AsyncClient,
        store: SeenStore,
        offset: int = 0,
        *,
        dry_run: bool = False,
    ) -> None:
        self.cfg = cfg
        self.client = client
        self.store = store
        self.offset = offset
        self.dry_run = dry_run

    # ---- helpers ---------------------------------------------------------

    def _save(self) -> None:
        save_state(self.cfg.state_file, self.store, self.offset, self.cfg.max_seen)

    def _channel_link(self, message_id: int) -> str:
        if self.cfg.channel_username:
            return f"https://t.me/{self.cfg.channel_username}/{message_id}"
        return f"https://t.me/c/{self.cfg.channel_id.lstrip('-').replace('100', '', 1)}/{message_id}"

    def _post_keyboard(
        self,
        message_id: int = 0,
        *,
        vacancy_url: str = "",
        share_text: str = "",
    ) -> dict:
        return make_post_keyboard(
            channel_username=self.cfg.channel_username,
            admin_username=self.cfg.admin_username,
            message_id=message_id,
            vacancy_url=vacancy_url,
            share_text=share_text,
        )

    async def _decorate_post(
        self,
        message_id: int,
        *,
        vacancy_url: str = "",
        share_text: str = "",
    ) -> None:
        """Обновляет кнопки поста, подставляя точную ссылку на него."""
        if not message_id:
            return
        try:
            await edit_message_reply_markup(
                self.client,
                self.cfg.bot_token,
                self.cfg.channel_id,
                message_id,
                self._post_keyboard(
                    message_id, vacancy_url=vacancy_url, share_text=share_text
                ),
            )
        except TelegramError as e:
            log.warning("Не удалось обновить кнопки поста %s: %s", message_id, e)

    async def _publish_admin_post(self, message: dict) -> None:
        text = message.get("text") or message.get("caption") or ""
        parsed = parse_admin_post(text)
        if not parsed:
            await send_message(
                self.client,
                self.cfg.bot_token,
                message["chat"]["id"],
                ADMIN_HELP,
            )
            return
        kind, city, body = parsed
        reply_to = message["chat"]["id"]
        if not city:
            await send_message(
                self.client,
                self.cfg.bot_token,
                reply_to,
                "Укажите город в первой строке, например:\n"
                "<code>/vacancy Минск</code>\nТекст объявления...",
            )
            return

        share_text = (
            f"Вакансия — {city}" if kind == "vacancy" else f"Резюме — {city}"
        )
        initial_keyboard = self._post_keyboard(0, share_text=share_text)
        photos = message.get("photo") or []
        if photos:
            if len(body) > 850:
                body = body[:850].rsplit(" ", 1)[0] + "…"
            post = make_admin_post(kind, city, body)
            result = await send_photo(
                self.client,
                self.cfg.bot_token,
                self.cfg.channel_id,
                photos[-1]["file_id"],
                post,
                reply_markup=initial_keyboard,
            )
        else:
            if not body:
                await send_message(
                    self.client,
                    self.cfg.bot_token,
                    reply_to,
                    "Добавьте текст объявления после первой строки.",
                )
                return
            post = make_admin_post(kind, city, body)
            result = await send_message(
                self.client,
                self.cfg.bot_token,
                self.cfg.channel_id,
                post,
                reply_markup=initial_keyboard,
            )

        message_id = int(result.get("message_id", 0))
        await self._decorate_post(message_id, share_text=share_text)
        link = self._channel_link(message_id)
        await send_message(
            self.client,
            self.cfg.bot_token,
            reply_to,
            f"Опубликовано: {link}",
        )
        log.info("Админ-пост опубликован: %s (%s)", city, kind)

    async def _handle_message(self, message: dict) -> None:
        chat = message.get("chat") or {}
        if chat.get("type") != "private":
            return
        user = message.get("from") or {}
        user_id = int(user.get("id") or 0)
        chat_id = int(chat.get("id") or 0)
        text = (message.get("text") or message.get("caption") or "").strip()

        if user_id == self.cfg.admin_id:
            cmd = ""
            if text:
                cmd = text.split()[0].lstrip("/").split("@", 1)[0].lower()
            if cmd in ("start", "help"):
                await send_message(
                    self.client, self.cfg.bot_token, chat_id, ADMIN_HELP
                )
                return
            if cmd in COMMANDS:
                await self._publish_admin_post(message)
                return
            await send_message(self.client, self.cfg.bot_token, chat_id, ADMIN_HELP)
            return

        # Обычный пользователь: отправляем к администратору.
        reply = USER_REPLY.format(
            admin=self.cfg.admin_username, channel=self.cfg.channel_username
        )
        try:
            await send_message(self.client, self.cfg.bot_token, chat_id, reply)
        except TelegramError as e:
            log.warning("Не удалось ответить пользователю %s: %s", chat_id, e)

    async def handle_update(self, update: dict) -> None:
        message = update.get("message")
        if message:
            try:
                await self._handle_message(message)
            except Exception:  # noqa: BLE001
                log.exception("Ошибка обработки сообщения")
        self.offset = max(self.offset, int(update.get("update_id", 0)) + 1)

    async def poll(self, *, timeout: int = 20) -> int:
        try:
            updates = await get_updates(
                self.client,
                self.cfg.bot_token,
                offset=self.offset,
                timeout=timeout,
            )
        except TelegramError as e:
            log.warning("getUpdates: %s", e)
            return 0
        for update in updates:
            await self.handle_update(update)
        if updates:
            self._save()
        return len(updates)

    # ---- vacancies -------------------------------------------------------

    async def publish_new_vacancies(self, *, max_posts: int | None = None) -> int:
        limit = self.cfg.max_posts_per_cycle if max_posts is None else max_posts
        items, errors = await fetch_all(
            self.client, known_keys=set(self.store.keys)
        )
        for err in errors:
            log.warning("Источник недоступен: %s", err)

        now = time.time()
        max_age = self.cfg.max_age_hours * 3600
        posted = 0
        seen_before = len(self.store)

        active_sources = {item.source for item in items}
        per_source_cap = max(
            1, math.ceil(limit / max(1, len(active_sources)))
        )
        posted_by_source: dict[str, int] = {}

        for item in items:
            if posted >= limit:
                break
            if posted_by_source.get(item.source, 0) >= per_source_cap:
                continue
            if item.key in self.store:
                continue
            if item.fingerprint in self.store:
                self.store.add(item.key)
                continue
            if item.published_ts and now - item.published_ts > max_age:
                self.store.add(item.key)
                self.store.add(item.fingerprint)
                continue
            if not item.title or not item.link:
                self.store.add(item.key)
                continue
            if item.needs_detail:
                ok = await enrich_praca(self.client, item)
                if ok is None:
                    # Временная ошибка сети — попробуем в следующем цикле.
                    continue
                if not ok:
                    self.store.add(item.key)
                    self.store.add(item.fingerprint)
                    continue

            post = make_vacancy_post(item)
            if self.dry_run:
                log.info("[dry-run] %s\n%s", item.key, post)
                posted += 1
                posted_by_source[item.source] = (
                    posted_by_source.get(item.source, 0) + 1
                )
                continue
            share_text = f"{item.title} — {item.city}"
            try:
                result = await send_message(
                    self.client,
                    self.cfg.bot_token,
                    self.cfg.channel_id,
                    post,
                    reply_markup=self._post_keyboard(
                        0, vacancy_url=item.link, share_text=share_text
                    ),
                )
            except TelegramError as e:
                log.error("Не удалось опубликовать %s: %s", item.key, e)
                break
            message_id = int(result.get("message_id", 0))
            await self._decorate_post(
                message_id, vacancy_url=item.link, share_text=share_text
            )
            self.store.add(item.key)
            self.store.add(item.fingerprint)
            posted += 1
            posted_by_source[item.source] = (
                posted_by_source.get(item.source, 0) + 1
            )
            log.info("Опубликовано: [%s] %s — %s", item.source, item.title, item.city)
            await asyncio.sleep(1.1)

        if posted:
            log.info("Цикл: опубликовано %d вакансий", posted)
        elif len(self.store) == seen_before:
            log.info("Новых подходящих вакансий нет")
        self._save()
        return posted

    # ---- startup / loops -------------------------------------------------

    async def start(self) -> None:
        try:
            await delete_webhook(self.client, self.cfg.bot_token)
        except TelegramError as e:
            log.warning("deleteWebhook: %s", e)

    async def run_once(self, *, max_posts: int | None = None) -> None:
        await self.start()
        await self.poll(timeout=0)
        await self.publish_new_vacancies(max_posts=max_posts)
        self._save()

    async def run_loop(
        self, *, loop_minutes: int, fetch_interval_minutes: int
    ) -> None:
        await self.start()
        deadline = time.monotonic() + loop_minutes * 60
        next_fetch = 0.0
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now >= next_fetch:
                await self.publish_new_vacancies()
                next_fetch = time.monotonic() + fetch_interval_minutes * 60
                continue
            wait = int(max(1, min(20, next_fetch - time.monotonic())))
            await self.poll(timeout=wait)
        self._save()
