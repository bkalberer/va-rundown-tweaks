"""Websocket API used by the Rundown page."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
import hashlib
import json
import logging
import time
from typing import Any
from urllib.parse import urlencode

import aiohttp
import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    BUILTIN_FEEDS,
    CONF_BG_FOLDER,
    CONF_BG_IMMICH_ALBUM,
    CONF_BG_SOURCE,
    CONF_ESV_KEY,
    CONF_LASTFM_KEY,
    CONF_LASTFM_USER,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MS_REFRESH_TOKEN,
    CONF_TODO_SOURCE,
    CONF_WMATA_KEY,
    CONF_WMATA_STATIONS,
    DOMAIN,
    FETCH_MAX_BYTES,
    FETCH_TIMEOUT,
    SIGNAL_OPTIONS_UPDATED,
    WS_ALMANAC,
    WS_CONFIG,
    WS_ESV,
    WS_FETCH,
    WS_LASTFM,
    WS_SAVE_LAYOUT,
    WS_SAVE_TODO_TOKEN,
    WS_STATUS,
    WS_SUBSCRIBE_CONFIG,
    WS_WMATA,
)
from .http import list_photos, resolve_photo_folder
from .immich import album_photo_urls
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
    websocket_api.async_register_command(hass, ws_esv)
    websocket_api.async_register_command(hass, ws_lastfm)
    websocket_api.async_register_command(hass, ws_almanac)
    websocket_api.async_register_command(hass, ws_subscribe_config)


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

    if entry.options.get(CONF_BG_SOURCE) == "immich":
        album = entry.options.get(CONF_BG_IMMICH_ALBUM) or ""
        photos = await album_photo_urls(hass, album) if album else []
    else:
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
            text, fetched_at, stale = await _calendar(hass).async_get(url)
        else:
            text = await _async_get_text(async_get_clientsession(hass), url)
            fetched_at, stale = time.time(), False
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(
        msg["id"],
        {
            "status": 200,
            "text": text,
            # The page labels a card "as of …" when it is showing an old copy.
            "fetched_at": dt_util.utc_from_timestamp(fetched_at).isoformat(),
            "stale": stale,
        },
    )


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


async def _async_get_text(
    session: aiohttp.ClientSession, url: str, timeout: float = FETCH_TIMEOUT
) -> str:
    try:
        async with asyncio.timeout(timeout):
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
CALENDAR_STORAGE_KEY = f"{DOMAIN}.calendar"
CALENDAR_REUSE_SECONDS = 60
# A good copy stands in for a feed that won't load for up to a day; the page
# says how old it is.
CALENDAR_KEEP_SECONDS = 24 * 3600
# After a failed fetch, screens get the old copy straight away for a minute
# instead of each waiting out its own timeout.
CALENDAR_RETRY_SECONDS = 60
# Published Outlook calendars are slow to generate.
CALENDAR_TIMEOUT = 40


def _url_key(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


class CalendarCache:
    """The published calendar, shared by every screen.

    The last good copy is kept in a Store so it survives a restart: an
    Outlook outage right after Home Assistant restarts no longer empties the
    agenda. One fetch runs at a time, and a failure is remembered briefly.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialise."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, 1, CALENDAR_STORAGE_KEY)
        self._last: dict[str, Any] | None = None  # {"url", "text", "fetched"} (wall clock)
        self._loaded = False
        self._failed_at = 0.0  # monotonic
        self._failure: _FetchError | None = None
        self._inflight: asyncio.Future[tuple[str, float, bool]] | None = None

    async def _async_load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        data = await self._store.async_load()
        if data and isinstance(data.get("text"), str):
            self._last = data

    def _good_copy(self, url: str) -> dict[str, Any] | None:
        last = self._last
        if last and last.get("url") == _url_key(url) and time.time() - last["fetched"] < CALENDAR_KEEP_SECONDS:
            return last
        return None

    async def async_get(self, url: str) -> tuple[str, float, bool]:
        """Return (text, fetched_at, stale)."""
        await self._async_load()
        last = self._good_copy(url)
        if last and time.time() - last["fetched"] < CALENDAR_REUSE_SECONDS:
            return last["text"], last["fetched"], False
        if self._failure and time.monotonic() - self._failed_at < CALENDAR_RETRY_SECONDS:
            if last:
                return last["text"], last["fetched"], True
            raise self._failure
        if self._inflight is None:
            self._inflight = self.hass.async_create_task(self._async_fetch(url))
        inflight = self._inflight
        try:
            return await asyncio.shield(inflight)
        finally:
            if inflight.done() and self._inflight is inflight:
                self._inflight = None

    async def _async_fetch(self, url: str) -> tuple[str, float, bool]:
        try:
            text = await _async_get_text(async_get_clientsession(self.hass), url, CALENDAR_TIMEOUT)
            if not text.rstrip().endswith("END:VCALENDAR"):
                raise _FetchError("incomplete", "Calendar feed was cut off")
        except _FetchError as err:
            self._failure, self._failed_at = err, time.monotonic()
            if last := self._good_copy(url):
                _LOGGER.warning("Calendar fetch failed (%s); showing the copy from %s", err,
                                dt_util.as_local(dt_util.utc_from_timestamp(last["fetched"])).strftime("%H:%M"))
                return last["text"], last["fetched"], True
            raise
        self._failure = None
        now = time.time()
        self._last = {"url": _url_key(url), "text": text, "fetched": now}
        self._store.async_delay_save(lambda: self._last or {}, 10)
        return text, now, False


def _calendar(hass: HomeAssistant) -> CalendarCache:
    if (cache := hass.data.get(DATA_CALENDAR)) is None:
        cache = hass.data[DATA_CALENDAR] = CalendarCache(hass)
    return cache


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

    async def _fetch() -> Any:
        session = async_get_clientsession(hass)
        try:
            async with asyncio.timeout(FETCH_TIMEOUT):
                async with session.get(f"{WMATA_API}{path}", headers={"api_key": key}) as resp:
                    status = resp.status
                    body = await _async_read_body(resp)
        except (TimeoutError, aiohttp.ClientError) as err:
            raise _FetchError("fetch_failed", str(err) or type(err).__name__) from err
        if status >= 400:
            raise _FetchError("http_error", f"WMATA HTTP {status}")
        try:
            return json.loads(body)
        except ValueError as err:
            raise _FetchError("bad_response", "WMATA returned invalid JSON") from err

    try:
        data = await _async_shared(hass, DATA_WMATA_CACHE, path, ttl, _fetch)
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], data)


# A failed upstream call is answered from memory for this long, so a dead
# key or an outage costs one request per interval, not one per screen.
ERROR_REUSE_SECONDS = 10


async def _async_shared(
    hass: HomeAssistant,
    bucket: str,
    key: str,
    ttl: float,
    fetch: Callable[[], Awaitable[Any]],
) -> Any:
    """Cache a fetch for ttl seconds and share one in-flight request.

    Screens that ask while a request is running wait for that request
    instead of starting their own. Errors (_FetchError) are cached briefly.
    """
    entries: dict[str, dict[str, Any]] = hass.data.setdefault(bucket, {})
    now = time.monotonic()
    entry = entries.get(key)
    if entry and entry["until"] > now:
        if "error" in entry:
            raise entry["error"]
        return entry["data"]
    if entry and (task := entry.get("task")) is not None:
        return await asyncio.shield(task)

    async def _run() -> Any:
        try:
            data = await fetch()
        except _FetchError as err:
            entries[key] = {"until": time.monotonic() + ERROR_REUSE_SECONDS, "error": err}
            raise
        except BaseException:
            entries.pop(key, None)
            raise
        entries[key] = {"until": time.monotonic() + ttl, "data": data}
        return data

    task = hass.async_create_task(_run())
    entries[key] = {"until": 0, "task": task}
    return await asyncio.shield(task)


ESV_API = "https://api.esv.org/v3/passage/text/"
ESV_PARAMS = {
    "include-headings": "false",
    "include-footnotes": "false",
    "include-verse-numbers": "false",
    "include-short-copyright": "false",
    "include-passage-references": "false",
}
DATA_ESV_CACHE = f"{DOMAIN}_esv_cache"


@websocket_api.websocket_command(
    {vol.Required("type"): WS_ESV, vol.Required("ref"): vol.All(str, vol.Strip, vol.Length(min=1, max=80))}
)
@websocket_api.async_response
async def ws_esv(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Fetch one passage's ESV text with the configured key.

    The key used to be sent to every browser; now it stays in Home
    Assistant and a day's verse is fetched once for every screen.
    """
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    key = str(entry.options.get(CONF_ESV_KEY) or "").strip()
    if not key:
        connection.send_error(msg["id"], "not_configured", "No ESV API key configured")
        return
    ref = msg["ref"]

    async def _fetch() -> Any:
        url = f"{ESV_API}?{urlencode({'q': ref, **ESV_PARAMS})}"
        return await _async_get_json(hass, url, {"Authorization": f"Token {key}"}, "ESV")

    try:
        data = await _async_shared(hass, DATA_ESV_CACHE, ref, 24 * 3600, _fetch)
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(
        msg["id"], {"canonical": data.get("canonical"), "passages": data.get("passages") or []}
    )


LASTFM_API = "https://ws.audioscrobbler.com/2.0/"
DATA_LASTFM_CACHE = f"{DOMAIN}_lastfm_cache"
# Every screen polls every 15 s.
LASTFM_REUSE_SECONDS = 10


@websocket_api.websocket_command({vol.Required("type"): WS_LASTFM})
@websocket_api.async_response
async def ws_lastfm(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """The configured Last.fm user's latest track, fetched by Home Assistant."""
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    key = str(entry.options.get(CONF_LASTFM_KEY) or "").strip()
    user = str(entry.options.get(CONF_LASTFM_USER) or "").strip()
    if not key or not user:
        connection.send_error(msg["id"], "not_configured", "Last.fm is not configured")
        return

    async def _fetch() -> Any:
        query = {"method": "user.getrecenttracks", "user": user, "api_key": key, "limit": 1, "format": "json"}
        return await _async_get_json(hass, f"{LASTFM_API}?{urlencode(query)}", {}, "Last.fm")

    try:
        data = await _async_shared(hass, DATA_LASTFM_CACHE, user, LASTFM_REUSE_SECONDS, _fetch)
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], data)


# NOAA's Applied Climate Information System: official station records and
# 1991-2020 normals, free and keyless (US stations only).
ACIS_API = "https://data.rcc-acis.org"
DATA_ALMANAC_CACHE = f"{DOMAIN}_almanac_cache"
# Look for a station within about 50 miles of the configured location.
ALMANAC_SEARCH_DEG = 0.75
NORMALS_START = "1991-01-01"


def _acis_url(endpoint: str, params: dict[str, Any]) -> str:
    return f"{ACIS_API}/{endpoint}?{urlencode({'params': json.dumps(params)})}"


def _acis_num(value: Any) -> float | None:
    """ACIS sends numbers as strings, with "M" for missing and "T" for trace."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _nearby_stations(meta: dict[str, Any], lat: float, lon: float, today: str) -> list[dict[str, Any]]:
    """Stations still reporting with a record that covers the normals period, nearest first."""
    cutoff = (date.fromisoformat(today) - timedelta(days=14)).isoformat()
    found = []
    for stn in meta.get("meta") or []:
        ranges = [r for r in stn.get("valid_daterange") or [] if len(r) == 2]
        ll = stn.get("ll") or []
        if not ranges or len(ll) != 2 or stn.get("uid") is None:
            continue
        start, end = ranges[0]
        if start > NORMALS_START or end < cutoff:
            continue
        found.append({**stn, "_since": int(start[:4]), "_dist": (ll[0] - lon) ** 2 + (ll[1] - lat) ** 2})
    return sorted(found, key=lambda s: s["_dist"])


def _day_elems(month_day: str) -> list[dict[str, Any]]:
    by_day = ["year", month_day, month_day]
    base = {"interval": "dly", "duration": "dly", "smry_only": 1, "groupby": by_day}
    return [
        {**base, "name": "maxt", "smry": {"reduce": "max", "add": "date"}},
        {**base, "name": "mint", "smry": {"reduce": "min", "add": "date"}},
        {**base, "name": "maxt", "normal": "1", "smry": "mean"},
        {**base, "name": "mint", "normal": "1", "smry": "mean"},
    ]


def parse_almanac(data: dict[str, Any]) -> dict[str, Any] | None:
    """Turn one StnData answer into the slide's numbers (°F), or None if incomplete."""
    smry = data.get("smry") or []
    if len(smry) != 4:
        return None
    try:
        (rec_hi, rec_hi_date), = smry[0]
        (rec_lo, rec_lo_date), = smry[1]
        norm_hi, norm_lo = smry[2][0], smry[3][0]
    except (TypeError, ValueError, IndexError):
        return None
    values = [_acis_num(v) for v in (rec_hi, rec_lo, norm_hi, norm_lo)]
    if any(v is None for v in values):
        return None
    meta = data.get("meta") or {}
    return {
        "station": str(meta.get("name") or "").title(),
        "record_high": values[0],
        "record_high_year": int(str(rec_hi_date)[:4]),
        "record_low": values[1],
        "record_low_year": int(str(rec_lo_date)[:4]),
        "normal_high": values[2],
        "normal_low": values[3],
    }


@websocket_api.websocket_command({vol.Required("type"): WS_ALMANAC})
@websocket_api.async_response
async def ws_almanac(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Today's record high/low and normals from the nearest NOAA station.

    Fetched once a day for every screen. Outside the US there is no
    station, and the page leaves the Almanac out of the rotation.
    """
    if (entry := _loaded_entry(hass)) is None:
        _not_loaded(connection, msg)
        return
    lat = entry.options.get(CONF_LATITUDE)
    lon = entry.options.get(CONF_LONGITUDE)
    lat = float(lat if lat is not None else hass.config.latitude)
    lon = float(lon if lon is not None else hass.config.longitude)
    today = dt_util.now().date().isoformat()

    async def _fetch() -> Any:
        box = [lon - ALMANAC_SEARCH_DEG, lat - ALMANAC_SEARCH_DEG, lon + ALMANAC_SEARCH_DEG, lat + ALMANAC_SEARCH_DEG]
        meta = await _async_get_json(
            hass,
            _acis_url("StnMeta", {"bbox": ",".join(f"{v:.4f}" for v in box), "elems": "maxt,mint",
                                  "meta": "uid,name,ll,valid_daterange"}),
            {},
            "NOAA ACIS",
        )
        # The nearest few, since a co-op station often has records but no normals.
        for stn in _nearby_stations(meta, lat, lon, today)[:4]:
            data = await _async_get_json(
                hass,
                _acis_url("StnData", {"uid": stn["uid"], "sdate": "por", "edate": today,
                                      "elems": _day_elems(today[5:]), "meta": "name"}),
                {},
                "NOAA ACIS",
            )
            if (result := parse_almanac(data)) is not None:
                return {**result, "since": stn["_since"], "date": today}
        raise _FetchError("no_station", "No NOAA station with records and normals near this location")

    try:
        data = await _async_shared(hass, DATA_ALMANAC_CACHE, f"{lat:.3f},{lon:.3f},{today}", 24 * 3600, _fetch)
    except _FetchError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], data)


async def _async_get_json(hass: HomeAssistant, url: str, headers: dict[str, str], what: str) -> Any:
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(FETCH_TIMEOUT):
            async with session.get(url, headers=headers) as resp:
                status = resp.status
                body = await _async_read_body(resp)
    except (TimeoutError, aiohttp.ClientError) as err:
        raise _FetchError("fetch_failed", str(err) or type(err).__name__) from err
    if status >= 400:
        raise _FetchError("http_error", f"{what} HTTP {status}")
    try:
        data = json.loads(body)
    except ValueError as err:
        raise _FetchError("bad_response", f"{what} returned invalid JSON") from err
    if not isinstance(data, dict):
        raise _FetchError("bad_response", f"{what} returned an unexpected response")
    return data


@websocket_api.websocket_command({vol.Required("type"): WS_SUBSCRIBE_CONFIG})
@callback
def ws_subscribe_config(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Tell an open page as soon as the options change, so it can reload."""
    if _loaded_entry(hass) is None:
        _not_loaded(connection, msg)
        return

    @callback
    def _forward() -> None:
        connection.send_message(websocket_api.event_message(msg["id"], {"changed": True}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_OPTIONS_UPDATED, _forward)
    connection.send_result(msg["id"])
