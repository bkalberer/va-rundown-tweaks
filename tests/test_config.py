"""Page config and option clean-up (K2, K3, B4)."""

import re

from custom_components.va_rundown_tweaks.const import FRONTEND_VERSION, INTEGRATION_VERSION
from custom_components.va_rundown_tweaks.http import DISABLED_PAGE
from custom_components.va_rundown_tweaks.rundown_config import (
    build_page_config,
    clean_options,
    config_hash,
)

SECRETS = {
    "weather_key": "WX-SECRET",
    "wmata_key": "WMATA-SECRET",
    "esv_key": "ESV-SECRET",
    "lastfm_key": "LFM-SECRET",
    "lastfm_user": "ben",
    "ms_client_secret": "MS-SECRET",
    "ms_refresh_token": "MS-REFRESH",
    "graph_token": "GRAPH-SECRET",
    "ics_url": "https://outlook.example/private.ics",
}


def _page(options):
    return build_page_config(options, photos=[], is_admin=False, default_lat=1.0, default_lon=2.0)


def test_page_config_leaves_out_keys_for_sources_that_are_off():
    page = _page({**SECRETS, "weather_source": "entity", "todo_source": "home_assistant"})
    text = repr(page)
    for secret in ("WX-SECRET", "WMATA-SECRET", "ESV-SECRET", "LFM-SECRET", "MS-SECRET", "MS-REFRESH", "GRAPH-SECRET", "private.ics"):
        assert secret not in text, secret
    assert page["wmataConfigured"] and page["esvConfigured"] and page["lfmConfigured"]


def test_page_config_sends_keys_that_are_still_used_in_the_browser():
    page = _page({**SECRETS, "weather_source": "pirateweather", "todo_source": "microsoft", "graph_url": "https://graph"})
    assert page["weatherKey"] == "WX-SECRET"
    assert page["todoRefreshToken"] == "MS-REFRESH"
    assert page["outlookToken"] == "GRAPH-SECRET"


def test_rotated_microsoft_token_does_not_change_the_hash():
    a = _page({"todo_source": "microsoft", "ms_refresh_token": "one"})
    b = _page({"todo_source": "microsoft", "ms_refresh_token": "two"})
    assert config_hash(a) == config_hash(b)


def test_clean_options_drops_obsolete_keys_and_unused_credentials():
    cleaned = clean_options(
        {"broadcast_entity": "input_text.x", "todo_source": "home_assistant", "ms_refresh_token": "t",
         "ms_client_secret": "s", "ms_client_id": "keep", "latitude": 38.9, "future_option": 1}
    )
    assert "broadcast_entity" not in cleaned
    assert cleaned["ms_refresh_token"] == "" and cleaned["ms_client_secret"] == ""
    assert cleaned["ms_client_id"] == "keep" and cleaned["latitude"] == 38.9 and cleaned["future_option"] == 1
    # Microsoft still selected: nothing is touched.
    keep = {"todo_source": "microsoft", "ms_refresh_token": "t"}
    assert clean_options(keep) == keep


def test_frontend_version_follows_www():
    assert re.fullmatch(rf"{re.escape(INTEGRATION_VERSION)}-[0-9a-f]{{8}}", FRONTEND_VERSION)


def test_disabled_page_checks_back():
    assert "http-equiv='refresh'" in DISABLED_PAGE


def test_retired_almanac_slide_is_dropped():
    # The Almanac showed invented record highs/lows; saved options may still name it.
    cfg = _page({"wx_slides_enabled": ["h1", "almanac"], "wx_slide_order": ["almanac", "h1"]})
    ids = [s["id"] for s in cfg["wxSlides"]]
    assert "almanac" not in ids
    assert ids[0] == "h1"
