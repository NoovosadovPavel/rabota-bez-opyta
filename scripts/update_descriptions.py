#!/usr/bin/env python3
"""Обновляет описание канала (через аккаунт-админа) и описания бота.

Запуск: TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/update_descriptions.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_config  # noqa: E402
from app.descriptions import (  # noqa: E402
    BOT_COMMANDS,
    BOT_DESCRIPTION,
    BOT_SHORT_DESCRIPTION,
    CHANNEL_ABOUT,
)
from app.sources import USER_AGENT  # noqa: E402
from app.telegram import (  # noqa: E402
    set_my_commands,
    set_my_description,
    set_my_short_description,
)


async def update_channel_about(channel_username: str) -> None:
    secrets_dir = Path(
        os.getenv(
            "TG_SECRETS_DIR", str(Path.home() / ".config/opencode/tg-autolenta2")
        )
    ).expanduser()
    session_file = secrets_dir / "userbot.session"
    api_id = os.getenv("TG_API_ID", "").strip()
    api_hash = os.getenv("TG_API_HASH", "").strip()
    if not session_file.exists() or not api_id or not api_hash:
        print("Нет userbot.session / TG_API_ID / TG_API_HASH — описание канала пропущено.")
        return

    from telethon import TelegramClient
    from telethon.errors import ChatAboutNotModifiedError
    from telethon.sessions import StringSession
    from telethon.tl.functions.messages import EditChatAboutRequest

    client = TelegramClient(
        StringSession(session_file.read_text().strip()),
        int(api_id),
        api_hash,
    )
    await client.connect()
    try:
        if not await client.is_user_authorized():
            print("Сессия аккаунта не авторизована — описание канала пропущено.")
            return
        entity = await client.get_entity(f"@{channel_username}")
        try:
            await client(EditChatAboutRequest(peer=entity, about=CHANNEL_ABOUT))
            print("Описание канала обновлено.")
        except ChatAboutNotModifiedError:
            print("Описание канала уже актуально.")
    finally:
        await client.disconnect()


async def update_bot_descriptions(bot_token: str) -> None:
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        await set_my_description(client, bot_token, BOT_DESCRIPTION)
        await set_my_short_description(client, bot_token, BOT_SHORT_DESCRIPTION)
        await set_my_commands(client, bot_token, BOT_COMMANDS)
    print("Описания и команды бота обновлены.")


async def main() -> None:
    cfg = load_config()
    await update_channel_about(cfg.channel_username)
    await update_bot_descriptions(cfg.bot_token)


if __name__ == "__main__":
    asyncio.run(main())
