# Работа без опыта | Вакансии и резюме

Telegram-канал **@rabota_bez_opyta_by** и бот **@rabotabezopyta_news_bot**:
автопостинг вакансий без опыта и без требований к образованию по всей Беларуси,
а также приём резюме и вакансий через администратора.

Работает на GitHub Actions: бот крутится в job'е почти час, опрашивает Telegram
через `getUpdates` и раз в `FETCH_INTERVAL_MINUTES` публикует новые вакансии.

## Источники

- **rabota.by** — поиск: вся Беларусь, `noExperience`, `not_required_or_not_specified`,
  сортировка по дате публикации;
- **praca.by** — категории «Работа без опыта» и «Разовая работа», с проверкой
  требований к образованию на странице вакансии;
- **joblab.by** — свежие вакансии с главной, с проверкой опыта и образования
  по описанию страницы.

Дубликаты между сайтами отсекаются по отпечатку «название + компания + город».
Источники чередуются, а лимит постов за цикл делится между ними, чтобы канал
не заполнялся вакансиями только с одного сайта. У зарплат praca.by отбрасываются
длинные пояснения в скобках.

## Формат постов

Автоматические вакансии:

```
#вакансия #Минск

Название вакансии
🏢 Компания
💰 Зарплата
🕒 Занятость
📍 Город

🔗 Открыть вакансию · rabota.by
```

Резюме и ручные вакансии от администратора:

- `/vacancy Минск` + текст → `#вакансия #Минск`
- `/resume Минск` + текст → `#резюме #Минск`

Город в теге нормализуется: пробелы и дефисы заменяются на `_`
(например, `Старые Дороги` → `#Старые_Дороги`).

## Кнопки и навигация

- Под каждым постом одна кнопка — «Разместить объявление» (открывает чат с
  администратором). Ссылка на саму вакансию находится в тексте поста
  (`🔗 Открыть вакансию · rabota.by`).
- В канале закреплена навигация с кнопками городов и поиском по тегам
  `#вакансия` / `#резюме`.
- Правила и описание канала, описание и команды бота обновляются скриптами
  `scripts/update_descriptions.py` и `scripts/post_navigation.py`.
- Уже опубликованные посты можно дозаполнить кнопками через
  `scripts/refresh_post_buttons.py` (идемпотентно). Для скриптов с Telethon
  нужен локальный `userbot.session` в `TG_SECRETS_DIR` и пакет `telethon`.

## Правила и размещение

Правила опубликованы и закреплены в канале. Пользователи не могут писать в канал
напрямую: для размещения вакансии или резюме они пишут администратору
**@arealon_dark**. Бот в личке с обычным пользователем отвечает, куда обращаться.

## Локальный запуск

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# один dry-run цикл без отправки
TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python -m app.run --dry-run

# один реальный цикл (до 2 вакансий)
TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python -m app.run --once

# опубликовать и закрепить правила / навигацию
TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/post_rules.py
TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/post_navigation.py

# обновить описания канала и бота
TG_SECRETS_DIR=~/.config/opencode/tg-autolenta2 python scripts/update_descriptions.py
```

Секреты лежат в `~/.config/opencode/tg-autolenta2/.env` (шаблон — `.env.example`).

## GitHub Actions

Workflow `.github/workflows/rabota.yml` запускается каждый час и крутит бота
`LOOP_MINUTES=58` минут. Нужные GitHub Secrets:

- `BOT_TOKEN`
- `CHANNEL_ID`
- `ADMIN_ID`
- `ADMIN_USERNAME` (необязательно, по умолчанию `arealon_dark`)
- `CHANNEL_USERNAME` (необязательно, по умолчанию `rabota_bez_opyta_by`)

Состояние (`state/seen.json`: увиденные ключи вакансий и `update_offset`)
и статический лендинг (`docs/`) собираются и коммитятся обратно в репозиторий
после каждого запуска. Сайт публикуется через GitHub Pages из папки `/docs`
ветки `main`: https://noovosadovpavel.github.io/rabota-bez-opyta/

## SEO-лендинг (GitHub Pages)

Лендинг генерируется скриптом `scripts/build_site.py` в папку `docs/`:

- главная страница с витриной последних вакансий из `https://t.me/s/rabota_bez_opyta_by`;
- 15 страниц городов (`docs/<город>/index.html`) с уникальными текстами и FAQ;
- `robots.txt`, `sitemap.xml`, `404.html`, JSON-LD, Open Graph, favicon;
- статические стили и скрипты в `docs/assets/`, шрифты хранятся локально.

Сборка запускается автоматически каждый час в GitHub Actions после публикации
вакансий. Если Telegram-витрина временно недоступна, скрипт не меняет уже
собранный сайт. Локально:

```bash
python scripts/build_site.py
python -m http.server 8123 --directory docs
```

В настройках репозитория GitHub Pages должен быть включён режим «Deploy from a
branch»: ветка `main`, папка `/docs`.
