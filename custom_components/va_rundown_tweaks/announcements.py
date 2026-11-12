"""Tell open Rundown screens about spoken announcements.

Watches the calls that speak a message on a speaker: chime_tts.say/say_url,
and assist_satellite.announce, which View Assist announcements and the voice
"broadcast" command both use. Each screen receives the message, the speakers
it was played on and their rooms, and decides for itself whether to show it.
"""

from __future__ import annotations

import time
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids

from .const import DOMAIN

ANNOUNCING_SERVICES = {
    ("chime_tts", "say"),
    ("chime_tts", "say_url"),
    ("assist_satellite", "announce"),
}
SPEAKER_DOMAINS = ("media_player", "assist_satellite")
WS_SUBSCRIBE = f"{DOMAIN}/subscribe_announcements"
SIGNAL_ANNOUNCEMENT = f"{DOMAIN}_announcement"
# An automation that says the same words through both Chime TTS and a
# satellite is one announcement with more speakers, not two.
MERGE_SECONDS = 30


def _is_loaded(hass: HomeAssistant) -> bool:
    return any(e.state is ConfigEntryState.LOADED for e in hass.config_entries.async_entries(DOMAIN))


def _speakers(hass: HomeAssistant, service_data: dict[str, Any]) -> set[str]:
    selected = async_extract_referenced_entity_ids(hass, TargetSelection(service_data))
    return {
        entity_id
        for entity_id in selected.referenced | selected.indirectly_referenced
        if entity_id.split(".")[0] in SPEAKER_DOMAINS
    }


def _rooms(hass: HomeAssistant, speakers: set[str]) -> list[str]:
    """Area of each speaker, or its own name when it has no area."""
    ent_reg, dev_reg, area_reg = er.async_get(hass), dr.async_get(hass), ar.async_get(hass)
    rooms: set[str] = set()
    for entity_id in speakers:
        entry = ent_reg.async_get(entity_id)
        device = dev_reg.async_get(entry.device_id) if entry and entry.device_id else None
        area_id = (entry.area_id if entry else None) or (device.area_id if device else None)
        area = area_reg.async_get_area(area_id) if area_id else None
        state = hass.states.get(entity_id)
        rooms.add(area.name if area else state.name if state else entity_id)
    return sorted(rooms)


@callback
def async_setup_announcements(hass: HomeAssistant) -> None:
    """Start watching for announcements (once per run)."""
    recent: dict[str, dict[str, Any]] = {}

    @callback
    def _on_service_call(event: Event) -> None:
        if (event.data["domain"], event.data["service"]) not in ANNOUNCING_SERVICES:
            return
        if not _is_loaded(hass):
            return  # disabled: nothing of the integration keeps running
        data = event.data.get("service_data") or {}
        message = str(data.get("message") or "").strip()
        if not message:
            return  # a chime or audio file with nothing to read
        now = time.monotonic()
        for text in [t for t, r in recent.items() if now - r["at"] > MERGE_SECONDS]:
            del recent[text]
        item = recent.setdefault(message, {"id": uuid4().hex, "speakers": set()})
        item["at"] = now
        item["speakers"] |= _speakers(hass, data)
        async_dispatcher_send(
            hass,
            SIGNAL_ANNOUNCEMENT,
            {
                "id": item["id"],
                "message": message,
                "speakers": sorted(item["speakers"]),
                "rooms": _rooms(hass, item["speakers"]),
            },
        )

    hass.bus.async_listen(EVENT_CALL_SERVICE, _on_service_call)
    websocket_api.async_register_command(hass, ws_subscribe_announcements)


@websocket_api.websocket_command({vol.Required("type"): WS_SUBSCRIBE})
@callback
def ws_subscribe_announcements(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send this screen every announcement from now on."""
    if not _is_loaded(hass):
        connection.send_error(msg["id"], "not_loaded", "View Assist Rundown Tweaks is not set up")
        return

    @callback
    def _forward(announcement: dict[str, Any]) -> None:
        connection.send_message(websocket_api.event_message(msg["id"], announcement))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_ANNOUNCEMENT, _forward)
    connection.send_result(msg["id"])
