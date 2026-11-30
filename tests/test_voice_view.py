"""The Voice view: built from its template, and installed only with Pipecat Assist."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.util.yaml import load_yaml_dict

from custom_components.va_rundown_tweaks import view_assist as va
from custom_components.va_rundown_tweaks.const import FRONTEND_VERSION, LOVELACE_MODULES, VA_VOICE_VIEW

TEMPLATE = load_yaml_dict(Path(va.TEMPLATE_DIR) / f"{VA_VOICE_VIEW}.yaml")


def test_voice_view_draws_the_button_bar_when_it_is_on():
    view = va.build_voice_view(TEMPLATE, {"sidebar_mode": "all_views", "sidebar_position": "left"}, sidebar_elsewhere=False)
    assert view["type"] == "custom:va-rundown-voice-card"
    assert view["variables"][f"{VA_VOICE_VIEW}version"] == FRONTEND_VERSION
    assert view["sidebar_position"] == "left"
    assert view["sidebar_pad"] == va.SIDEBAR_PAD


def test_voice_view_has_no_bar_when_off_or_drawn_elsewhere():
    off = va.build_voice_view(TEMPLATE, {"sidebar_mode": "off"}, sidebar_elsewhere=False)
    other = va.build_voice_view(TEMPLATE, {"sidebar_mode": "all_views"}, sidebar_elsewhere=True)
    assert "sidebar_position" not in off and "sidebar_position" not in other


def test_voice_card_is_a_managed_resource():
    assert "va-rundown-voice-card.js" in LOVELACE_MODULES


async def _synced_views(hass: HomeAssistant, options):
    installed, removed = [], []

    async def _install(_hass, name, _view, _force):
        installed.append(name)

    async def _remove(_hass, name):
        removed.append(name)

    store = AsyncMock()
    store.async_load.return_value = {}
    with (
        patch.object(va, "_dashboard_store", return_value=store),
        patch.object(va, "_async_sync_sidebar", AsyncMock()),
        patch.object(va, "_async_install_view", _install),
        patch.object(va, "_async_remove_view", _remove),
    ):
        await va.async_sync_view_assist(hass, options)
    return installed, removed


async def test_voice_view_installed_with_pipecat(hass: HomeAssistant):
    hass.config.components.add("pipecat_assist")
    installed, _ = await _synced_views(hass, {"install_clock_view": True})
    assert VA_VOICE_VIEW in installed


async def test_voice_view_removed_without_pipecat(hass: HomeAssistant):
    installed, removed = await _synced_views(hass, {"install_clock_view": True})
    assert VA_VOICE_VIEW not in installed and VA_VOICE_VIEW in removed
