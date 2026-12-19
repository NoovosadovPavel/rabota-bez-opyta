#!/usr/bin/env python3
"""Публикует и закрепляет навигационный пост с кнопками городов.

Запуск: TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/post_navigation.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_config  # noqa: E402
from app.navigation import (  # noqa: E402
    make_navigation_keyboard,
    make_navigation_post,
)
from app.sources import USER_AGENT  # noqa: E402
from app.telegram import pin_chat_message, send_message  # noqa: E402


async def main() -> None:
    cfg = load_config()
    keyboard = make_navigation_keyboard(
        cfg.channel_username, cfg.admin_username
    )
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        result = await send_message(
            client,
            cfg.bot_token,
            cfg.channel_id,
            make_navigation_post(cfg.admin_username),
            reply_markup=keyboard,
            disable_notification=True,
        )
        message_id = int(result.get("message_id", 0))
        await pin_chat_message(client, cfg.bot_token, cfg.channel_id, message_id)
    print(
        f"Навигация опубликована и закреплена: "
        f"https://t.me/{cfg.channel_username}/{message_id}"
    )


if __name__ == "__main__":
    asyncio.run(main())
