"""Модель вакансии и общие текстовые утилиты."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

_SPACES = re.compile(r"\s+")


def clean_text(value: str) -> str:
    return _SPACES.sub(" ", (value or "").replace("\xa0", " ")).strip()


@dataclass
class Vacancy:
    key: str
    source: str
    title: str
    company: str
    city: str
    salary: str
    employment: str
    link: str
    published_ts: float = 0.0
    description: str = ""
    needs_detail: bool = False

    @property
    def fingerprint(self) -> str:
        """Отпечаток для дедупликации одной вакансии с разных сайтов."""
        raw = "|".join(
            (
                clean_text(self.title).lower(),
                clean_text(self.company).lower(),
                clean_text(self.city).lower(),
            )
        )
        return "fp:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def format_number(value: float | int) -> str:
    number = int(round(float(value)))
    return f"{number:,}".replace(",", " ")


def format_salary(compensation: dict | None) -> str:
    if not compensation:
        return ""
    currency = {
        "BYR": "руб.",
        "RUR": "₽",
        "RUB": "₽",
        "USD": "$",
        "EUR": "€",
    }.get(str(compensation.get("currencyCode", "")), str(compensation.get("currencyCode", "")))
    frm = compensation.get("from") or compensation.get("perModeFrom")
    to = compensation.get("to") or compensation.get("perModeTo")
    if frm and to and float(frm) != float(to):
        text = f"от {format_number(frm)} до {format_number(to)} {currency}".strip()
    elif frm:
        text = f"от {format_number(frm)} {currency}".strip()
    elif to:
        text = f"до {format_number(to)} {currency}".strip()
    else:
        return "по договорённости"
    return text
