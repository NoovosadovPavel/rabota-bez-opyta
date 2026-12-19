#!/usr/bin/env python3
"""Обновляет кнопки уже опубликованных постов канала (идемпотентно).

Схема кнопок:
- под вакансиями и резюме — только «Разместить объявление» (ссылка на админа),
  ссылка на саму вакансию остаётся в тексте поста;
- в навигационном посте — кнопки городов, «Все вакансии», «Резюме»
  и «Разместить объявление»;
- в закреплённых правилах — «Навигация по каналу» и «Разместить объявление».

Запуск: TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/refresh_post_buttons.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_config  # noqa: E402
from app.format import make_post_keyboard  # noqa: E402
from app.navigation import make_navigation_keyboard  # noqa: E402
from app.sources import USER_AGENT  # noqa: E402
from app.telegram import edit_message_reply_markup  # noqa: E402

ADMIN_LABEL = "Разместить объявление"


def _buttons(message) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    markup = getattr(message, "reply_markup", None)
    for row in getattr(markup, "rows", None) or []:
        for button in row.buttons:
            url = getattr(getattr(button, "type", None), "url", "") or ""
            result.append((getattr(button, "text", "") or "", url))
    return result


def _flatten(keyboard: dict) -> list[tuple[str, str]]:
    return [
        (button["text"], button["url"])
        for row in keyboard.get("inline_keyboard", [])
        for button in row
    ]


async def main() -> None:
    cfg = load_config()
    secrets_dir = Path(
        os.getenv(
            "TG_SECRETS_DIR", str(Path.home() / ".config/opencode/tg-autolenta2")
        )
    ).expanduser()
    session_file = secrets_dir / "userbot.session"
    if not session_file.exists():
        raise SystemExit("Нет userbot.session — обновление существующих постов пропущено.")

    from telethon import TelegramClient
    from telethon.sessions import StringSession

    telethon = TelegramClient(
        StringSession(session_file.read_text().strip()),
        int(os.environ["TG_API_ID"]),
        os.environ["TG_API_HASH"],
    )
    await telethon.connect()

    admin_keyboard = make_post_keyboard(cfg.admin_username)
    admin_url = f"https://t.me/{cfg.admin_username.lstrip('@')}"

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        try:
            entity = await telethon.get_entity(f"@{cfg.channel_username}")
            messages = [m async for m in telethon.iter_messages(entity, limit=300)]
            nav_id = next(
                (
                    m.id
                    for m in messages
                    if "🧭 Навигация по каналу" in (m.message or "")
                ),
                None,
            )
            updated = 0
            for message in reversed(messages):
                text = message.message or ""
                current = _buttons(message)

                if "🧭 Навигация по каналу" in text:
                    keyboard = make_navigation_keyboard(
                        cfg.channel_username, cfg.admin_username
                    )
                elif "📌 Правила канала" in text:
                    row = []
                    if nav_id:
                        row.append(
                            {
                                "text": "Навигация по каналу",
                                "url": f"https://t.me/{cfg.channel_username}/{nav_id}",
                            }
                        )
                    row.append({"text": ADMIN_LABEL, "url": admin_url})
                    keyboard = {"inline_keyboard": [row]}
                elif current or (text.startswith("#вакансия") or text.startswith("#резюме")):
                    keyboard = admin_keyboard
                else:
                    continue

                if _flatten(keyboard) == current:
                    continue
                await edit_message_reply_markup(
                    client,
                    cfg.bot_token,
                    cfg.channel_id,
                    message.id,
                    keyboard,
                )
                updated += 1
                print(f"Обновлены кнопки поста {message.id}: {[t for t, _ in _flatten(keyboard)][:3]}")
            print(f"Готово: обновлено постов — {updated}")
        finally:
            await telethon.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
