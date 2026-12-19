"""Настройки из переменных окружения."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


def _load_local_env() -> None:
    """Локальный запуск: подхватываем .env из TG_SECRETS_DIR или из папки проекта."""
    secrets_dir = os.getenv("TG_SECRETS_DIR", "").strip()
    if secrets_dir:
        load_dotenv(Path(secrets_dir) / ".env")
    else:
        load_dotenv()


_load_local_env()


@dataclass(frozen=True)
class Config:
    bot_token: str
    channel_id: str
    admin_id: int
    admin_username: str = "arealon_dark"
    channel_username: str = "rabota_bez_opyta_by"
    state_file: str = "state/seen.json"
    max_posts_per_cycle: int = 2
    fetch_interval_minutes: int = 15
    loop_minutes: int = 58
    max_age_hours: float = 72.0
    max_seen: int = 5000
    request_timeout: float = 30.0


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    return float(raw) if raw else default


def load_config(*, require_telegram: bool = True) -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    channel = os.getenv("CHANNEL_ID", "").strip()
    admin_raw = os.getenv("ADMIN_ID", "").strip()
    if require_telegram and (not token or not channel or not admin_raw):
        raise SystemExit("Не заданы BOT_TOKEN, CHANNEL_ID и/или ADMIN_ID в окружении.")
    return Config(
        bot_token=token,
        channel_id=channel,
        admin_id=int(admin_raw) if admin_raw else 0,
        admin_username=os.getenv("ADMIN_USERNAME", "arealon_dark").strip().lstrip("@"),
        channel_username=os.getenv("CHANNEL_USERNAME", "rabota_bez_opyta_by")
        .strip()
        .lstrip("@"),
        state_file=os.getenv("STATE_FILE", "state/seen.json").strip(),
        max_posts_per_cycle=_int("MAX_POSTS_PER_CYCLE", 2),
        fetch_interval_minutes=_int("FETCH_INTERVAL_MINUTES", 15),
        loop_minutes=_int("LOOP_MINUTES", 58),
        max_age_hours=_float("MAX_AGE_HOURS", 72.0),
        max_seen=_int("MAX_SEEN", 5000),
        request_timeout=_float("REQUEST_TIMEOUT", 30.0),
    )
