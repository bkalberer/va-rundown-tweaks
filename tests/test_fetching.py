"""Calendar cache (B2), shared upstream calls (K4), ESV/Last.fm proxies (K3)."""

import asyncio
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, flush_store

from custom_components.va_rundown_tweaks import websocket as ws
from custom_components.va_rundown_tweaks.const import DOMAIN

ICS = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Dentist\nEND:VEVENT\nEND:VCALENDAR\n"
URL = "https://outlook.example/cal.ics"


async def test_calendar_survives_restart_and_failures_are_shared(hass: HomeAssistant, aioclient_mock, hass_storage):
    aioclient_mock.get(URL, text=ICS)
    cache = ws.CalendarCache(hass)
    text, _, stale = await cache.async_get(URL)
    assert text == ICS and not stale
    await flush_store(cache._store)

    # "Restart": a new cache, Outlook now down.
    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, exc=aiohttp.ClientError("down"))
    restarted = ws.CalendarCache(hass)
    with patch.object(ws, "CALENDAR_REUSE_SECONDS", 0):
        results = await asyncio.gather(*(restarted.async_get(URL) for _ in range(3)))
        assert all(r[0] == ICS and r[2] for r in results)
        assert aioclient_mock.call_count == 1  # one fetch for three screens
        await restarted.async_get(URL)
        assert aioclient_mock.call_count == 1  # failure remembered for a minute


async def test_calendar_failure_without_copy_raises(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(URL, exc=aiohttp.ClientError("down"))
    with pytest.raises(ws._FetchError):
        await ws.CalendarCache(hass).async_get(URL)


async def _client(hass, hass_ws_client, options):
    assert await async_setup_component(hass, "websocket_api", {})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options, state=ConfigEntryState.LOADED)
    entry.add_to_hass(hass)
    ws.async_register_websocket_commands(hass)
    return await hass_ws_client(hass)


async def test_lastfm_proxy_is_shared(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(ws.LASTFM_API, json={"recenttracks": {"track": [{"name": "Song", "@attr": {"nowplaying": "true"}}]}})
    client = await _client(hass, hass_ws_client, {"lastfm_key": "K", "lastfm_user": "ben"})
    for i in (1, 2):
        await client.send_json({"id": i, "type": f"{DOMAIN}/lastfm"})
        msg = await client.receive_json()
        assert msg["success"], msg
        assert msg["result"]["recenttracks"]["track"][0]["name"] == "Song"
    assert aioclient_mock.call_count == 1
    assert "api_key=K" in str(aioclient_mock.mock_calls[0][1])


async def test_esv_proxy(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(ws.ESV_API, json={"canonical": "John 3:16", "passages": ["For God so loved"]})
    client = await _client(hass, hass_ws_client, {"esv_key": "E"})
    await client.send_json({"id": 1, "type": f"{DOMAIN}/esv", "ref": "John 3:16"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"] == {"canonical": "John 3:16", "passages": ["For God so loved"]}
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == "Token E"


async def test_wmata_error_is_cached_briefly(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{ws.WMATA_API}/Incidents.svc/json/Incidents", status=500)
    client = await _client(hass, hass_ws_client, {"wmata_key": "W", "wmata_stations": "N06"})
    for i in (1, 2):
        await client.send_json({"id": i, "type": f"{DOMAIN}/wmata", "kind": "incidents"})
        msg = await client.receive_json()
        assert not msg["success"] and msg["error"]["code"] == "http_error"
    assert aioclient_mock.call_count == 1


async def test_config_push(hass: HomeAssistant, hass_ws_client):
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from custom_components.va_rundown_tweaks.const import SIGNAL_OPTIONS_UPDATED

    client = await _client(hass, hass_ws_client, {})
    await client.send_json({"id": 1, "type": f"{DOMAIN}/subscribe_config"})
    assert (await client.receive_json())["success"]
    async_dispatcher_send(hass, SIGNAL_OPTIONS_UPDATED)
    msg = await client.receive_json()
    assert msg["type"] == "event" and msg["event"] == {"changed": True}


ACIS_META = {
    "meta": [
        # Closer, but stopped reporting long ago: skipped.
        {"uid": 1, "name": "OLD FARM", "ll": [-77.35, 38.95], "valid_daterange": [["1948-08-01", "1954-07-31"]]},
        {"uid": 2, "name": "WASHINGTON DULLES INTL AP", "ll": [-77.447, 38.935], "valid_daterange": [["1960-04-01", "2099-01-01"]]},
    ]
}
ACIS_DAY = {"meta": {"name": "WASHINGTON DULLES INTL AP"}, "smry": [[["79", "1985-11-20"]], [["18", "1980-11-20"]], ["54.8"], ["34.4"]]}


async def test_almanac_uses_nearest_station_with_normals(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{ws.ACIS_API}/StnMeta", json=ACIS_META)
    aioclient_mock.get(f"{ws.ACIS_API}/StnData", json=ACIS_DAY)
    client = await _client(hass, hass_ws_client, {"latitude": 38.95, "longitude": -77.35})
    for i in (1, 2):
        await client.send_json({"id": i, "type": f"{DOMAIN}/almanac"})
        msg = await client.receive_json()
        assert msg["success"], msg
    result = msg["result"]
    assert result["station"] == "Washington Dulles Intl Ap"
    assert (result["record_high"], result["record_high_year"]) == (79.0, 1985)
    assert (result["record_low"], result["record_low_year"]) == (18.0, 1980)
    assert (result["normal_high"], result["normal_low"], result["since"]) == (54.8, 34.4, 1960)
    # One lookup and one day's data, shared by both requests.
    assert aioclient_mock.call_count == 2
    assert '"uid": 2' in str(aioclient_mock.mock_calls[1][1].query["params"])


async def test_almanac_without_normals_is_an_error_not_a_guess(hass: HomeAssistant, hass_ws_client, aioclient_mock):
    aioclient_mock.get(f"{ws.ACIS_API}/StnMeta", json=ACIS_META)
    aioclient_mock.get(f"{ws.ACIS_API}/StnData", json={**ACIS_DAY, "smry": [[["79", "1985-11-20"]], [["18", "1980-11-20"]], ["M"], ["M"]]})
    client = await _client(hass, hass_ws_client, {"latitude": 38.95, "longitude": -77.35})
    await client.send_json({"id": 1, "type": f"{DOMAIN}/almanac"})
    msg = await client.receive_json()
    assert not msg["success"] and msg["error"]["code"] == "no_station"
