#!/usr/bin/env python3
"""Переименовывает канал и обновляет описание/ботов.

Запуск: TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/rename_channel.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_config  # noqa: E402
from app.descriptions import CHANNEL_TITLE  # noqa: E402


async def rename_channel(channel_username: str, title: str) -> None:
    secrets_dir = Path(
        os.getenv(
            "TG_SECRETS_DIR", str(Path.home() / ".config/opencode/tg-autolenta2")
        )
    ).expanduser()
    session_file = secrets_dir / "userbot.session"
    if not session_file.exists():
        raise SystemExit("Нет userbot.session — переименование пропущено.")

    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.tl.functions.channels import EditTitleRequest

    client = TelegramClient(
        StringSession(session_file.read_text().strip()),
        int(os.environ["TG_API_ID"]),
        os.environ["TG_API_HASH"],
    )
    await client.connect()
    try:
        entity = await client.get_entity(f"@{channel_username}")
        if entity.title == title:
            print(f"Канал уже называется «{title}».")
            return
        await client(EditTitleRequest(channel=entity, title=title))
        print(f"Канал переименован: «{entity.title}» → «{title}».")
    finally:
        await client.disconnect()


async def main() -> None:
    cfg = load_config()
    await rename_channel(cfg.channel_username, CHANNEL_TITLE)


if __name__ == "__main__":
    asyncio.run(main())
