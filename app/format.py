"""Формирование HTML-постов для Telegram."""

from __future__ import annotations

import html
import re

from .models import Vacancy, clean_text


def escape(text: str) -> str:
    return html.escape(text or "", quote=False)


def city_hashtag(city: str) -> str:
    city = clean_text(city)
    # Для тега оставляем буквы/цифры/подчёркивания; пробелы и дефисы -> "_".
    tag = re.sub(r"[^\w]+", "_", city, flags=re.UNICODE).strip("_")
    if not tag:
        tag = "Беларусь"
    return f"#{tag}"


def vacancy_tags(city: str) -> str:
    return f"#вакансия {city_hashtag(city)}"


def resume_tags(city: str) -> str:
    return f"#резюме {city_hashtag(city)}"


def make_vacancy_post(item: Vacancy) -> str:
    lines = [vacancy_tags(item.city), "", f"<b>{escape(clean_text(item.title))}</b>"]
    if item.company:
        lines.append(f"🏢 {escape(clean_text(item.company))}")
    if item.salary:
        lines.append(f"💰 {escape(clean_text(item.salary))}")
    if item.employment:
        lines.append(f"🕒 {escape(clean_text(item.employment))}")
    if item.city:
        lines.append(f"📍 {escape(clean_text(item.city))}")
    if item.description:
        desc = clean_text(item.description)
        if len(desc) > 350:
            desc = desc[:350].rsplit(" ", 1)[0].rstrip(",.;:—- ") + "…"
        lines += ["", escape(desc)]
    if item.link:
        lines += ["", f'🔗 <a href="{escape(item.link)}">Открыть вакансию</a> · {escape(item.source)}']
    return "\n".join(lines)


def make_admin_post(kind: str, city: str, body: str) -> str:
    tags = vacancy_tags(city) if kind == "vacancy" else resume_tags(city)
    body = (body or "").strip()
    if not body:
        return tags
    return f"{tags}\n\n{escape(body)}"


def make_post_keyboard(admin_username: str) -> dict:
    """Одна кнопка под постом: переход к администратору для размещения."""
    return {
        "inline_keyboard": [
            [
                {
                    "text": "Разместить объявление",
                    "url": f"https://t.me/{admin_username.lstrip('@')}",
                }
            ]
        ]
    }
