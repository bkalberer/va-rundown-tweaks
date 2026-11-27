"""Options are saved per section and never overwrite newer changes (X1, B3)."""

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.va_rundown_tweaks.const import DOMAIN

LAYOUT_FROM_PAGE = {"logo": {"cs": 2, "ce": 4, "rs": 1, "re": 2}}


async def _open(hass: HomeAssistant, options=None):
    # The flow only needs the integration's code, not a running frontend.
    hass.config.components.update({"frontend", "http", "lovelace", "panel_custom", "websocket_api"})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {"use_24h": False})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    return entry, result["flow_id"]


async def test_section_is_saved_on_submit(hass: HomeAssistant):
    entry, flow_id = await _open(hass)
    result = await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "display"})
    assert result["step_id"] == "display"
    data = {k.schema: (k.default() if callable(k.default) else None) for k in result["data_schema"].schema}
    data = {k: v for k, v in data.items() if v is not None}
    data["use_24h"] = True
    result = await hass.config_entries.options.async_configure(flow_id, data)
    assert result["type"] is FlowResultType.MENU
    # Saved without choosing Done.
    assert entry.options["use_24h"] is True
    result = await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "save"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["use_24h"] is True


async def test_page_layout_saved_meanwhile_is_kept(hass: HomeAssistant):
    entry, flow_id = await _open(hass)
    result = await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "display"})
    # The page saves a dragged layout while the dialog is open.
    hass.config_entries.async_update_entry(entry, options={**entry.options, "layout": LAYOUT_FROM_PAGE})
    data = {k.schema: k.default() for k in result["data_schema"].schema if callable(k.default)}
    data["use_24h"] = True
    await hass.config_entries.options.async_configure(flow_id, data)
    await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "save"})
    assert entry.options["layout"] == LAYOUT_FROM_PAGE
    assert entry.options["use_24h"] is True


async def test_now_playing_music_assistant(hass: HomeAssistant):
    entry, flow_id = await _open(hass)
    result = await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "now_playing"})
    assert result["step_id"] == "now_playing"
    await hass.config_entries.options.async_configure(
        flow_id, {"nowplaying_source": "music_assistant", "nowplaying_entities": ["media_player.kitchen"]}
    )
    assert entry.options["nowplaying_source"] == "music_assistant"
    assert entry.options["nowplaying_entities"] == ["media_player.kitchen"]


async def test_m3_luxe_theme_can_be_chosen(hass: HomeAssistant):
    entry, flow_id = await _open(hass)
    result = await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "display"})
    data = {k.schema: k.default() for k in result["data_schema"].schema if callable(k.default)}
    assert data["theme"] == "rundown"
    data["theme"] = "m3_luxe"
    await hass.config_entries.options.async_configure(flow_id, data)
    assert entry.options["theme"] == "m3_luxe"
