"""Навигационный пост канала: кнопки городов и поиск по тегам."""

from __future__ import annotations

from urllib.parse import quote

CITY_TAGS = (
    "Минск",
    "Гомель",
    "Брест",
    "Витебск",
    "Гродно",
    "Могилев",
    "Бобруйск",
    "Барановичи",
    "Борисов",
    "Пинск",
    "Орша",
    "Мозырь",
    "Солигорск",
    "Молодечно",
    "Полоцк",
)


def channel_search_url(channel_username: str, hashtag: str) -> str:
    """Ссылка на публичную витрину канала с поиском по хештегу.

    Формат t.me/<канал>?q=... приложения Telegram игнорируют (открывают
    канал без поиска), а t.me/s/<канал>?q=... открывает витрину с фильтром.
    """
    channel = channel_username.lstrip("@")
    tag = hashtag if hashtag.startswith("#") else f"#{hashtag}"
    return f"https://t.me/s/{channel}?q={quote(tag, safe='')}"


def make_navigation_keyboard(channel_username: str, admin_username: str) -> dict:
    rows: list[list[dict[str, str]]] = []
    for index in range(0, len(CITY_TAGS), 3):
        row = [
            {"text": city, "url": channel_search_url(channel_username, city)}
            for city in CITY_TAGS[index : index + 3]
        ]
        rows.append(row)
    rows.append(
        [
            {
                "text": "Все вакансии",
                "url": channel_search_url(channel_username, "вакансия"),
            },
            {
                "text": "Резюме",
                "url": channel_search_url(channel_username, "резюме"),
            },
        ]
    )
    rows.append(
        [
            {
                "text": "Разместить объявление",
                "url": f"https://t.me/{admin_username.lstrip('@')}",
            }
        ]
    )
    return {"inline_keyboard": rows}


def make_navigation_post(admin_username: str) -> str:
    admin = admin_username.lstrip("@")
    return (
        "<b>🧭 Навигация по каналу</b>\n\n"
        "Здесь только вакансии без опыта и без требований к образованию "
        "по всей Беларуси.\n\n"
        "<b>Поиск по тегам</b>\n"
        "• #вакансия — свежие вакансии\n"
        "• #резюме — резюме соискателей\n"
        "• #Город — вакансии и резюме в вашем городе\n\n"
        "Нажмите нужный город на кнопках ниже. Для остальных городов "
        "используйте поиск по хештегу, например #Старые_Дороги.\n\n"
        "<b>Разместить вакансию или резюме</b>\n"
        f"Нажмите «Разместить объявление» или напишите администратору: @{admin}\n"
        "Правила канала закреплены в шапке."
    )
