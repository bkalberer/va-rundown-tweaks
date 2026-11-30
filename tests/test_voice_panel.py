"""The Voice panel only appears when Pipecat Assist is loaded."""

from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant

from custom_components.va_rundown_tweaks import frontend as fe
from custom_components.va_rundown_tweaks.const import VOICE_PANEL_URL_PATH


async def _registered_paths(hass: HomeAssistant, options):
    register = AsyncMock()
    with patch.object(fe.panel_custom, "async_register_panel", register), patch.object(
        fe.frontend, "async_remove_panel"
    ):
        await fe.async_sync_panel(hass, options)
    return [c.kwargs["frontend_url_path"] for c in register.call_args_list]


async def test_no_voice_panel_without_pipecat(hass: HomeAssistant):
    assert VOICE_PANEL_URL_PATH not in await _registered_paths(hass, {})


async def test_voice_panel_with_pipecat(hass: HomeAssistant):
    hass.config.components.add("pipecat_assist")
    assert VOICE_PANEL_URL_PATH in await _registered_paths(hass, {})


async def test_voice_panel_kept_when_rundown_panel_off(hass: HomeAssistant):
    hass.config.components.add("pipecat_assist")
    paths = await _registered_paths(hass, {"register_panel": False})
    assert paths == [VOICE_PANEL_URL_PATH]
