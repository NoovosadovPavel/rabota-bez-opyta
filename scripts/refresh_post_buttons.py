#!/usr/bin/env python3
"""Обновляет кнопки уже опубликованных постов канала (идемпотентно).

- переименовывает старую кнопку «Написать админу» в «Разместить объявление»;
- вакансиям добавляет «Поделиться» и «Разместить объявление» с точной ссылкой на пост;
- закреплённым правилам добавляет кнопки «Навигация» и «Разместить объявление».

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

OLD_ADMIN_LABEL = "Написать админу"
ADMIN_LABEL = "Разместить объявление"


def _buttons(message) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    markup = getattr(message, "reply_markup", None)
    for row in getattr(markup, "rows", None) or []:
        for button in row.buttons:
            url = getattr(getattr(button, "type", None), "url", "") or ""
            result.append((getattr(button, "text", "") or "", url))
    return result


def _renamed_keyboard(message) -> dict | None:
    """Возвращает клавиатуру с переименованной старой кнопкой или None."""
    markup = getattr(message, "reply_markup", None)
    rows: list[list[dict[str, str]]] = []
    changed = False
    for row in getattr(markup, "rows", None) or []:
        new_row: list[dict[str, str]] = []
        for button in row.buttons:
            label = getattr(button, "text", "") or ""
            url = getattr(getattr(button, "type", None), "url", "") or ""
            if label == OLD_ADMIN_LABEL:
                label = ADMIN_LABEL
                changed = True
            if url:
                new_row.append({"text": label, "url": url})
        if new_row:
            rows.append(new_row)
    if not changed:
        return None
    return {"inline_keyboard": rows}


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

    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        try:
            entity = await telethon.get_entity(f"@{cfg.channel_username}")
            messages = [m async for m in telethon.iter_messages(entity, limit=200)]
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
                labels = {label for label, _ in _buttons(message)}

                renamed = _renamed_keyboard(message)
                if renamed is not None:
                    await edit_message_reply_markup(
                        client,
                        cfg.bot_token,
                        cfg.channel_id,
                        message.id,
                        renamed,
                    )
                    updated += 1
                    print(f"Переименована кнопка в посте {message.id}")
                    continue

                if "Поделиться" in labels and ADMIN_LABEL in labels:
                    continue

                if "🧭 Навигация по каналу" in text:
                    keyboard = make_navigation_keyboard(
                        cfg.channel_username, cfg.admin_username
                    )
                elif "📌 Правила канала" in text and ADMIN_LABEL not in labels:
                    row = []
                    if nav_id:
                        row.append(
                            {
                                "text": "Навигация по каналу",
                                "url": f"https://t.me/{cfg.channel_username}/{nav_id}",
                            }
                        )
                    row.append(
                        {
                            "text": ADMIN_LABEL,
                            "url": f"https://t.me/{cfg.admin_username}",
                        }
                    )
                    keyboard = {"inline_keyboard": [row]}
                else:
                    vacancy_url = next(
                        (
                            url
                            for label, url in _buttons(message)
                            if label == "Открыть вакансию" and url
                        ),
                        "",
                    )
                    if not vacancy_url:
                        continue
                    lines = text.splitlines()
                    title = lines[2].strip() if len(lines) > 2 else ""
                    city = ""
                    if lines and lines[0].startswith("#вакансия "):
                        city = lines[0].split(maxsplit=1)[1].lstrip("#").replace(
                            "_", " "
                        )
                    share_text = f"{title} — {city}" if title and city else title
                    keyboard = make_post_keyboard(
                        channel_username=cfg.channel_username,
                        admin_username=cfg.admin_username,
                        message_id=message.id,
                        vacancy_url=vacancy_url,
                        share_text=share_text,
                    )

                await edit_message_reply_markup(
                    client,
                    cfg.bot_token,
                    cfg.channel_id,
                    message.id,
                    keyboard,
                )
                updated += 1
                print(f"Обновлены кнопки поста {message.id}")
            print(f"Готово: обновлено постов — {updated}")
        finally:
            await telethon.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
