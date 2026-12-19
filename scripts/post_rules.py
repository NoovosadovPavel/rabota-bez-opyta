#!/usr/bin/env python3
"""Публикует правила канала и закрепляет их в шапке.

Запуск: TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/post_rules.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_config  # noqa: E402
from app.rules import RULES_TEXT  # noqa: E402
from app.sources import USER_AGENT  # noqa: E402
from app.telegram import (  # noqa: E402
    pin_chat_message,
    send_message,
    set_my_commands,
    set_my_description,
)


async def main() -> None:
    cfg = load_config()
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        result = await send_message(
            client,
            cfg.bot_token,
            cfg.channel_id,
            RULES_TEXT,
            disable_notification=True,
        )
        message_id = int(result.get("message_id", 0))
        await pin_chat_message(
            client, cfg.bot_token, cfg.channel_id, message_id
        )
        await set_my_description(
            client,
            cfg.bot_token,
            "Бот канала «Работа без опыта | Вакансии и резюме». "
            f"Размещение вакансий и резюме — через администратора @{cfg.admin_username}.",
        )
        await set_my_commands(
            client,
            cfg.bot_token,
            [
                {"command": "start", "description": "Правила и помощь"},
            ],
        )
    print(f"Правила опубликованы и закреплены: https://t.me/{cfg.channel_username}/{message_id}")


if __name__ == "__main__":
    asyncio.run(main())
