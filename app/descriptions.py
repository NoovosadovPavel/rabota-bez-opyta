"""Описания канала и бота (обновляются скриптом scripts/update_descriptions.py)."""

from __future__ import annotations

CHANNEL_TITLE = "Работа без опыта в Беларуси | Вакансии и резюме"

CHANNEL_ABOUT = (
    "Работа без опыта и без диплома по всей Беларуси. Свежие вакансии каждый день. "
    "Резюме и размещение — через @arealon_dark. "
    "Лендинг: https://noovosadovopavel.github.io/rabota-bez-opyta/ "
    "#Минск #Гомель #Брест #Витебск #Гродно #Могилев"
)

BOT_DESCRIPTION = (
    f"Канал «{CHANNEL_TITLE}»: свежие вакансии без опыта "
    "и без требований к образованию по всей Беларуси. Резюме и размещение "
    "вакансий — через администратора @arealon_dark. "
    "Лендинг: https://noovosadovopavel.github.io/rabota-bez-opyta/ "
    "Канал: @rabota_bez_opyta_by"
)

BOT_SHORT_DESCRIPTION = (
    "Вакансии без опыта и без диплома по Беларуси. Лендинг в профиле. Размещение — @arealon_dark."
)

BOT_COMMANDS = [
    {"command": "start", "description": "Правила и помощь"},
]
