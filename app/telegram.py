"""Вызовы Telegram Bot API."""

from __future__ import annotations

import asyncio

import httpx

API_BASE = "https://api.telegram.org"


class TelegramError(RuntimeError):
    pass


async def _call(
    client: httpx.AsyncClient,
    token: str,
    method: str,
    *,
    payload: dict | None = None,
    files: dict | None = None,
    max_attempts: int = 3,
) -> dict | list:
    url = f"{API_BASE}/bot{token}/{method}"
    last_error = ""
    for attempt in range(1, max_attempts + 1):
        try:
            if files:
                response = await client.post(url, data=payload, files=files)
            else:
                response = await client.post(url, json=payload)
        except httpx.HTTPError as e:
            last_error = f"{type(e).__name__}: {e}"
            if attempt < max_attempts:
                await asyncio.sleep(2**attempt)
                continue
            break

        try:
            data = response.json()
        except ValueError:
            data = {}

        if response.status_code == 200 and data.get("ok"):
            return data["result"]

        description = data.get("description") or response.text[:300]
        last_error = f"HTTP {response.status_code}: {description}"
        if response.status_code == 429:
            retry_after = int(data.get("parameters", {}).get("retry_after", 5))
            await asyncio.sleep(retry_after + 1)
            continue
        if response.status_code >= 500 and attempt < max_attempts:
            await asyncio.sleep(2**attempt)
            continue
        if response.status_code == 400:
            break

    raise TelegramError(f"{method}: {last_error}")


async def send_message(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str | int,
    text: str,
    *,
    reply_markup: dict | None = None,
    disable_notification: bool = False,
    max_attempts: int = 3,
) -> dict:
    payload: dict = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
        "disable_notification": disable_notification,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    result = await _call(
        client, token, "sendMessage", payload=payload, max_attempts=max_attempts
    )
    return result if isinstance(result, dict) else {}


async def send_photo(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str | int,
    photo: str,
    caption: str,
    *,
    reply_markup: dict | None = None,
    max_attempts: int = 3,
) -> dict:
    payload: dict = {
        "chat_id": chat_id,
        "photo": photo,
        "caption": caption,
        "parse_mode": "HTML",
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup
    result = await _call(
        client, token, "sendPhoto", payload=payload, max_attempts=max_attempts
    )
    return result if isinstance(result, dict) else {}


async def get_updates(
    client: httpx.AsyncClient,
    token: str,
    *,
    offset: int,
    timeout: int = 20,
) -> list[dict]:
    payload: dict = {
        "offset": offset,
        "timeout": timeout,
        "allowed_updates": ["message"],
    }
    result = await _call(client, token, "getUpdates", payload=payload, max_attempts=2)
    return result if isinstance(result, list) else []


async def pin_chat_message(
    client: httpx.AsyncClient, token: str, chat_id: str | int, message_id: int
) -> None:
    await _call(
        client,
        token,
        "pinChatMessage",
        payload={
            "chat_id": chat_id,
            "message_id": message_id,
            "disable_notification": True,
        },
    )


async def set_my_commands(
    client: httpx.AsyncClient, token: str, commands: list[dict]
) -> None:
    await _call(client, token, "setMyCommands", payload={"commands": commands})


async def set_my_description(
    client: httpx.AsyncClient, token: str, description: str
) -> None:
    await _call(client, token, "setMyDescription", payload={"description": description})


async def set_my_short_description(
    client: httpx.AsyncClient, token: str, short_description: str
) -> None:
    await _call(
        client,
        token,
        "setMyShortDescription",
        payload={"short_description": short_description},
    )


async def edit_message_reply_markup(
    client: httpx.AsyncClient,
    token: str,
    chat_id: str | int,
    message_id: int,
    reply_markup: dict,
) -> None:
    await _call(
        client,
        token,
        "editMessageReplyMarkup",
        payload={
            "chat_id": chat_id,
            "message_id": message_id,
            "reply_markup": reply_markup,
        },
    )


async def delete_webhook(client: httpx.AsyncClient, token: str) -> None:
    await _call(client, token, "deleteWebhook", payload={"drop_pending_updates": False})
