"""Формирование HTML-постов для Telegram."""

from __future__ import annotations

import html
import re
from urllib.parse import quote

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


def channel_post_url(channel_username: str, message_id: int = 0) -> str:
    base = f"https://t.me/{channel_username.lstrip('@')}"
    return f"{base}/{message_id}" if message_id else base


def share_link(post_url: str, text: str = "") -> str:
    params = f"url={quote(post_url, safe='')}"
    if text:
        params += f"&text={quote(text, safe='')}"
    return f"https://t.me/share/url?{params}"


def make_post_keyboard(
    *,
    channel_username: str,
    admin_username: str,
    message_id: int = 0,
    vacancy_url: str = "",
    share_text: str = "",
) -> dict:
    rows: list[list[dict[str, str]]] = []
    if vacancy_url:
        rows.append([{"text": "Открыть вакансию", "url": vacancy_url}])
    rows.append(
        [
            {
                "text": "Поделиться",
                "url": share_link(
                    channel_post_url(channel_username, message_id), share_text
                ),
            },
            {
                "text": "Разместить объявление",
                "url": f"https://t.me/{admin_username.lstrip('@')}",
            },
        ]
    )
    return {"inline_keyboard": rows}
