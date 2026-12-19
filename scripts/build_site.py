#!/usr/bin/env python3
"""Собирает статический SEO-лендинг канала в docs/ для GitHub Pages.

Запуск: python scripts/build_site.py

- главная страница с витриной последних вакансий из t.me/s/<channel>;
- отдельные страницы городов с уникальными текстами и поиском по тегу;
- robots.txt, sitemap.xml, 404.html, JSON-LD, OG-теги.

Если витрину не удалось получить (сеть/Telegram), скрипт не трогает уже
собранные файлы и завершается успешно — на сайте остаётся прошлая версия.
"""

from __future__ import annotations

import html
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"

SITE_URL = "https://noovosadovpavel.github.io/rabota-bez-opyta/"
CHANNEL = "rabota_bez_opyta_by"
BOT = "rabotabezopyta_news_bot"
ADMIN = "arealon_dark"
CHANNEL_URL = f"https://t.me/{CHANNEL}"
BOT_URL = f"https://t.me/{BOT}"
ADMIN_URL = f"https://t.me/{ADMIN}"
RULES_URL = f"https://t.me/{CHANNEL}/2"
NAV_URL = f"https://t.me/{CHANNEL}/12"
CHANNEL_TITLE = "Работа без опыта в Беларуси | Вакансии и резюме"

MINSK_TZ = timezone(timedelta(hours=3))
MONTHS = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]

MAIN_TITLE = "Работа без опыта в Беларуси — вакансии и резюме | Telegram-канал"
MAIN_DESCRIPTION = (
    "Свежие вакансии без опыта и без диплома по всей Беларуси. Работа в Минске, "
    "Гомеле, Бресте и других городах. Telegram-канал «Работа без опыта в Беларуси»."
)

ARROW_SVG = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M7 17 17 7M8 7h9v9"/></svg>'
)
LOGO_MARK = (
    '<svg class="brand-mark" viewBox="0 0 64 64" aria-hidden="true">'
    '<rect width="64" height="64" rx="16" fill="#17160f"/>'
    '<path d="M32 9c1.6 12.4 10.6 21.4 23 23-12.4 1.6-21.4 10.6-23 23'
    '-1.6-12.4-10.6-21.4-23-23 12.4-1.6 21.4-10.6 23-23Z" fill="#ff5a1f"/>'
    '<circle cx="47.5" cy="16.5" r="5" fill="#d8f25a"/></svg>'
)


@dataclass(frozen=True)
class City:
    slug: str
    name: str
    in_city: str
    search_tag: str
    region: str
    region_adj: str
    tagline: str
    intro: str
    note: str
    roles: tuple[str, ...] = field(default_factory=tuple)

    @property
    def url(self) -> str:
        return f"{SITE_URL}{self.slug}/"

    @property
    def search_url(self) -> str:
        return channel_search_url(self.search_tag)

    @property
    def key(self) -> str:
        return normalize(self.name)


def normalize(value: str) -> str:
    return (
        (value or "")
        .lower()
        .replace("ё", "е")
        .replace("_", " ")
        .strip()
    )


def channel_search_url(tag: str) -> str:
    hashtag = tag if tag.startswith("#") else f"#{tag}"
    # t.me/s/<channel>?q=... открывает витрину канала с поиском по хештегу
    # (обычный t.me/<channel>?q=... приложения Telegram игнорируют).
    return f"https://t.me/s/{CHANNEL}?q={quote(hashtag, safe='')}"


CITIES: tuple[City, ...] = (
    City(
        slug="minsk",
        name="Минск",
        in_city="в Минске",
        search_tag="#Минск",
        region="Минская область",
        region_adj="минский",
        tagline="столица · больше всего вакансий",
        intro=(
            "В Минске больше всего предложений без опыта: розница, кафе и доставка, "
            "склады, производство и офисная поддержка. Свежие вакансии по городу "
            "выходят в канале каждый день, а поиск по тегу #Минск покажет только "
            "столичные посты."
        ),
        note=(
            "Для первой работы в Минске часто не нужны ни диплом, ни стаж: "
            "работодатели готовы обучать на месте. Начинайте с вакансий, где указано "
            "«без опыта» или «обучение», и внимательно читайте условия по графику и зарплате."
        ),
        roles=(
            "продавец-консультант", "курьер", "повар", "официант",
            "комплектовщик", "оператор кол-центра", "администратор", "кассир",
        ),
    ),
    City(
        slug="gomel",
        name="Гомель",
        in_city="в Гомеле",
        search_tag="#Гомель",
        region="Гомельская область",
        region_adj="гомельский",
        tagline="юго-восток Беларуси",
        intro=(
            "В Гомеле работу без опыта предлагают магазины и торговые сети, кафе, "
            "службы доставки, производственные и логистические компании. Вакансии "
            "по городу собраны по тегу #Гомель — заглядывайте в канал, чтобы "
            "не пропустить новые предложения."
        ),
        note=(
            "Если опыта и диплома пока нет, присмотритесь к вакансиям продавца, "
            "курьера, повара, разнорабочего и оператора. Многие наниматели берут "
            "с нуля и обучают прямо на рабочем месте."
        ),
        roles=(
            "продавец", "кассир", "курьер", "повар",
            "разнорабочий", "водитель", "оператор", "уборщик",
        ),
    ),
    City(
        slug="brest",
        name="Брест",
        in_city="в Бресте",
        search_tag="#Брест",
        region="Брестская область",
        region_adj="брестский",
        tagline="западные ворота страны",
        intro=(
            "В Бресте без опыта и диплома берут в торговые сети, общепит, доставку, "
            "на производство и в сферу услуг. Свежие предложения по городу и области "
            "ищите по тегу #Брест в канале."
        ),
        note=(
            "Стартовать в Бресте проще всего в продажах, на кухне, в доставке или "
            "на производстве. Обращайте внимание на вакансии с обучением: там "
            "быстрее всего можно вырасти без опыта."
        ),
        roles=(
            "продавец", "курьер", "повар", "бармен",
            "сборщик", "разнорабочий", "кассир", "уборщик",
        ),
    ),
    City(
        slug="vitebsk",
        name="Витебск",
        in_city="в Витебске",
        search_tag="#Витебск",
        region="Витебская область",
        region_adj="витебский",
        tagline="северо-восток Беларуси",
        intro=(
            "В Витебске без опыта нанимают в розницу, общепит, доставку, на "
            "производство и в сферу услуг. Вакансии по городу выходят с тегом "
            "#Витебск — подписывайтесь на канал, чтобы видеть новые предложения."
        ),
        note=(
            "Диплом и стаж не нужны для старта в продажах, на кухне, в доставке "
            "или на производстве. Смотрите вакансии с пометкой «обучение» — "
            "там новичку проще всего войти в работу."
        ),
        roles=(
            "продавец", "курьер", "швея", "повар",
            "оператор", "разнорабочий", "кассир", "уборщик",
        ),
    ),
    City(
        slug="grodno",
        name="Гродно",
        in_city="в Гродно",
        search_tag="#Гродно",
        region="Гродненская область",
        region_adj="гродненский",
        tagline="запад Беларуси",
        intro=(
            "В Гродно работу без опыта и диплома предлагают магазины, кафе и "
            "рестораны, службы доставки, производство и логистика. Ищите свежие "
            "предложения по тегу #Гродно в канале."
        ),
        note=(
            "В Гродно легко начать с продавца, официанта, курьера или комплектовщика: "
            "для этих позиций важнее ответственность и готовность учиться, чем запись "
            "в трудовой. Условия и график уточняйте у нанимателя."
        ),
        roles=(
            "продавец", "официант", "повар", "курьер",
            "комплектовщик", "разнорабочий", "кассир", "администратор",
        ),
    ),
    City(
        slug="mogilev",
        name="Могилёв",
        in_city="в Могилёве",
        search_tag="#Могилев",
        region="Могилёвская область",
        region_adj="могилёвский",
        tagline="восток Беларуси",
        intro=(
            "В Могилёве без опыта можно устроиться в торговлю, общепит, доставку, "
            "на производство или в сферу услуг. Свежие вакансии по городу "
            "публикуются с тегом #Могилев — следите за обновлениями в канале."
        ),
        note=(
            "Начать в Могилёве реально с позиций продавца, курьера, повара, "
            "разнорабочего или оператора. Работодатели ценят пунктуальность и "
            "готовность разбираться в деле — опыт приходит на месте."
        ),
        roles=(
            "продавец", "курьер", "повар", "разнорабочий",
            "оператор", "водитель", "кассир", "уборщик",
        ),
    ),
    City(
        slug="bobruisk",
        name="Бобруйск",
        in_city="в Бобруйске",
        search_tag="#Бобруйск",
        region="Могилёвская область",
        region_adj="бобруйский",
        tagline="второй город области",
        intro=(
            "В Бобруйске работу без опыта и без диплома предлагают магазины, кафе, "
            "службы доставки, производственные и коммунальные предприятия. Вакансии "
            "по городу собраны по тегу #Бобруйск."
        ),
        note=(
            "Для старта подойдут позиции продавца, курьера, разнорабочего, повара "
            "или водителя. Не бойтесь уточнять условия по телефону — многие "
            "вакансии закрываются быстро."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "водитель", "кассир", "слесарь", "уборщик",
        ),
    ),
    City(
        slug="baranovichi",
        name="Барановичи",
        in_city="в Барановичах",
        search_tag="#Барановичи",
        region="Брестская область",
        region_adj="барановичский",
        tagline="крупный узел Брестчины",
        intro=(
            "В Барановичах без опыта берут в розницу, общепит, доставку и на "
            "производство. Новые предложения по городу выходят в канале "
            "с тегом #Барановичи."
        ),
        note=(
            "Город компактный, поэтому вакансии без опыта здесь особенно ценятся. "
            "Подпишитесь на канал и проверяйте тег #Барановичи, чтобы первым "
            "откликнуться на свежий пост."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "оператор", "кассир", "уборщик", "комплектовщик",
        ),
    ),
    City(
        slug="borisov",
        name="Борисов",
        in_city="в Борисове",
        search_tag="#Борисов",
        region="Минская область",
        region_adj="борисовский",
        tagline="город в Минской области",
        intro=(
            "В Борисове работу без опыта и диплома предлагают магазины, кафе, "
            "службы доставки и производственные предприятия. Ищите свежие "
            "вакансии по тегу #Борисов."
        ),
        note=(
            "Для первой работы присмотритесь к вакансиям продавца, курьера, "
            "разнорабочего, повара или оператора. Если готовы учиться, наниматели "
            "часто берут без стажа и диплома."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "водитель", "оператор", "кассир", "уборщик",
        ),
    ),
    City(
        slug="pinsk",
        name="Пинск",
        in_city="в Пинске",
        search_tag="#Пинск",
        region="Брестская область",
        region_adj="пинский",
        tagline="Полесье",
        intro=(
            "В Пинске без опыта можно начать в торговле, общепите, доставке, "
            "на производстве и в сфере услуг. Свежие вакансии по городу "
            "собраны по тегу #Пинск."
        ),
        note=(
            "В Пинске без опыта чаще всего берут продавцами, курьерами, поварами "
            "и разнорабочими. Условия и график уточняйте у нанимателя напрямую — "
            "ссылка на вакансию есть под каждым постом."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "кассир", "уборщик", "оператор", "водитель",
        ),
    ),
    City(
        slug="orsha",
        name="Орша",
        in_city="в Орше",
        search_tag="#Орша",
        region="Витебская область",
        region_adj="оршанский",
        tagline="восток Витебщины",
        intro=(
            "В Орше без опыта и стажа нанимают в магазины, кафе, доставку, "
            "на производственные и транспортные предприятия. Следите за свежими "
            "вакансиями по тегу #Орша."
        ),
        note=(
            "Для старта в Орше подойдут позиции продавца, курьера, разнорабочего, "
            "повара или оператора. Внимательно читайте требования в посте: "
            "в канале публикуются только вакансии без опыта."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "оператор", "кассир", "уборщик", "водитель",
        ),
    ),
    City(
        slug="mozyr",
        name="Мозырь",
        in_city="в Мозыре",
        search_tag="#Мозырь",
        region="Гомельская область",
        region_adj="мозырский",
        tagline="Полесье, Гомельская область",
        intro=(
            "В Мозыре работу без опыта и диплома предлагают магазины, кафе, "
            "доставка, производство и сфера услуг. Следите за вакансиями "
            "по тегу #Мозырь."
        ),
        note=(
            "Без опыта в Мозыре реально устроиться продавцом, курьером, поваром, "
            "разнорабочим или оператором. Если наниматель готов обучать — "
            "это хороший шанс начать карьеру с нуля."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "водитель", "оператор", "кассир", "уборщик",
        ),
    ),
    City(
        slug="soligorsk",
        name="Солигорск",
        in_city="в Солигорске",
        search_tag="#Солигорск",
        region="Минская область",
        region_adj="солигорский",
        tagline="город шахтёров",
        intro=(
            "В Солигорске без опыта берут в розницу, общепит, доставку, сферу услуг "
            "и на промышленные предприятия. Свежие вакансии по городу выходят "
            "с тегом #Солигорск."
        ),
        note=(
            "Начать в Солигорске можно с продавца, курьера, разнорабочего, повара "
            "или оператора. Смотрите вакансии с обучением и не стесняйтесь "
            "спрашивать о графике и условиях на собеседовании."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "водитель", "оператор", "кассир", "уборщик",
        ),
    ),
    City(
        slug="molodechno",
        name="Молодечно",
        in_city="в Молодечно",
        search_tag="#Молодечно",
        region="Минская область",
        region_adj="молодечненский",
        tagline="центр Минщины",
        intro=(
            "В Молодечно без опыта можно устроиться в магазины, кафе, доставку, "
            "на производство и в сферу услуг. Свежие вакансии по городу выходят "
            "с тегом #Молодечно."
        ),
        note=(
            "Для жителей Молодечно без опыта доступны позиции продавца, курьера, "
            "разнорабочего, повара и кассира. Подпишитесь на канал, чтобы видеть "
            "новые вакансии раньше остальных."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "кассир", "оператор", "уборщик", "комплектовщик",
        ),
    ),
    City(
        slug="polotsk",
        name="Полоцк",
        in_city="в Полоцке",
        search_tag="#Полоцк",
        region="Витебская область",
        region_adj="полоцкий",
        tagline="древний город на Западной Двине",
        intro=(
            "В Полоцке работу без опыта и диплома предлагают торговля, общепит, "
            "доставка, производственные и транспортные компании. Ищите вакансии "
            "по тегу #Полоцк."
        ),
        note=(
            "Присмотритесь к вакансиям продавца, курьера, разнорабочего, повара "
            "и оператора. Если нет опыта и диплома — это не помеха: в канале "
            "собраны именно такие предложения."
        ),
        roles=(
            "продавец", "курьер", "разнорабочий", "повар",
            "водитель", "оператор", "кассир", "уборщик",
        ),
    ),
)

CITIES_BY_SLUG = {city.slug: city for city in CITIES}


def esc(value: str) -> str:
    return html.escape(value or "", quote=True)


def safe_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith(("https://", "http://", "mailto:")):
        return url
    return "#"


def human_date(dt: datetime) -> str:
    return f"{dt.day} {MONTHS[dt.month - 1]}"


def fetch_jobs() -> list[dict] | None:
    """Парсит публичную витрину канала t.me/s/<channel>."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
        ),
        "Accept-Language": "ru,en;q=0.8",
    }
    try:
        response = httpx.get(
            f"https://t.me/s/{CHANNEL}",
            headers=headers,
            follow_redirects=True,
            timeout=25.0,
        )
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        print(f"Не удалось получить витрину канала: {exc}", file=sys.stderr)
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    jobs: list[dict] = []
    for wrap in soup.select(".tgme_widget_message_wrap"):
        msg = wrap.select_one(".tgme_widget_message")
        if not msg:
            continue
        post = (msg.get("data-post") or "").strip()
        if not post.startswith(f"{CHANNEL}/"):
            continue
        msg_id_raw = post.rsplit("/", 1)[-1]
        if not msg_id_raw.isdigit():
            continue
        text_el = wrap.select_one(".tgme_widget_message_text")
        if not text_el:
            continue

        for br in text_el.find_all("br"):
            br.replace_with("\n")
        lines = [line.strip() for line in text_el.get_text().splitlines() if line.strip()]
        if not lines or not lines[0].startswith("#вакансия"):
            continue

        hashtags = re.findall(r"#[^\s#]+", lines[0])
        city_tag = hashtags[1] if len(hashtags) > 1 else ""

        vacancy_url = ""
        source = ""
        for anchor in text_el.find_all("a", href=True):
            href = anchor["href"].strip()
            label = anchor.get_text(strip=True)
            if not href.startswith(("http://", "https://")):
                continue
            if label == "Открыть вакансию":
                vacancy_url = href
            elif "t.me/" not in href and "telegram." not in href:
                source = label or urlparse(href).netloc

        title = company = salary = employment = place = ""
        notes: list[str] = []
        for line in lines[1:]:
            if line.startswith("🏢"):
                company = line.lstrip("🏢").strip()
            elif line.startswith("💰"):
                salary = line.lstrip("💰").strip()
            elif line.startswith("🕒"):
                employment = line.lstrip("🕒").strip()
            elif line.startswith("📍"):
                place = line.lstrip("📍").strip()
            elif line.startswith("🔗"):
                continue
            elif not title:
                title = line
            else:
                notes.append(line)
        if not title:
            continue

        if not source and vacancy_url:
            source = urlparse(vacancy_url).netloc

        city_label = (
            city_tag.lstrip("#").replace("_", " ").strip() if city_tag else (place or "Беларусь")
        )
        if city_tag:
            place_text = place or city_label
        else:
            place_text = place

        time_el = wrap.select_one(".tgme_widget_message_date time")
        published: datetime | None = None
        if time_el and time_el.get("datetime"):
            try:
                published = datetime.fromisoformat(
                    time_el["datetime"].replace("Z", "+00:00")
                ).astimezone(MINSK_TZ)
            except ValueError:
                published = None

        jobs.append(
            {
                "id": int(msg_id_raw),
                "post_url": f"https://t.me/{CHANNEL}/{msg_id_raw}",
                "title": title,
                "company": company,
                "salary": salary,
                "employment": employment,
                "place": place_text,
                "city_tag": city_tag,
                "city_label": city_label,
                "city_key": normalize(city_label),
                "notes": " ".join(notes)[:260],
                "vacancy_url": vacancy_url,
                "source": source,
                "published": published,
                "date_label": human_date(published) if published else "",
            }
        )

    jobs.sort(key=lambda job: job["id"], reverse=True)
    return jobs


def job_matches_city(job: dict, city: City) -> bool:
    if job["city_key"] == city.key:
        return True
    place_key = normalize(job.get("place") or "")
    if place_key and (place_key == city.key or place_key.startswith(city.key + " ")):
        return True
    return False


# --------------------------------------------------------------------------
# HTML-блоки
# --------------------------------------------------------------------------


def render_job_card(job: dict) -> str:
    tags = ['<span class="tag tag-city">#вакансия</span>']
    if job["city_tag"]:
        tags.append(f'<span class="tag">{esc(job["city_tag"])}</span>')

    meta_rows = []
    if job["salary"]:
        meta_rows.append(
            '<div class="job-salary"><dt>Зарплата</dt>'
            f'<dd>{esc(job["salary"])}</dd></div>'
        )
    if job["employment"]:
        meta_rows.append(
            f'<div><dt>Занятость</dt><dd>{esc(job["employment"])}</dd></div>'
        )
    if job["place"]:
        meta_rows.append(f'<div><dt>Город</dt><dd>{esc(job["place"])}</dd></div>')

    foot_links = []
    if job["vacancy_url"]:
        source_label = f" · {job['source']}" if job["source"] else ""
        foot_links.append(
            f'<a class="job-open-link" href="{esc(safe_url(job["vacancy_url"]))}" '
            f'target="_blank" rel="noopener nofollow">Открыть вакансию{esc(source_label)} '
            f"{ARROW_SVG}</a>"
        )
    foot_links.append(
        f'<a class="job-post-link" href="{esc(job["post_url"])}" '
        f'target="_blank" rel="noopener">Пост в канале {ARROW_SVG}</a>'
    )

    company = (
        f'<p class="job-company">{esc(job["company"])}</p>' if job["company"] else ""
    )
    date = (
        f'<span class="job-date">{esc(job["date_label"])}</span>'
        if job["date_label"]
        else ""
    )
    meta = (
        f'<dl class="job-meta">{"".join(meta_rows)}</dl>' if meta_rows else ""
    )
    return (
        '<article class="job-card">'
        f'<div class="job-top">{"".join(tags)}{date}</div>'
        f'<h3 class="job-title">{esc(job["title"])}</h3>'
        f"{company}{meta}"
        f'<div class="job-foot">{"".join(foot_links)}</div>'
        "</article>"
    )


def render_more_card(tag: str, title: str, text: str, url: str, link_label: str) -> str:
    return (
        '<article class="job-card job-more-card">'
        f'<div class="job-top"><span class="tag tag-city">{esc(tag)}</span>'
        '<span class="job-date">Telegram</span></div>'
        f'<h3 class="job-title">{esc(title)}</h3>'
        f'<p class="job-more-text">{esc(text)}</p>'
        '<div class="job-foot">'
        f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(link_label)} {ARROW_SVG}</a>'
        "</div></article>"
    )


def render_jobs_grid(jobs: list[dict], filler: str = "") -> str:
    if not jobs and not filler:
        return ""
    cards = "".join(render_job_card(job) for job in jobs) + filler
    return f'<div class="jobs-grid">{cards}</div>'


def render_jobs_empty(city: City | None = None) -> str:
    if city:
        text = (
            f"Вакансии {city.in_city} выходят в канале регулярно. Откройте поиск "
            f"по тегу {city.search_tag} в Telegram — там все предложения по городу."
        )
        button = (
            f'<a class="btn btn-primary" href="{esc(city.search_url)}" target="_blank" '
            f'rel="noopener">Смотреть {esc(city.search_tag)} в Telegram {ARROW_SVG}</a>'
        )
        title = "Свежих постов по городу в витрине пока нет"
    else:
        text = (
            "Витрина обновляется автоматически. Свежие посты всегда доступны "
            "в Telegram-канале."
        )
        button = (
            f'<a class="btn btn-primary" href="{CHANNEL_URL}" target="_blank" '
            f'rel="noopener">Открыть канал {ARROW_SVG}</a>'
        )
        title = "Витрина временно недоступна"
    return (
        '<div class="jobs-empty">'
        f"<h3>{esc(title)}</h3><p>{text}</p>{button}</div>"
    )


def render_hero_flyer(jobs: list[dict]) -> str:
    main_job = jobs[0] if jobs else None
    back_job = jobs[1] if len(jobs) > 1 else None
    if main_job:
        tags = '<span class="tag tag-city">#вакансия</span>'
        if main_job["city_tag"]:
            tags += f'<span class="tag">{esc(main_job["city_tag"])}</span>'
        title = esc(main_job["title"])
        meta = []
        if main_job["salary"]:
            meta.append(
                '<li><span class="m-label">Зарплата</span>'
                f'<span class="m-salary">{esc(main_job["salary"])}</span></li>'
            )
        if main_job["employment"]:
            meta.append(
                f'<li><span class="m-label">График</span>'
                f'<span>{esc(main_job["employment"])}</span></li>'
            )
        if main_job["place"]:
            meta.append(
                f'<li><span class="m-label">Город</span>'
                f'<span>{esc(main_job["place"])}</span></li>'
            )
        company = (
            f'<p class="flyer-company">{esc(main_job["company"])}</p>'
            if main_job["company"]
            else ""
        )
        main_html = (
            '<div class="flyer flyer-main">'
            f'<div class="flyer-top">{tags}</div>'
            f'<p class="flyer-title">{title}</p>{company}'
            f'<ul class="flyer-meta">{"".join(meta)}</ul>'
            '<div class="flyer-foot"><span>Свежая вакансия</span>'
            f'<a href="{esc(main_job["post_url"])}" target="_blank" '
            f'rel="noopener">@{CHANNEL} {ARROW_SVG}</a></div>'
            "</div>"
        )
    else:
        main_html = (
            '<div class="flyer flyer-main">'
            '<div class="flyer-top"><span class="tag tag-city">#вакансия</span>'
            '<span class="tag">#Беларусь</span></div>'
            '<p class="flyer-title">Свежие вакансии без опыта — каждый день</p>'
            '<ul class="flyer-meta">'
            '<li><span class="m-label">Опыт</span><span>не требуется</span></li>'
            '<li><span class="m-label">Диплом</span><span>не нужен</span></li>'
            '<li><span class="m-label">География</span><span>вся Беларусь</span></li>'
            "</ul>"
            '<div class="flyer-foot"><span>Telegram-канал</span>'
            f'<a href="{CHANNEL_URL}" target="_blank" rel="noopener">'
            f"@{CHANNEL} {ARROW_SVG}</a></div>"
            "</div>"
        )

    back_html = ""
    if back_job:
        back_tags = '<span class="tag tag-city">#вакансия</span>'
        if back_job["city_tag"]:
            back_tags += f'<span class="tag">{esc(back_job["city_tag"])}</span>'
        back_meta = ""
        if back_job["salary"]:
            back_meta = (
                '<ul class="flyer-meta"><li>'
                '<span class="m-label">Зарплата</span>'
                f'<span class="m-salary">{esc(back_job["salary"])}</span>'
                "</li></ul>"
            )
        back_html = (
            '<div class="flyer flyer-back" aria-hidden="true">'
            f'<div class="flyer-top">{back_tags}</div>'
            f'<p class="flyer-title">{esc(back_job["title"])}</p>{back_meta}'
            "</div>"
        )
    return back_html + main_html


def render_ticker(cities: tuple[City, ...]) -> str:
    items = [city.name for city in cities] + [
        "продавец", "курьер", "повар", "разнорабочий", "оператор",
        "кассир", "официант", "комплектовщик", "уборщик",
    ]
    parts: list[str] = []
    for item in items:
        parts.append(f'<span class="ticker-item">{esc(item)}</span>')
        parts.append('<span class="ticker-star" aria-hidden="true">✦</span>')
    group = f'<div class="ticker-group">{"".join(parts)}</div>'
    return (
        '<div class="ticker" aria-hidden="true">'
        f'<div class="ticker-track">{group}{group}</div>'
        "</div>"
    )


def render_header(rel: str) -> str:
    return f"""<header class="site-header" id="site-header">
  <div class="container header-inner">
    <a class="brand" href="{rel}#top" aria-label="Работа без опыта в Беларуси — на главную">
      {LOGO_MARK}
      <span class="brand-text">
        <span class="brand-name">Работа без опыта</span>
        <span class="brand-sub">в Беларуси · Telegram-канал</span>
      </span>
    </a>
    <nav class="nav" aria-label="Основная навигация">
      <ul>
        <li><a href="{rel}#vakansii">Вакансии</a></li>
        <li><a href="{rel}#goroda">Города</a></li>
        <li><a href="{rel}#razmestit">Как разместить</a></li>
        <li><a href="{rel}#voprosy">Вопросы</a></li>
      </ul>
      <a class="btn btn-primary nav-cta" href="{CHANNEL_URL}" target="_blank" rel="noopener">Открыть канал {ARROW_SVG}</a>
    </nav>
    <a class="btn btn-primary header-cta" href="{CHANNEL_URL}" target="_blank" rel="noopener">Открыть канал {ARROW_SVG}</a>
    <button class="nav-toggle" type="button" aria-label="Меню" aria-expanded="false" aria-controls="site-nav">
      <span></span><span></span>
    </button>
  </div>
</header>"""


def render_footer(rel: str) -> str:
    short_cities = CITIES[:6]
    city_links = "".join(
        f'<li><a href="{rel}{city.slug}/">Работа без опыта {esc(city.in_city)}</a></li>'
        for city in short_cities
    )
    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div class="footer-brand">
        <a class="brand" href="{rel}#top">
          {LOGO_MARK}
          <span class="brand-text">
            <span class="brand-name">Работа без опыта</span>
            <span class="brand-sub">в Беларуси · Telegram-канал</span>
          </span>
        </a>
        <p>Telegram-канал о работе без опыта и без диплома по всей Беларуси. Свежие вакансии каждый день, резюме и размещение объявлений — через администратора @{ADMIN}.</p>
      </div>
      <div class="footer-col">
        <h3>Разделы</h3>
        <ul>
          <li><a href="{rel}#vakansii">Свежие вакансии</a></li>
          <li><a href="{rel}#goroda">Города</a></li>
          <li><a href="{rel}#razmestit">Как разместить</a></li>
          <li><a href="{rel}#voprosy">Вопросы и ответы</a></li>
        </ul>
      </div>
      <div class="footer-col">
        <h3>Города</h3>
        <ul>
          {city_links}
          <li><a href="{rel}#goroda">Все города →</a></li>
        </ul>
      </div>
      <div class="footer-col">
        <h3>Telegram</h3>
        <ul>
          <li><a href="{CHANNEL_URL}" target="_blank" rel="noopener">Канал @{CHANNEL}</a></li>
          <li><a href="{BOT_URL}" target="_blank" rel="noopener">Бот @{BOT}</a></li>
          <li><a href="{ADMIN_URL}" target="_blank" rel="noopener">Администратор @{ADMIN}</a></li>
          <li><a href="{RULES_URL}" target="_blank" rel="noopener">Правила канала</a></li>
          <li><a href="{NAV_URL}" target="_blank" rel="noopener">Навигация по городам</a></li>
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <p>© 2026 «Работа без опыта в Беларуси | Вакансии и резюме». Канал не является работодателем: вакансии собраны из открытых источников (rabota.by, praca.by, joblab.by) и объявлений работодателей. Проверяйте условия у нанимателя.</p>
      <p>Беларусь · Telegram</p>
    </div>
  </div>
</footer>"""


def render_cta(city: City | None = None) -> str:
    if city:
        title = f"Ищете работу без опыта {city.in_city}?"
        text = (
            f"Подпишитесь на Telegram-канал «Работа без опыта в Беларуси» — свежие "
            f"вакансии выходят каждый день, а по тегу {city.search_tag} легко найти "
            "предложения именно вашего города."
        )
    else:
        title = "Хватит искать опыт. Начните с первой работы."
        text = (
            "Свежие вакансии без опыта и без диплома — каждый день в вашем Telegram. "
            "Подпишитесь и следите за новыми постами по своему городу."
        )
    return f"""<div class="cta-wrap">
  <div class="container">
    <section class="cta-band" aria-labelledby="cta-title">
      <p class="cta-eyebrow">Telegram-канал · @{CHANNEL}</p>
      <h2 id="cta-title">{esc(title)}</h2>
      <p>{esc(text)}</p>
      <div class="cta-actions">
        <a class="btn btn-primary btn-lg" href="{CHANNEL_URL}" target="_blank" rel="noopener">Открыть канал в Telegram {ARROW_SVG}</a>
        <a class="btn btn-lg" href="{ADMIN_URL}" target="_blank" rel="noopener">Разместить объявление</a>
      </div>
    </section>
  </div>
</div>"""


def render_faq(items: list[tuple[str, str]]) -> str:
    blocks = []
    for question, answer in items:
        blocks.append(
            '<details class="faq-item">'
            f"<summary>{esc(question)}</summary>"
            f'<div class="faq-answer"><p>{answer}</p></div>'
            "</details>"
        )
    return f'<div class="faq-list">{"".join(blocks)}</div>'


def faq_jsonld(items: list[tuple[str, str]]) -> dict:
    return {
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": question,
                "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", "", answer)},
            }
            for question, answer in items
        ],
    }


def jsonld_script(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "</", "<\\/"
    )
    return f'<script type="application/ld+json">{payload}</script>'


def render_head(
    *,
    title: str,
    description: str,
    canonical: str,
    rel: str,
    jsonld: dict,
    og_title: str | None = None,
) -> str:
    og = esc(og_title or title)
    og_image = f"{SITE_URL}assets/og.png"
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{esc(canonical)}">
  <meta name="robots" content="index, follow">
  <meta name="theme-color" content="#f3eee2">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="ru_RU">
  <meta property="og:site_name" content="Работа без опыта в Беларуси">
  <meta property="og:title" content="{og}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:image" content="{og_image}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{og}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{og_image}">
  <link rel="icon" type="image/svg+xml" href="{rel}assets/favicon.svg">
  <link rel="preload" href="{rel}assets/fonts/unbounded-800-cyrillic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="{rel}assets/fonts/golos-400-cyrillic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="{rel}assets/style.css">
  <script src="{rel}assets/app.js" defer></script>
  {jsonld_script(jsonld)}
</head>"""


MAIN_FAQ: list[tuple[str, str]] = [
    (
        "Какие вакансии публикуются в канале?",
        "Вакансии без опыта работы и без требований к образованию по всей Беларуси: "
        "продавцы, курьеры, повара, разнорабочие, операторы, уборщики и другие позиции. "
        "Также в канале выходят резюме соискателей с тегом #резюме.",
    ),
    (
        "Можно ли устроиться без опыта и без диплома?",
        "Да. Канал собирает именно такие предложения: где не нужен стаж и не требуют "
        "диплом. Многие работодатели обучают на месте — внимательно читайте условия "
        "в вакансии и уточняйте детали у нанимателя.",
    ),
    (
        "Как найти вакансии в своём городе?",
        "У каждого поста есть хештег города, например #Минск или #Гомель. Нажмите на тег "
        "в посте или откройте страницу города на этом сайте — там ссылка на поиск по каналу. "
        "В закреплённом сообщении канала также есть кнопки городов.",
    ),
    (
        "Как разместить вакансию или резюме?",
        f"Напишите администратору @{ADMIN} в Telegram. Укажите город, должность или опыт, "
        "условия, зарплату и контакт для связи. Администратор проверит объявление "
        "и опубликует его с обязательными тегами.",
    ),
    (
        "Сколько стоит подписка и размещение?",
        "Подписка на канал бесплатная. Условия размещения вакансий и резюме согласуются "
        f"с администратором @{ADMIN}.",
    ),
    (
        "Откуда берутся вакансии?",
        "Канал автоматически собирает свежие предложения с rabota.by, praca.by и joblab.by, "
        "отбирая вакансии без опыта и требований к образованию, а также принимает объявления "
        "от работодателей через администратора. Канал не является работодателем: перед "
        "откликом проверяйте условия у компании.",
    ),
]

# Ответы в FAQ содержат ссылки-подсветки @admin и теги — экранируем только текст,
# а @-упоминания оставляем как есть (они не HTML).
def faq_answer_html(answer: str) -> str:
    return esc(answer)


def render_faq_section(items: list[tuple[str, str]]) -> str:
    blocks = []
    for question, answer in items:
        blocks.append(
            '<details class="faq-item">'
            f"<summary>{esc(question)}</summary>"
            f'<div class="faq-answer"><p>{faq_answer_html(answer)}</p></div>'
            "</details>"
        )
    return f'<div class="faq-list">{"".join(blocks)}</div>'


def main_jsonld(updated: str) -> dict:
    org_id = f"{SITE_URL}#organization"
    website_id = f"{SITE_URL}#website"
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "Organization",
                "@id": org_id,
                "name": "Работа без опыта в Беларуси",
                "alternateName": "Работа без опыта в Беларуси | Вакансии и резюме",
                "url": SITE_URL,
                "logo": f"{SITE_URL}assets/og.png",
                "description": "Telegram-канал о работе без опыта и без диплома по всей Беларуси.",
                "sameAs": [CHANNEL_URL, BOT_URL],
            },
            {
                "@type": "WebSite",
                "@id": website_id,
                "url": SITE_URL,
                "name": "Работа без опыта в Беларуси — вакансии и резюме",
                "description": MAIN_DESCRIPTION,
                "inLanguage": "ru",
                "publisher": {"@id": org_id},
            },
            {
                "@type": "WebPage",
                "@id": f"{SITE_URL}#webpage",
                "url": SITE_URL,
                "name": MAIN_TITLE,
                "description": MAIN_DESCRIPTION,
                "inLanguage": "ru",
                "isPartOf": {"@id": website_id},
                "about": {"@id": org_id},
                "dateModified": updated,
            },
            faq_jsonld(MAIN_FAQ),
        ],
    }


def build_home(jobs: list[dict], updated_dt: datetime) -> str:
    updated = f"{updated_dt.day} {MONTHS[updated_dt.month - 1]} {updated_dt.year}, {updated_dt:%H:%M}"
    iso_date = updated_dt.date().isoformat()
    latest = jobs[:6]

    city_cards = []
    for index, city in enumerate(CITIES, start=1):
        city_cards.append(
            f'<a class="city-card" href="{city.slug}/">'
            f'<span class="city-index">{index:02d}</span>'
            '<span class="city-main">'
            f'<span class="city-name">{esc(city.name)}</span>'
            f'<span class="city-desc">{esc(city.search_tag)} · {esc(city.region)}</span>'
            "</span>"
            f'<span class="city-arrow" aria-hidden="true">{ARROW_SVG}</span>'
            "</a>"
        )

    ticker = render_ticker(CITIES)
    hero_flyer = render_hero_flyer(jobs)
    jobs_block = render_jobs_empty()
    if latest:
        filler = ""
        if len(latest) % 3:
            filler = render_more_card(
                "#вакансия",
                "Все свежие вакансии — в Telegram",
                "В канале выходят новые вакансии без опыта и без диплома. "
                "Подпишитесь, чтобы не пропускать предложения по своему городу.",
                CHANNEL_URL,
                "Открыть канал",
            )
        jobs_block = render_jobs_grid(latest, filler)

    schema = main_jsonld(f"{iso_date}T{updated_dt:%H:%M}:00+03:00")

    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(MAIN_TITLE)}</title>
  <meta name="description" content="{esc(MAIN_DESCRIPTION)}">
  <link rel="canonical" href="{SITE_URL}">
  <meta name="robots" content="index, follow">
  <meta name="theme-color" content="#f3eee2">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="ru_RU">
  <meta property="og:site_name" content="Работа без опыта в Беларуси">
  <meta property="og:title" content="Работа без опыта в Беларуси — вакансии и резюме">
  <meta property="og:description" content="{esc(MAIN_DESCRIPTION)}">
  <meta property="og:url" content="{SITE_URL}">
  <meta property="og:image" content="{SITE_URL}assets/og.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="Работа без опыта в Беларуси — вакансии и резюме">
  <meta name="twitter:description" content="{esc(MAIN_DESCRIPTION)}">
  <meta name="twitter:image" content="{SITE_URL}assets/og.png">
  <link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
  <link rel="preload" href="assets/fonts/unbounded-800-cyrillic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="assets/fonts/golos-400-cyrillic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="assets/style.css">
  <script src="assets/app.js" defer></script>
  {jsonld_script(schema)}
</head>
<body id="top">
  <a class="skip-link" href="#main">Перейти к содержанию</a>
  <div class="topline">Вакансии без опыта и без диплома<span class="sep">✦</span><b>по всей Беларуси</b><span class="sep">✦</span>каждый день в Telegram</div>
  {render_header("")}
  <main id="main">
    <section class="hero" aria-labelledby="hero-title">
      <div class="container hero-grid">
        <div class="hero-copy">
          <p class="eyebrow"><span class="pulse" aria-hidden="true"></span>Telegram-канал · Беларусь</p>
          <h1 id="hero-title">Работа<br><span class="hl">без опыта</span><br>в Беларуси<span class="dot">.</span></h1>
          <p class="lead">Свежие вакансии <strong>без опыта и без диплома</strong> каждый день, по всей стране. Продавцы, курьеры, повара, разнорабочие, операторы — выбирайте подходящую и откликайтесь напрямую.</p>
          <div class="hero-actions">
            <a class="btn btn-primary btn-lg" href="{CHANNEL_URL}" target="_blank" rel="noopener">Смотреть вакансии {ARROW_SVG}</a>
            <a class="btn btn-lg" href="{ADMIN_URL}" target="_blank" rel="noopener">Разместить объявление</a>
          </div>
          <ul class="hero-points">
            <li>0 опыта — можно</li>
            <li>Без диплома</li>
            <li>Подписка бесплатная</li>
          </ul>
        </div>
        <div class="hero-art">
          {hero_flyer}
          <div class="hero-sticker" aria-hidden="true"><small>можно!</small>без<br>опыта</div>
        </div>
      </div>
    </section>

    {ticker}

    <section class="section" id="vakansii" aria-labelledby="jobs-title">
      <div class="container">
        <div class="section-head-row">
          <div class="section-head">
            <p class="kicker">01 · Витрина</p>
            <h2 id="jobs-title">Свежие вакансии из канала</h2>
            <p class="sub">Последние посты, которые вышли в Telegram-канале. Витрина обновляется автоматически — нажмите на вакансию, чтобы открыть её целиком.</p>
          </div>
          <a class="head-link" href="{CHANNEL_URL}" target="_blank" rel="noopener">Все вакансии в Telegram {ARROW_SVG}</a>
        </div>
        {jobs_block}
        <p class="jobs-note">Последнее обновление витрины: <b>{esc(updated)}</b> (Минск). <span>Вакансии публикуются с тегами #вакансия и #Город.</span></p>
      </div>
    </section>

    <section class="section" id="o-kanale" aria-labelledby="about-title">
      <div class="container">
        <div class="section-head">
          <p class="kicker">02 · Коротко о канале</p>
          <h2 id="about-title">Что нужно знать о канале</h2>
          <p class="sub">Никаких «опыт от 3 лет» и дипломов: только вакансии, где можно начать с нуля, и понятные правила размещения.</p>
        </div>
        <div class="bento">
          <article class="bento-card bento-a">
            <span class="bento-zero" aria-hidden="true">0</span>
            <p class="bento-kicker">Главное правило</p>
            <div>
              <h3>Опыт — ноль. Желание — есть.</h3>
              <p>В канале только вакансии, где опыт работы и диплом не требуются: продавцы, курьеры, повара, разнорабочие, операторы и другие позиции для старта.</p>
            </div>
          </article>
          <article class="bento-card bento-b">
            <p class="bento-kicker">Без диплома</p>
            <div>
              <h3>Диплом не спросят</h3>
              <p>Смотрим вакансии без требований к образованию — устраивайтесь на первую работу, подработку или меняйте сферу.</p>
            </div>
          </article>
          <article class="bento-card bento-c">
            <p class="bento-kicker">География</p>
            <div>
              <h3>Вся Беларусь</h3>
              <p>Минск, Гомель, Брест, Витебск, Гродно, Могилёв и другие города. У каждой вакансии есть тег города — искать по нему удобно.</p>
            </div>
          </article>
          <article class="bento-card bento-d">
            <span class="bento-arrow" aria-hidden="true">{ARROW_SVG}</span>
            <p class="bento-kicker">Размещение</p>
            <div>
              <h3>Хотите опубликовать вакансию или резюме?</h3>
              <p>Пользователи не пишут в канал напрямую: объявления выходят через администратора @{ADMIN} с нужными тегами, а под постом появляется кнопка «Разместить объявление».</p>
              <a class="bento-link" href="{ADMIN_URL}" target="_blank" rel="noopener">Разместить объявление {ARROW_SVG}</a>
            </div>
          </article>
        </div>
      </div>
    </section>

    <section class="cities-section" id="goroda" aria-labelledby="cities-title">
      <div class="container">
        <div class="section-head">
          <p class="kicker">03 · Города</p>
          <h2 id="cities-title">Работа без опыта по городам</h2>
          <p class="sub">Выберите город — откроется отдельная страница с вакансиями без опыта, подсказками для старта и поиском по тегу в Telegram.</p>
        </div>
        <div class="cities-grid">
          {"".join(city_cards)}
        </div>
        <div class="cities-note">
          <p><b>Нет вашего города в списке?</b> Ищите вакансии по хештегу <b>#Город</b> прямо в Telegram — география канала постоянно растёт.</p>
          <a class="btn" href="{CHANNEL_URL}" target="_blank" rel="noopener">Открыть канал {ARROW_SVG}</a>
        </div>
      </div>
    </section>

    <section class="section" id="razmestit" aria-labelledby="how-title">
      <div class="container how-grid">
        <div class="how-copy">
          <p class="kicker">04 · Размещение</p>
          <h2 id="how-title">Есть вакансия или ищете сотрудника?</h2>
          <p>Напишите администратору в Telegram — он проверит объявление, оформит пост с тегами и опубликует его в канале. Так же можно разместить резюме.</p>
          <ul class="how-rules">
            <li>Только вакансии без опыта и без требований к образованию — и резюме соискателей.</li>
            <li>Обязательные теги: #вакансия или #резюме и #Город — их добавит администратор.</li>
            <li>Без спама, обмана, предоплаты и рекламы запрещённых услуг.</li>
          </ul>
          <div class="how-actions">
            <a class="btn btn-primary btn-lg" href="{ADMIN_URL}" target="_blank" rel="noopener">Написать @{ADMIN} {ARROW_SVG}</a>
            <a class="link-quiet" href="{RULES_URL}" target="_blank" rel="noopener">Правила канала {ARROW_SVG}</a>
          </div>
          <p class="how-small">Пользователи не могут публиковать сообщения в канале напрямую — это защита от спама.</p>
        </div>
        <div class="steps">
          <article class="step">
            <span class="step-num">01</span>
            <div>
              <h3>Напишите администратору</h3>
              <p>В Telegram: <a href="{ADMIN_URL}" target="_blank" rel="noopener">@{ADMIN}</a>. Укажите город, должность, условия работы, зарплату и контакт для связи.</p>
            </div>
          </article>
          <article class="step">
            <span class="step-num">02</span>
            <div>
              <h3>Администратор оформит пост</h3>
              <p>Добавит обязательные теги #вакансия или #резюме и #Город, проверит текст и опубликует объявление в канале.</p>
            </div>
          </article>
          <article class="step">
            <span class="step-num">03</span>
            <div>
              <h3>Объявление увидят подписчики</h3>
              <p>В тексте поста будет ссылка на вакансию, а под постом — кнопка «Разместить объявление». Ссылкой удобно делиться в один клик.</p>
            </div>
          </article>
        </div>
      </div>
    </section>

    <section class="section faq-section" id="voprosy" aria-labelledby="faq-title">
      <div class="container">
        <div class="section-head">
          <p class="kicker">05 · Вопросы</p>
          <h2 id="faq-title">Частые вопросы</h2>
          <p class="sub">Коротко о том, как устроен канал, какие вакансии здесь публикуются и как разместить своё объявление.</p>
        </div>
        {render_faq_section(MAIN_FAQ)}
      </div>
    </section>

    {render_cta()}
  </main>
  {render_footer("")}
</body>
</html>
"""


CITY_TIPS = [
    (
        "Ищите по тегу города",
        "В канале у каждой вакансии есть хештег города. Откройте поиск по {tag} "
        "в Telegram или сохраните эту страницу, чтобы быстро находить свежие "
        "предложения {in_city}.",
    ),
    (
        "Откликайтесь напрямую",
        "Ссылка «Открыть вакансию» есть прямо в тексте поста — нажмите на неё, "
        "и откроется страница работодателя или источник. Условия, график и "
        "зарплату уточняйте у нанимателя.",
    ),
    (
        "Разместите своё объявление",
        "Ищете сотрудника или хотите оставить резюме? Напишите администратору "
        f"@{ADMIN} — объявление выйдет в канале с нужными тегами.",
    ),
]


def city_faq_items(city: City) -> list[tuple[str, str]]:
    roles = ", ".join(city.roles[:4])
    return [
        (
            f"Где искать свежие вакансии без опыта {city.in_city}?",
            f"В Telegram-канале «Работа без опыта в Беларуси» — вакансии {city.in_city} "
            f"выходят каждый день, а поиск по тегу {city.search_tag} показывает все "
            "городские предложения. Последние посты также собраны на этой странице.",
        ),
        (
            f"Можно ли устроиться {city.in_city} без опыта и диплома?",
            f"Да, в канале публикуются вакансии, где опыт работы и образование не "
            f"требуются: {roles} и другие позиции. Работодатели часто обучают на месте — "
            "условия уточняйте у нанимателя.",
        ),
        (
            f"Как разместить вакансию или резюме {city.in_city}?",
            f"Напишите администратору @{ADMIN} в Telegram: укажите город, должность "
            "или опыт, условия, зарплату и контакт для связи. Администратор проверит "
            "объявление и опубликует его с тегами #вакансия или #резюме и "
            f"{city.search_tag}.",
        ),
    ]


def city_jsonld(city: City, city_faq: list[tuple[str, str]], updated: str) -> dict:
    title = f"Работа без опыта {city.in_city} — свежие вакансии без диплома"
    description = city_description(city)
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebPage",
                "@id": f"{city.url}#webpage",
                "url": city.url,
                "name": title,
                "description": description,
                "inLanguage": "ru",
                "isPartOf": {
                    "@type": "WebSite",
                    "name": "Работа без опыта в Беларуси",
                    "url": SITE_URL,
                },
                "dateModified": updated,
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Главная",
                        "item": SITE_URL,
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": "Города",
                        "item": f"{SITE_URL}#goroda",
                    },
                    {
                        "@type": "ListItem",
                        "position": 3,
                        "name": city.name,
                        "item": city.url,
                    },
                ],
            },
            faq_jsonld(city_faq),
        ],
    }


def city_description(city: City) -> str:
    roles = ", ".join(city.roles[:3])
    return (
        f"Работа без опыта {city.in_city}: свежие вакансии без опыта и диплома "
        f"каждый день. {roles} и другие. Смотрите в Telegram-канале."
    )


def build_city(city: City, jobs: list[dict], updated_dt: datetime) -> str:
    iso_date = updated_dt.date().isoformat()
    updated = f"{iso_date}T{updated_dt:%H:%M}:00+03:00"
    city_jobs = [job for job in jobs if job_matches_city(job, city)][:6]

    title = f"Работа без опыта {city.in_city} — свежие вакансии без диплома"
    description = city_description(city)
    city_faq = city_faq_items(city)
    schema = city_jsonld(city, city_faq, updated)

    if city_jobs:
        filler = ""
        if len(city_jobs) % 3:
            filler = render_more_card(
                city.search_tag,
                f"Больше вакансий {city.in_city}",
                f"Откройте поиск по тегу {city.search_tag} в Telegram — там все свежие "
                "предложения по городу, а новые выходят каждый день.",
                city.search_url,
                f"Смотреть {city.search_tag} в Telegram",
            )
        jobs_block = render_jobs_grid(city_jobs, filler)
        jobs_note = (
            'Последние вакансии по тегу <b>'
            f"{esc(city.search_tag)}</b> из канала. Все посты по городу — "
            f'<a class="link-quiet" href="{esc(city.search_url)}" target="_blank" '
            f'rel="noopener">в поиске Telegram {ARROW_SVG}</a>.'
        )
        jobs_note_html = f'<p class="jobs-note">{jobs_note}</p>'
    else:
        jobs_block = render_jobs_empty(city)
        jobs_note_html = ""

    tips_html = []
    for index, (tip_title, tip_text) in enumerate(CITY_TIPS, start=1):
        text = tip_text.format(tag=city.search_tag, in_city=city.in_city)
        tips_html.append(
            '<article class="tip-card">'
            f'<span class="tip-icon" aria-hidden="true">{index:02d}</span>'
            f"<div><h3>{esc(tip_title)}</h3><p>{esc(text)}</p></div>"
            "</article>"
        )

    roles_html = "".join(f'<span class="chip">{esc(role)}</span>' for role in city.roles)

    chips = []
    for other in CITIES:
        if other.slug == city.slug:
            chips.append(
                f'<span class="city-chip is-current" aria-current="page">{esc(other.name)}</span>'
            )
        else:
            chips.append(
                f'<a class="city-chip" href="../{other.slug}/">{esc(other.name)}</a>'
            )
    chips.append('<a class="city-chip" href="../#goroda">Все города</a>')

    lead = esc(city.intro)
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{esc(city.url)}">
  <meta name="robots" content="index, follow">
  <meta name="theme-color" content="#f3eee2">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="ru_RU">
  <meta property="og:site_name" content="Работа без опыта в Беларуси">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">
  <meta property="og:url" content="{esc(city.url)}">
  <meta property="og:image" content="{SITE_URL}assets/og.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(description)}">
  <meta name="twitter:image" content="{SITE_URL}assets/og.png">
  <link rel="icon" type="image/svg+xml" href="../assets/favicon.svg">
  <link rel="preload" href="../assets/fonts/unbounded-800-cyrillic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="preload" href="../assets/fonts/golos-400-cyrillic.woff2" as="font" type="font/woff2" crossorigin>
  <link rel="stylesheet" href="../assets/style.css">
  <script src="../assets/app.js" defer></script>
  {jsonld_script(schema)}
</head>
<body id="top">
  <a class="skip-link" href="#main">Перейти к содержанию</a>
  <div class="topline">Вакансии без опыта и без диплома<span class="sep">✦</span><b>{esc(city.name)} и вся Беларусь</b><span class="sep">✦</span>каждый день в Telegram</div>
  {render_header("../")}
  <main id="main">
    <section class="city-hero" aria-labelledby="city-title">
      <div class="container">
        <nav class="breadcrumbs" aria-label="Хлебные крошки">
          <a href="../">Главная</a><span class="sep" aria-hidden="true">/</span>
          <a href="../#goroda">Города</a><span class="sep" aria-hidden="true">/</span>
          <span aria-current="page">{esc(city.name)}</span>
        </nav>
        <div class="city-hero-grid">
          <div>
            <p class="eyebrow"><span class="pulse" aria-hidden="true"></span>{esc(city.region)} · {esc(city.tagline)}</p>
            <h1 id="city-title">Работа<br>без опыта<br><span class="hl">{esc(city.in_city)}</span><span class="dot">.</span></h1>
            <p class="lead">{lead}</p>
            <div class="hero-actions">
              <a class="btn btn-primary btn-lg" href="{esc(city.search_url)}" target="_blank" rel="noopener">Вакансии {esc(city.in_city)} в Telegram {ARROW_SVG}</a>
              <a class="btn btn-lg" href="{ADMIN_URL}" target="_blank" rel="noopener">Разместить объявление</a>
            </div>
            <ul class="hero-points">
              <li>0 опыта — можно</li>
              <li>Без диплома</li>
              <li>Тег {esc(city.search_tag)}</li>
            </ul>
          </div>
          <div class="city-poster" aria-hidden="true">
            <span class="poster-label">Город на карте канала</span>
            <div>
              <p class="poster-city">{esc(city.name)}</p>
              <p class="poster-sub">работа без опыта</p>
            </div>
            <span class="poster-tag">{esc(city.search_tag)}</span>
          </div>
        </div>
      </div>
    </section>

    {render_ticker(CITIES)}

    <section class="city-jobs" id="vakansii" aria-labelledby="city-jobs-title">
      <div class="container">
        <div class="section-head-row">
          <div class="section-head">
            <p class="kicker">Витрина · {esc(city.name)}</p>
            <h2 id="city-jobs-title">Вакансии без опыта {esc(city.in_city)}</h2>
            <p class="sub">Последние посты из канала с тегом {esc(city.search_tag)}. Витрина обновляется автоматически — откройте вакансию, чтобы посмотреть подробности.</p>
          </div>
          <a class="head-link" href="{esc(city.search_url)}" target="_blank" rel="noopener">Все {esc(city.search_tag)} в Telegram {ARROW_SVG}</a>
        </div>
        {jobs_block}
        {jobs_note_html}
      </div>
    </section>

    <section class="city-info" aria-labelledby="city-about-title">
      <div class="container">
        <div class="city-info-grid">
          <div class="city-about">
            <p class="kicker">О работе {esc(city.in_city)}</p>
            <h2 id="city-about-title">Что важно знать о старте {esc(city.in_city)}</h2>
            <p>{esc(city.note)}</p>
            <p>В канале «Работа без опыта в Беларуси | Вакансии и резюме» выходят свежие вакансии без опыта и без требований к образованию. У каждого поста есть тег города — {esc(city.search_tag)}, — а в тексте поста есть ссылка «Открыть вакансию» на страницу с подробностями. Под постом — кнопка «Разместить объявление».</p>
            <p class="roles-title">Кем можно устроиться без опыта</p>
            <div class="chips">{roles_html}</div>
          </div>
          <div class="tips">
            {"".join(tips_html)}
          </div>
        </div>
        <div class="city-faq">
          <h2>Вопросы о работе {esc(city.in_city)}</h2>
          {render_faq_section(city_faq)}
        </div>
      </div>
    </section>

    {render_cta(city)}

    <section class="more-cities" aria-labelledby="more-cities-title">
      <div class="container">
        <h2 id="more-cities-title">Другие города Беларуси</h2>
        <div class="city-chips">
          {"".join(chips)}
        </div>
      </div>
    </section>
  </main>
  {render_footer("../")}
</body>
</html>
"""


def build_404() -> str:
    rel = ""
    body = f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Страница не найдена — Работа без опыта в Беларуси</title>
  <meta name="robots" content="noindex, follow">
  <meta name="theme-color" content="#f3eee2">
  <link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
  <link rel="stylesheet" href="assets/style.css">
  <script src="assets/app.js" defer></script>
</head>
<body id="top">
  <div class="topline">Вакансии без опыта и без диплома<span class="sep">✦</span><b>по всей Беларуси</b><span class="sep">✦</span>каждый день в Telegram</div>
  <header class="site-header" id="site-header">
    <div class="container header-inner">
      <a class="brand" href="./" aria-label="Работа без опыта в Беларуси — на главную">
        {LOGO_MARK}
        <span class="brand-text">
          <span class="brand-name">Работа без опыта</span>
          <span class="brand-sub">в Беларуси · Telegram-канал</span>
        </span>
      </a>
      <a class="btn btn-primary header-cta" href="./">На главную {ARROW_SVG}</a>
    </div>
  </header>
  <main id="main">
    <section class="not-found">
      <div class="container">
        <p class="code" aria-hidden="true">404</p>
        <h1>Такой страницы нет</h1>
        <p>Возможно, ссылка устарела или в адресе опечатка. Свежие вакансии без опыта по всей Беларуси — на главной странице и в Telegram-канале.</p>
        <div class="hero-actions">
          <a class="btn btn-primary btn-lg" href="./">На главную {ARROW_SVG}</a>
          <a class="btn btn-lg" href="{CHANNEL_URL}" target="_blank" rel="noopener">Открыть канал в Telegram</a>
        </div>
      </div>
    </section>
  </main>
</body>
</html>
"""
    return body


def build_sitemap(updated_date: str) -> str:
    entries = [
        (SITE_URL, "1.0"),
        *[(city.url, "0.8") for city in CITIES],
    ]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, priority in entries:
        lines.extend(
            [
                "  <url>",
                f"    <loc>{loc}</loc>",
                f"    <lastmod>{updated_date}</lastmod>",
                "    <changefreq>daily</changefreq>",
                f"    <priority>{priority}</priority>",
                "  </url>",
            ]
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    updated_dt = datetime.now(MINSK_TZ)

    jobs = fetch_jobs()
    if jobs is None:
        if (DOCS / "index.html").exists():
            print("Витрина недоступна — оставляю прошлую версию сайта без изменений.")
            return
        print("Витрина недоступна, а собранного сайта ещё нет — собираю без вакансий.")
        jobs = []

    (DOCS / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS / "index.html").write_text(build_home(jobs, updated_dt), encoding="utf-8")
    for city in CITIES:
        city_dir = DOCS / city.slug
        city_dir.mkdir(parents=True, exist_ok=True)
        (city_dir / "index.html").write_text(
            build_city(city, jobs, updated_dt), encoding="utf-8"
        )
    (DOCS / "404.html").write_text(build_404(), encoding="utf-8")
    (DOCS / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\n"
        f"Sitemap: {SITE_URL}sitemap.xml\n",
        encoding="utf-8",
    )
    (DOCS / "sitemap.xml").write_text(
        build_sitemap(updated_dt.date().isoformat()), encoding="utf-8"
    )
    print(
        f"Сайт собран: главная + {len(CITIES)} городов, вакансий в витрине: {len(jobs)}."
    )


if __name__ == "__main__":
    main()
