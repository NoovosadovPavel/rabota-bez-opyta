"""Сбор вакансий из открытых сайтов: rabota.by, praca.by, joblab.by."""

from __future__ import annotations

import asyncio
import html
import json
import re
import time

import httpx
from bs4 import BeautifulSoup

from .models import Vacancy, clean_text, format_salary

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 RabotaBezOpytaBot/1.0"
)

RABOTA_URL = "https://rabota.by/search/vacancy"
RABOTA_PARAMS = {
    "area": "16",  # вся Беларусь
    "experience": "noExperience",
    "education": "not_required_or_not_specified",
    "order_by": "publication_time",
}
PRACA_CATEGORIES = (
    "https://praca.by/rabota-bez-opyta/",
    "https://praca.by/razovaya-rabota/",
)
JOBLAB_HOME = "https://joblab.by/"

_EMPLOYMENT = {
    "FULL": "Постоянная работа",
    "PART": "Подработка",
    "PROJECT": "Временная / разовая работа",
    "PROBATION": "Стажировка",
    "VOLUNTEER": "Волонтёрство",
}
_NO_EXP_PHRASES = (
    "не имеет значения",
    "не требуется",
    "без опыта",
    "не предъявля",
)
_NO_EDU_PHRASES = (
    "не имеет значения",
    "не требуется",
    "не предъявля",
    "не указано",
)


def _normalize(value: str) -> str:
    return clean_text(value).lower()


def _is_no_experience(text: str) -> bool:
    low = _normalize(text)
    return not low or any(p in low for p in _NO_EXP_PHRASES)


def _is_no_education(text: str) -> bool:
    low = _normalize(text)
    return not low or any(p in low for p in _NO_EDU_PHRASES)


def _clean_praca_salary(text: str) -> str:
    """Убирает пояснения в скобках из зарплаты praca.by: «1 200 руб. ( премии )»."""
    value = clean_text(text)
    previous = None
    while value != previous:
        previous = value
        value = re.sub(r"\s*\([^()]*\)\s*$", "", value).strip()
    return value


def _employment_label(text: str) -> str:
    value = clean_text(text)
    low = value.lower()
    if low == "полная":
        return "Полная занятость"
    if low == "частичная":
        return "Частичная занятость"
    return value


def _interleave(groups: list[list[Vacancy]]) -> list[Vacancy]:
    """Чередует источники, сохраняя свежесть внутри каждого."""
    result: list[Vacancy] = []
    index = 0
    while True:
        added = False
        for group in groups:
            if index < len(group):
                result.append(group[index])
                added = True
        if not added:
            return result
        index += 1


async def _get(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    response = await client.get(url, **kwargs)
    response.raise_for_status()
    return response


# ---------------------------------------------------------------------------
# rabota.by
# ---------------------------------------------------------------------------


async def fetch_rabota(
    client: httpx.AsyncClient, *, max_pages: int = 1
) -> list[Vacancy]:
    items: list[Vacancy] = []
    for page in range(max_pages):
        params = {**RABOTA_PARAMS, "page": page}
        response = await _get(client, RABOTA_URL, params=params)
        match = re.search(
            r'<template[^>]*id="HH-Lux-InitialState"[^>]*>(.*?)</template>',
            response.text,
            re.S,
        )
        if not match:
            continue
        data = json.loads(html.unescape(match.group(1)))
        result = data.get("vacancySearchResult") or {}
        vacancies = result.get("vacancies") or []

        for raw in vacancies:
            if not isinstance(raw, dict):
                continue
            if raw.get("workExperience") not in (None, "", "noExperience"):
                continue
            vacancy_id = raw.get("vacancyId")
            if not vacancy_id:
                continue
            title = clean_text(str(raw.get("name") or ""))
            company_raw = raw.get("company") or {}
            company = clean_text(
                str(company_raw.get("visibleName") or company_raw.get("name") or "")
            )
            area = raw.get("area") or {}
            city = clean_text(str(area.get("name") or "Беларусь"))
            employment_type = str((raw.get("employment") or {}).get("@type") or "")
            employment = _EMPLOYMENT.get(employment_type, "")
            if employment_type == "FULL" and raw.get("acceptTemporary"):
                employment = "Постоянная / временная работа"
            salary = format_salary(raw.get("compensation") or {})
            links = raw.get("links") or {}
            link = str(
                links.get("desktop") or f"https://rabota.by/vacancy/{vacancy_id}"
            )
            published = raw.get("publicationTime") or {}
            ts = float(published.get("@timestamp") or 0)

            items.append(
                Vacancy(
                    key=f"rabota.by:{vacancy_id}",
                    source="rabota.by",
                    title=title,
                    company=company,
                    city=city,
                    salary=salary,
                    employment=employment,
                    link=link,
                    published_ts=ts,
                )
            )
        if len(vacancies) < 50:
            break
        await asyncio.sleep(0.3)
    return items


# ---------------------------------------------------------------------------
# praca.by
# ---------------------------------------------------------------------------


def _parse_int(text: str) -> int:
    match = re.search(r"(\d[\d\s]{2,})", text or "")
    if not match:
        return 0
    digits = re.sub(r"\D", "", match.group(1))
    return int(digits) if digits else 0


async def fetch_praca(client: httpx.AsyncClient) -> list[Vacancy]:
    items: list[Vacancy] = []
    seen_ids: set[str] = set()
    for url in PRACA_CATEGORIES:
        response = await _get(client, url)
        soup = BeautifulSoup(response.text, "html.parser")
        for article in soup.select("article"):
            link_tag = article.select_one("a.vac-small__title-link")
            if not link_tag:
                continue
            href = str(link_tag.get("href") or "")
            match = re.search(r"/vacancy/(\d+)/?", href)
            if not match:
                continue
            vacancy_id = match.group(1)
            if vacancy_id in seen_ids:
                continue
            exp_tag = article.select_one(".vac-small__experience")
            exp_text = clean_text(exp_tag.get_text(" ", strip=True)) if exp_tag else ""
            if not _is_no_experience(exp_text):
                continue

            title = clean_text(link_tag.get_text(" ", strip=True))
            company_tag = article.select_one(".vac-small__organization")
            company = clean_text(company_tag.get_text(" ", strip=True)) if company_tag else ""
            salary_tag = article.select_one(".vac-small__salary")
            salary = (
                _clean_praca_salary(salary_tag.get_text(" ", strip=True))
                if salary_tag
                else ""
            )
            city_tag = article.select_one(".vac-small__city")
            city = clean_text(city_tag.get_text(" ", strip=True)) if city_tag else ""
            if not city:
                city = "Беларусь"
            desc_tag = article.select_one(".vacancy__search-description")
            description = clean_text(desc_tag.get_text(" ", strip=True)) if desc_tag else ""
            time_tag = article.select_one(".vac-small__upped-time")
            time_text = _normalize(time_tag.get_text(" ", strip=True)) if time_tag else ""
            now = time.time()
            if "сегодня" in time_text or "час" in time_text or "минут" in time_text:
                ts = now
            elif "вчера" in time_text:
                ts = now - 86400
            else:
                ts = 0.0

            seen_ids.add(vacancy_id)
            items.append(
                Vacancy(
                    key=f"praca.by:{vacancy_id}",
                    source="praca.by",
                    title=title,
                    company=company,
                    city=city,
                    salary=salary,
                    employment="",
                    link=f"https://praca.by/vacancy/{vacancy_id}/",
                    published_ts=ts,
                    description=description,
                    needs_detail=True,
                )
            )
        await asyncio.sleep(0.3)
    return items


async def enrich_praca(client: httpx.AsyncClient, item: Vacancy) -> bool | None:
    """Проверяет требования к образованию/опыту на странице вакансии praca.by.

    True — подходит, False — не подходит, None — ошибка сети (повторить позже).
    """
    try:
        response = await _get(client, item.link)
    except httpx.HTTPError:
        return None
    soup = BeautifulSoup(response.text, "html.parser")

    exp_tag = soup.select_one("p.vacancy__experience") or soup.select_one(
        ".vacancy__experience"
    )
    if exp_tag and not _is_no_experience(exp_tag.get_text(" ", strip=True)):
        return False
    edu_tag = soup.select_one("p.vacancy__education") or soup.select_one(
        ".vacancy__education"
    )
    if edu_tag and not _is_no_education(edu_tag.get_text(" ", strip=True)):
        return False

    for block in soup.select(".vacancy__item"):
        text = clean_text(block.get_text(" ", strip=True))
        if text.startswith("Занятость:"):
            item.employment = _employment_label(text.split(":", 1)[1])
            break
    await asyncio.sleep(0.3)
    return True


# ---------------------------------------------------------------------------
# joblab.by
# ---------------------------------------------------------------------------


def _meta_description(page: str) -> str:
    match = re.search(
        r'<meta[^>]+name=["\']Description["\'][^>]+content=["\'](.*?)["\']',
        page,
        re.S | re.I,
    )
    if not match:
        return ""
    return html.unescape(match.group(1))


async def fetch_joblab(
    client: httpx.AsyncClient, *, known_keys: set[str] | None = None
) -> list[Vacancy]:
    known = known_keys or set()
    response = await _get(client, JOBLAB_HOME)
    soup = BeautifulSoup(response.text, "html.parser")
    links: list[str] = []
    for a in soup.select('a[href^="/vacancy/"]'):
        href = str(a.get("href") or "")
        if re.fullmatch(r"/vacancy/\d+", href) and href not in links:
            links.append(href)
    items: list[Vacancy] = []
    for href in links[:15]:
        vacancy_id = href.rsplit("/", 1)[-1]
        key = f"joblab.by:{vacancy_id}"
        if key in known:
            continue
        try:
            detail = await _get(client, f"https://joblab.by{href}")
        except httpx.HTTPError:
            continue
        desc = _meta_description(detail.text)
        m_title = re.search(r"Вакансия «(.+?)» в компании (.+?)\.", desc)
        m_city = re.search(r"Работа в городе (.+?)\.", desc)
        m_salary = re.search(r"Зарплата: (.+?)\.", desc)
        m_sched = re.search(r"График работы: (.+?)\.", desc)
        m_edu = re.search(r"Образование: (.+?)\.", desc)
        m_exp = re.search(r"Опыт работы: (.+?)\.", desc)
        if not m_title:
            continue
        exp_text = m_exp.group(1) if m_exp else ""
        edu_text = m_edu.group(1) if m_edu else ""
        if not _is_no_experience(exp_text) or not _is_no_education(edu_text):
            continue
        items.append(
            Vacancy(
                key=key,
                source="joblab.by",
                title=clean_text(m_title.group(1)),
                company=clean_text(m_title.group(2)),
                city=clean_text(m_city.group(1)) if m_city else "Беларусь",
                salary=clean_text(m_salary.group(1)) if m_salary else "",
                employment=clean_text(m_sched.group(1)) if m_sched else "",
                link=f"https://joblab.by{href}",
                published_ts=time.time(),
            )
        )
        await asyncio.sleep(0.2)
    return items


# ---------------------------------------------------------------------------


async def fetch_all(
    client: httpx.AsyncClient, *, known_keys: set[str] | None = None
) -> tuple[list[Vacancy], list[str]]:
    errors: list[str] = []
    fetchers = (
        ("rabota.by", fetch_rabota(client)),
        ("praca.by", fetch_praca(client)),
        ("joblab.by", fetch_joblab(client, known_keys=known_keys)),
    )
    results = await asyncio.gather(*(fut for _, fut in fetchers), return_exceptions=True)
    groups: list[list[Vacancy]] = []
    for (name, _), result in zip(fetchers, results, strict=False):
        if isinstance(result, Exception):
            errors.append(f"{name}: {type(result).__name__}: {result}")
        else:
            result.sort(key=lambda x: x.published_ts, reverse=True)
            groups.append(result)
    return _interleave(groups), errors
