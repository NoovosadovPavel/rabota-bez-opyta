"""Состояние бота: опубликованные ключи и offset обновлений Telegram."""

from __future__ import annotations

import json
import os
from pathlib import Path


class SeenStore:
    """Упорядоченный набор ключей: новые в конце, старые вытесняются по лимиту."""

    def __init__(self, keys: list[str]) -> None:
        self.keys: list[str] = list(dict.fromkeys(x for x in keys if x))
        self._set: set[str] = set(self.keys)

    def __contains__(self, key: str) -> bool:
        return key in self._set

    def __len__(self) -> int:
        return len(self.keys)

    def add(self, key: str) -> None:
        if key and key not in self._set:
            self._set.add(key)
            self.keys.append(key)


def load_state(path: str) -> tuple[SeenStore, int]:
    file = Path(path)
    if not file.exists():
        return SeenStore([]), 0
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return SeenStore([]), 0

    if isinstance(data, dict):
        raw_keys = data.get("seen", [])
        offset = int(data.get("update_offset", 0) or 0)
    elif isinstance(data, list):
        raw_keys, offset = data, 0
    else:
        raw_keys, offset = [], 0
    if not isinstance(raw_keys, list):
        raw_keys = []
    return SeenStore([str(x) for x in raw_keys if isinstance(x, str)]), offset


def save_state(path: str, store: SeenStore, update_offset: int, limit: int) -> None:
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    keys = store.keys[-limit:] if limit > 0 else store.keys
    payload = {"seen": keys, "update_offset": int(update_offset)}
    tmp = file.with_suffix(file.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, file)
