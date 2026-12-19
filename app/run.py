"""Точка входа: бот + автопостинг вакансий."""

from __future__ import annotations

import argparse
import asyncio
import logging

import httpx

from .bot import BotApp
from .config import load_config
from .sources import USER_AGENT
from .store import load_state


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Работа без опыта: автопостинг вакансий и резюме в Telegram"
    )
    parser.add_argument("--once", action="store_true", help="один цикл и выход")
    parser.add_argument(
        "--dry-run", action="store_true", help="не отправлять сообщения в Telegram"
    )
    parser.add_argument(
        "--max-posts", type=int, default=None, help="лимит вакансий за цикл"
    )
    parser.add_argument(
        "--loop-minutes", type=int, default=None, help="переопределить время работы"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    cfg = load_config(require_telegram=not args.dry_run)
    if args.loop_minutes is not None:
        from dataclasses import replace

        cfg = replace(cfg, loop_minutes=args.loop_minutes)

    async def _run() -> None:
        store, offset = load_state(cfg.state_file)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(cfg.request_timeout, connect=15.0),
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            app = BotApp(cfg, client, store, offset, dry_run=args.dry_run)
            if args.once or args.dry_run:
                await app.run_once(max_posts=args.max_posts)
            else:
                await app.run_loop(
                    loop_minutes=cfg.loop_minutes,
                    fetch_interval_minutes=cfg.fetch_interval_minutes,
                )

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        logging.getLogger("rabota").info("Остановлено вручную")


if __name__ == "__main__":
    main()
