"""Websocket API used by the Rundown page."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    BUILTIN_FEEDS,
    CONF_BG_FOLDER,
    CONF_MS_REFRESH_TOKEN,
    CONF_TODO_SOURCE,
    CONF_WMATA_KEY,
    CONF_WMATA_STATIONS,
    DOMAIN,
    FETCH_MAX_BYTES,
    FETCH_TIMEOUT,
    WS_CONFIG,
    WS_FETCH,
    WS_SAVE_LAYOUT,
    WS_SAVE_TODO_TOKEN,
    WS_STATUS,
    WS_WMATA,
)
from .http import list_photos, resolve_photo_folder
from .rundown_config import (
    build_page_config,
    fetch_url_for_source,
    options_from_page_layout,
    photo_urls,
    split_csv,
)

_LOGGER = logging.getLogger(__name__)

FETCH_SOURCES = ["ics", "custom", *BUILTIN_FEEDS]


@callback
def async_register_websocket_commands(hass: HomeAssistant) -> None:
    """Register the integration's websocket commands."""
    websocket_api.async_register_command(hass, ws_status)
    websocket_api.async_register_command(hass, ws_get_config)
    websocket_api.async_register_command(hass, ws_save_layout)
    websocket_api.async_register_command(hass, ws_save_todo_token)
    websocket_api.async_register_command(hass, ws_fetch)
    websocket_api.async_register_command(hass, ws_wmata)


def _loaded_entry(hass: HomeAssistant) -> ConfigEntry | None:
    return next(
        (
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
        ),
        None,
    )


def _not_loaded(connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    connection.send_error(msg["id"], "not_loaded", "View Assist Rundown Tweaks is not set up")


async def async_page_config(
    hass: HomeAssistant, entry: ConfigEntry, *, is_admin: bool
) -> dict[str, Any]:
    """Build the page config for an entry (shared with diagnostics)."""

    def _photos() -> list[str]:
        folder = resolve_photo_folder(hass, entry.options.get(CONF_BG_FOLDER))
        return photo_urls(entry.options, list_photos(folder))

    photos = await hass.async_add_executor_job(_photos)
    return build_page_config(
        entry.options,
        photos=photos,
        is_admin=is_admin,
        default_lat=hass.config.latitude,
        default_lon=hass.config.longitude,
    )


@websocket_api.websocket_command({vol.Required("type"): WS_STATUS})
@callback
def ws_status(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tell open Rundown / sky pages whether the integration is running.

    Pages poll this so disabling the integration stops them within a minute.
    """
    connection.send_result(msg["id"], {"loaded": _loaded_entry(hass) is not None})


@websocket_api.websocket_command({vol.Required("type"): WS_CONFIG})
@websocket_api.async_response
async def ws_get_config(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the page config to any authenticated user.

    The page calls third-party APIs (Pirate Weather, WMATA, ESV, Last.fm,
    Microsoft Graph) straight from the browser, so those keys are sent to
    signed-in Home Assistant users. That replaces the previous setup, where
    the same keys sat in a JSON file anyone could read from /local.
    """
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    connection.send_result(
        msg["id"], await async_page_config(hass, entry, is_admin=connection.user.is_admin)
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SAVE_LAYOUT,
        vol.Optional("layout"): dict,
        vol.Optional("hidden_widgets"): [str],
        vol.Optional("ticker_height"): vol.Any(None, vol.Coerce(int)),
        vol.Optional("wx_rotation_enabled"): bool,
        vol.Optional("wx_slides"): [dict],
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save_layout(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Persist the in-page layout / weather-rotation editors (admins only)."""
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    updates = options_from_page_layout(msg)
    hass.config_entries.async_update_entry(entry, options={**entry.options, **updates})
    connection.send_result(msg["id"], {"saved": sorted(updates)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_SAVE_TODO_TOKEN,
        vol.Required("refresh_token"): vol.All(str, vol.Length(min=1, max=8192)),
    }
)
@websocket_api.async_response
async def ws_save_todo_token(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Store a rotated Microsoft To Do refresh token.

    Open to any signed-in user because the kiosk that refreshes the token is
    usually not an admin; it can only replace this one field, and only while
    the Microsoft task source is selected.
    """
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    if entry.options.get(CONF_TODO_SOURCE) != "microsoft":
        connection.send_error(msg["id"], "not_allowed", "Microsoft To Do is not the task source")
        return
    if entry.options.get(CONF_MS_REFRESH_TOKEN) != msg["refresh_token"]:
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_MS_REFRESH_TOKEN: msg["refresh_token"]}
        )
    connection.send_result(msg["id"], {"saved": True})


@websocket_api.websocket_command(
    {vol.Required("type"): WS_FETCH, vol.Required("source"): vol.In(FETCH_SOURCES)}
)
@websocket_api.async_response
async def ws_fetch(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Fetch the calendar or a ticker feed server-side.

    Accepts a source id rather than a URL, so it cannot be used as an open
    proxy and the private ICS link never has to reach the browser or a
    third-party CORS proxy.
    """
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    url = fetch_url_for_source(entry.options, msg["source"])
    if url is None:
        connection.send_error(msg["id"], "not_configured", f"No URL for {msg['source']}")
        return

    try:
        if msg["source"] == "ics":
            text = await _async_fetch_calendar(hass, url)
        else:
            text = await _async_get_text(async_get_clientsession(hass), url)
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], {"status": 200, "text": text})


class _FetchError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


async def _async_read_body(resp: aiohttp.ClientResponse) -> bytes:
    """The whole response body, refusing anything over FETCH_MAX_BYTES.

    resp.content.read(n) is not "read n bytes": it returns as soon as some
    data has arrived, so a body sent in several pieces (Outlook streams its
    calendars) came back cut short.
    """
    body = bytearray()
    async for chunk in resp.content.iter_chunked(64 * 1024):
        body += chunk
        if len(body) > FETCH_MAX_BYTES:
            raise _FetchError("too_large", "Response exceeded size limit")
    return bytes(body)


async def _async_get_text(session: aiohttp.ClientSession, url: str) -> str:
    try:
        async with asyncio.timeout(FETCH_TIMEOUT):
            async with session.get(url, headers={"User-Agent": "HomeAssistant-VA-Rundown"}) as resp:
                status = resp.status
                charset = resp.charset or "utf-8"
                body = await _async_read_body(resp)
    except (TimeoutError, aiohttp.ClientError, OSError) as err:
        raise _FetchError("fetch_failed", str(err) or type(err).__name__) from err
    if status >= 400:
        raise _FetchError("http_error", f"HTTP {status}")
    return body.decode(charset, errors="replace")


DATA_CALENDAR = f"{DOMAIN}_calendar"
CALENDAR_REUSE_SECONDS = 60
CALENDAR_KEEP_SECONDS = 6 * 3600


async def _async_fetch_calendar(hass: HomeAssistant, url: str) -> str:
    """Fetch the published calendar; on failure, serve a recent good copy.

    A copy that doesn't end in END:VCALENDAR was cut off and counts as a
    failure. Every Rundown screen polls, so a result is shared between
    them for a minute.
    """
    now = time.monotonic()
    last: dict[str, Any] | None = hass.data.get(DATA_CALENDAR)
    if last and last["url"] != url:
        last = None
    if last and now - last["fetched"] < CALENDAR_REUSE_SECONDS:
        return last["text"]
    try:
        text = await _async_get_text(async_get_clientsession(hass), url)
        if not text.rstrip().endswith("END:VCALENDAR"):
            raise _FetchError("incomplete", "Calendar feed was cut off")
    except _FetchError as err:
        if last and now - last["fetched"] < CALENDAR_KEEP_SECONDS:
            _LOGGER.warning("Calendar fetch failed (%s); showing the last good copy", err)
            return last["text"]
        raise
    hass.data[DATA_CALENDAR] = {"url": url, "text": text, "fetched": now}
    return text


WMATA_API = "https://api.wmata.com"
# kind -> (path, seconds a response is reused). Every open Rundown screen
# polls Metro every 30s; sharing responses keeps them inside WMATA's quota.
WMATA_KINDS = {
    "predictions": ("/StationPrediction.svc/json/GetPrediction/{station}", 15),
    "stations": ("/Rail.svc/json/jStations", 24 * 3600),
    "incidents": ("/Incidents.svc/json/Incidents", 60),
}
DATA_WMATA_CACHE = f"{DOMAIN}_wmata_cache"


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_WMATA,
        vol.Required("kind"): vol.In(list(WMATA_KINDS)),
        vol.Optional("station"): str,
    }
)
@websocket_api.async_response
async def ws_wmata(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Fetch WMATA data server-side with the configured key.

    Some TV browsers can't reach api.wmata.com themselves; going through
    Home Assistant only needs the connection they already have. Only the
    configured stations can be asked for, so this is not an open proxy.
    """
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    key = (entry.options.get(CONF_WMATA_KEY) or "").strip()
    if not key:
        connection.send_error(msg["id"], "not_configured", "No WMATA API key configured")
        return
    path, ttl = WMATA_KINDS[msg["kind"]]
    if msg["kind"] == "predictions":
        station = msg.get("station", "")
        if station not in split_csv(entry.options.get(CONF_WMATA_STATIONS)):
            connection.send_error(msg["id"], "not_allowed", f"{station!r} is not a configured station")
            return
        path = path.format(station=station)

    cache: dict[str, tuple[float, Any]] = hass.data.setdefault(DATA_WMATA_CACHE, {})
    now = time.monotonic()
    if (hit := cache.get(path)) and hit[0] > now:
        connection.send_result(msg["id"], hit[1])
        return

    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(FETCH_TIMEOUT):
            async with session.get(f"{WMATA_API}{path}", headers={"api_key": key}) as resp:
                status = resp.status
                body = await _async_read_body(resp)
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    except (TimeoutError, aiohttp.ClientError) as err:
        connection.send_error(msg["id"], "fetch_failed", str(err) or type(err).__name__)
        return
    if status >= 400:
        connection.send_error(msg["id"], "http_error", f"WMATA HTTP {status}")
        return
    try:
        data = json.loads(body)
    except ValueError:
        connection.send_error(msg["id"], "bad_response", "WMATA returned invalid JSON")
        return
    cache[path] = (now + ttl, data)
    connection.send_result(msg["id"], data)
