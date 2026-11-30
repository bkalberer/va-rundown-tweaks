"""Constants for View Assist Rundown Tweaks."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Final

DOMAIN: Final = "va_rundown_tweaks"
TITLE: Final = "View Assist Rundown Tweaks"
VA_DOMAIN: Final = "view_assist"

INTEGRATION_VERSION: Final = "0.4.0"


def _www_version() -> str:
    """The release plus a hash of www/, so every frontend change busts caches.

    Computed once at import (Home Assistant imports integrations in an
    executor, so the file reads don't block the event loop). Lovelace
    resources, the panel iframe URL and the View Assist view stamps all use
    it, so nobody has to remember to bump a version by hand.
    """
    digest = hashlib.sha1()
    www = Path(__file__).parent / "www"
    for path in sorted(www.iterdir()) if www.is_dir() else []:
        if path.is_file():
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return f"{INTEGRATION_VERSION}-{digest.hexdigest()[:8]}"


FRONTEND_VERSION: Final = _www_version()

STATIC_URL: Final = f"/{DOMAIN}/static"
PHOTO_URL: Final = f"/api/{DOMAIN}/photo"
PANEL_URL_PATH: Final = "va-rundown-tweaks"
PANEL_COMPONENT: Final = "va-rundown-tweaks-panel"
# Realtime voice page around the Pipecat Assist card; only offered when
# that integration is loaded.
VOICE_PANEL_URL_PATH: Final = "rundown-voice"
VOICE_PANEL_COMPONENT: Final = "va-rundown-voice-panel"
PIPECAT_DOMAIN: Final = "pipecat_assist"

# Lovelace resources this integration manages (served from www/).
LOVELACE_MODULES: Final = (
    "rundown-wx-icon.js",
    "rundown-alerts-toast.js",
    "view-assist-menu-card.js",
    "va-rundown-tweaks-card.js",
)

# View Assist view names installed by this integration. View Assist reads a
# view's version from variables.<name>version, so names stay alphanumeric.
VA_CLOCK_VIEW: Final = "rundowntweaksclock"
VA_APP_VIEW: Final = "rundowntweaks"
VA_DASHBOARD_KEY: Final = "view-assist"
VA_NAVBAR_TEMPLATE: Final = "rundown_tweaks_navbar_overlay"

IMAGE_EXTENSIONS: Final = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")

# ── Option keys ───────────────────────────────────────────────────────────
# Display
CONF_TEXT_SCALE = "text_scale"
CONF_TEXT_SHADOW = "text_shadow"
# How solid the frosted-glass panels are, 0-100 (30 is the original look).
CONF_GLASS_OPACITY = "glass_opacity"
CONF_MOBILE_GLASS_OPACITY = "mobile_glass_opacity"
CONF_USE_24H = "use_24h"
CONF_UNITS = "units"
CONF_THEME = "theme"
CONF_MOBILE_BREAKPOINT = "mobile_breakpoint"
CONF_LOAD_FONTS = "load_fonts"

# Background
CONF_BG_FOLDER = "bg_folder"
CONF_BG_IMAGES = "bg_images"
CONF_BG_SOURCE = "bg_source"
CONF_BG_IMMICH_ALBUM = "bg_immich_album"
CONF_BG_SHUFFLE = "bg_shuffle"
CONF_BG_INTERVAL = "bg_interval"

# Weather
CONF_WEATHER_SOURCE = "weather_source"
CONF_WEATHER_KEY = "weather_key"
CONF_WEATHER_ENTITY = "weather_entity"
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_WX_ROTATION = "wx_rotation_enabled"
CONF_WX_SLIDES_ENABLED = "wx_slides_enabled"
CONF_WX_SLIDE_ORDER = "wx_slide_order"
CONF_WX_SLIDE_TIMES = "wx_slide_times"
CONF_WX_CITY_NAME = "wx_city_name"

# News ticker
CONF_TICKER_SOURCE = "ticker_source"
CONF_TICKER_CUSTOM_URL = "ticker_custom_url"
CONF_TICKER_CUSTOM_LABEL = "ticker_custom_label"
CONF_TICKER_SPEED = "ticker_speed"
CONF_TICKER_HEIGHT = "ticker_height"
CONF_CORS_PROXY_FALLBACK = "cors_proxy_fallback"

# Transit (WMATA)
CONF_WMATA_KEY = "wmata_key"
CONF_WMATA_STATIONS = "wmata_stations"

# Calendar
CONF_ICS_URL = "ics_url"
CONF_GRAPH_URL = "graph_url"
CONF_GRAPH_TOKEN = "graph_token"

# Scripture
CONF_ESV_KEY = "esv_key"

# Now playing
CONF_LASTFM_KEY = "lastfm_key"
CONF_LASTFM_USER = "lastfm_user"
CONF_NOWPLAYING_SOURCE = "nowplaying_source"
CONF_NOWPLAYING_ENTITIES = "nowplaying_entities"

# Tasks
CONF_TODO_SOURCE = "todo_source"
CONF_TODO_ENTITIES = "todo_entities"
CONF_TODO_FILTER = "todo_filter"
CONF_TODO_OVERDUE_DAYS = "todo_overdue_days"
CONF_TODO_FUTURE_DAYS = "todo_future_days"
CONF_TODO_SHOW_UNDATED = "todo_show_undated"
CONF_MS_CLIENT_ID = "ms_client_id"
CONF_MS_CLIENT_SECRET = "ms_client_secret"
CONF_MS_REFRESH_TOKEN = "ms_refresh_token"
CONF_MS_LIST_NAME = "ms_list_name"

# Home Assistant alerts / readouts
CONF_DOOR_ENTITY = "door_entity"
CONF_DOOR_OPERATOR_ENTITY = "door_operator_entity"
CONF_BACK_DOOR_ENTITY = "back_door_entity"
CONF_BACK_DOOR_OPERATOR_ENTITY = "back_door_operator_entity"
CONF_DOOR_CAMERA_ENTITY = "door_camera_entity"
CONF_BACK_DOOR_CAMERA_ENTITY = "back_door_camera_entity"
CONF_DOORBELL_ENTITY = "doorbell_entity"
CONF_BROADCAST_SECONDS = "broadcast_seconds"
CONF_THERMOSTAT_ENTITY = "thermostat_entity"

# Layout
CONF_GRID_COLS = "grid_cols"
CONF_GRID_ROWS = "grid_rows"
CONF_GRID_GAP = "grid_gap"
CONF_GRID_PAD = "grid_pad"
CONF_LAYOUT = "layout"
CONF_HIDDEN_WIDGETS = "hidden_widgets"
CONF_MOBILE_MODULES = "mobile_modules"
CONF_MOBILE_DURATIONS = "mobile_durations"
CONF_MOBILE_ORDER = "mobile_order"
CONF_MOBILE_HIDE_ERRORS = "mobile_hide_errors"
CONF_BAR_THERMOSTAT = "bar_thermostat"
CONF_LOW_POWER_WX_ANIM = "low_power_wx_anim"

# View Assist / frontend integration
CONF_REGISTER_PANEL = "register_panel"
CONF_PANEL_TITLE = "panel_title"
CONF_PANEL_ICON = "panel_icon"
CONF_INSTALL_CLOCK_VIEW = "install_clock_view"
CONF_INSTALL_APP_VIEW = "install_app_view"
CONF_SIDEBAR_MODE = "sidebar_mode"
CONF_SIDEBAR_POSITION = "sidebar_position"
CONF_CLOCK_BACKGROUND = "clock_background"
CONF_CLOCK_THERMOSTAT = "clock_thermostat"

# ── Choice values ─────────────────────────────────────────────────────────
WEATHER_SOURCES = ["entity", "pirateweather"]
UNITS = ["us", "si"]
THEMES = ["rundown", "royal_caribbean", "intellistar", "m3_luxe"]
TEXT_SCALES = ["1", "1.15", "1.3"]
TICKER_SOURCES = ["wtop", "san", "custom"]
TODO_SOURCES = ["none", "home_assistant", "microsoft"]
SIDEBAR_MODES = ["off", "clock_view", "all_views"]
SIDEBAR_POSITIONS = ["right", "left"]
CLOCK_BACKGROUNDS = ["view_assist", "sky"]
NOWPLAYING_SOURCES = ["lastfm", "music_assistant"]
# Where background photos come from: a folder in the config directory, or an
# album through Home Assistant's Immich integration.
BG_SOURCES = ["folder", "immich"]
# Thermostat in the small-screen bottom bar: next to the outdoor temperature,
# taking turns with it, or not shown.
BAR_THERMOSTAT_MODES = ["beside", "alternate", "off"]

WIDGETS = [
    "logo",
    "clock",
    "agenda",
    "metro",
    "weather",
    "scripture",
    "todo",
    "nowplaying",
    "haalerts",
]
MOBILE_MODULES = [
    "clock",
    "weather",
    "agenda",
    "metro",
    "todo",
    "scripture",
    "nowplaying",
    "haalerts",
]
WX_SLIDES: dict[str, str] = {
    "h1": "Next 12 Hours",
    "h2": "Tomorrow Morning",
    "h3": "Tomorrow Night",
    "daily": "5-Day Forecast",
    "almanac": "Almanac",
    "moon": "Moon Phase",
    "sun": "Sunrise/Sunset",
}

DEFAULT_LAYOUT: dict[str, dict[str, int]] = {
    "logo": {"cs": 1, "ce": 3, "rs": 1, "re": 2},
    "clock": {"cs": 3, "ce": 9, "rs": 1, "re": 2},
    "agenda": {"cs": 1, "ce": 4, "rs": 2, "re": 9},
    "metro": {"cs": 4, "ce": 9, "rs": 2, "re": 9},
    "weather": {"cs": 9, "ce": 13, "rs": 1, "re": 9},
    "scripture": {"cs": 1, "ce": 5, "rs": 3, "re": 6},
    "todo": {"cs": 5, "ce": 9, "rs": 3, "re": 7},
    "nowplaying": {"cs": 13, "ce": 17, "rs": 1, "re": 3},
    "haalerts": {"cs": 13, "ce": 17, "rs": 1, "re": 3},
}

DEFAULT_MOBILE_DURATIONS: dict[str, int] = {
    "clock": 8,
    "weather": 0,  # 0 = automatic: the sum of its forecast products
    "haalerts": 0,  # 0 = stay until the alert clears
    "agenda": 12,
    "metro": 10,
    "todo": 10,
    "scripture": 11,
    "nowplaying": 10,
}

# Small-screen sections whose duration accepts 0 ("automatic").
AUTO_DURATION_MODULES: Final = ("weather", "haalerts")

DEFAULT_WX_SLIDE_TIMES: dict[str, int] = {
    "h1": 10,
    "h2": 10,
    "h3": 10,
    "daily": 15,
    "almanac": 10,
    "moon": 10,
    "sun": 10,
}

DEFAULTS: dict[str, Any] = {
    CONF_TEXT_SCALE: "1",
    CONF_TEXT_SHADOW: True,
    CONF_GLASS_OPACITY: 30,
    CONF_MOBILE_GLASS_OPACITY: 30,
    CONF_USE_24H: False,
    CONF_UNITS: "us",
    CONF_THEME: "rundown",
    CONF_MOBILE_BREAKPOINT: 600,
    CONF_LOAD_FONTS: True,
    CONF_BG_FOLDER: "",
    CONF_BG_SOURCE: "folder",
    CONF_BG_IMMICH_ALBUM: "",
    CONF_BG_IMAGES: "",
    CONF_BG_SHUFFLE: False,
    CONF_BG_INTERVAL: 22,
    CONF_WEATHER_SOURCE: "entity",
    CONF_WEATHER_KEY: "",
    CONF_WEATHER_ENTITY: "",
    CONF_WX_ROTATION: True,
    CONF_WX_SLIDES_ENABLED: list(WX_SLIDES),
    CONF_WX_SLIDE_ORDER: list(WX_SLIDES),
    CONF_WX_SLIDE_TIMES: DEFAULT_WX_SLIDE_TIMES,
    CONF_WX_CITY_NAME: "",
    CONF_TICKER_SOURCE: "wtop",
    CONF_TICKER_CUSTOM_URL: "",
    CONF_TICKER_CUSTOM_LABEL: "News",
    CONF_TICKER_SPEED: 0.55,
    CONF_TICKER_HEIGHT: 34,
    CONF_CORS_PROXY_FALLBACK: False,
    CONF_WMATA_KEY: "",
    CONF_WMATA_STATIONS: "",
    CONF_ICS_URL: "",
    CONF_GRAPH_URL: "",
    CONF_GRAPH_TOKEN: "",
    CONF_ESV_KEY: "",
    CONF_LASTFM_KEY: "",
    CONF_LASTFM_USER: "",
    CONF_NOWPLAYING_SOURCE: "lastfm",
    CONF_NOWPLAYING_ENTITIES: [],
    CONF_TODO_SOURCE: "none",
    CONF_TODO_ENTITIES: [],
    CONF_TODO_FILTER: "",
    CONF_TODO_OVERDUE_DAYS: 90,
    CONF_TODO_FUTURE_DAYS: 180,
    CONF_TODO_SHOW_UNDATED: True,
    CONF_MS_CLIENT_ID: "",
    CONF_MS_CLIENT_SECRET: "",
    CONF_MS_REFRESH_TOKEN: "",
    CONF_MS_LIST_NAME: "",
    CONF_DOOR_ENTITY: "",
    CONF_DOOR_OPERATOR_ENTITY: "",
    CONF_BACK_DOOR_ENTITY: "",
    CONF_BACK_DOOR_OPERATOR_ENTITY: "",
    CONF_DOOR_CAMERA_ENTITY: "",
    CONF_BACK_DOOR_CAMERA_ENTITY: "",
    CONF_DOORBELL_ENTITY: "",
    CONF_BROADCAST_SECONDS: 15,
    CONF_THERMOSTAT_ENTITY: "",
    CONF_GRID_COLS: 16,
    CONF_GRID_ROWS: 10,
    CONF_GRID_GAP: "clamp(6px, 0.6vw, 12px)",
    CONF_GRID_PAD: "clamp(8px, 0.8vw, 14px)",
    CONF_LAYOUT: DEFAULT_LAYOUT,
    CONF_HIDDEN_WIDGETS: ["metro", "scripture", "todo", "nowplaying", "haalerts"],
    # Enabled small-screen sections; Scripture is off by default.
    CONF_MOBILE_MODULES: [m for m in MOBILE_MODULES if m != "scripture"],
    # Order of every section (enabled or not), so turning one off and on
    # again keeps its place.
    CONF_MOBILE_ORDER: list(MOBILE_MODULES),
    CONF_MOBILE_DURATIONS: DEFAULT_MOBILE_DURATIONS,
    CONF_MOBILE_HIDE_ERRORS: True,
    CONF_BAR_THERMOSTAT: "beside",
    CONF_LOW_POWER_WX_ANIM: False,
    CONF_REGISTER_PANEL: True,
    CONF_PANEL_TITLE: "Rundown Tweaks",
    CONF_PANEL_ICON: "mdi:view-dashboard-variant",
    CONF_INSTALL_CLOCK_VIEW: False,
    CONF_INSTALL_APP_VIEW: False,
    CONF_SIDEBAR_MODE: "off",
    CONF_SIDEBAR_POSITION: "right",
    CONF_CLOCK_BACKGROUND: "view_assist",
    CONF_CLOCK_THERMOSTAT: True,
}

# Options that are secrets: redacted from diagnostics.
SECRET_KEYS: Final = frozenset(
    {
        CONF_WEATHER_KEY,
        CONF_WMATA_KEY,
        CONF_ICS_URL,
        CONF_GRAPH_TOKEN,
        CONF_ESV_KEY,
        CONF_LASTFM_KEY,
        CONF_MS_CLIENT_SECRET,
        CONF_MS_REFRESH_TOKEN,
    }
)

# RSS feeds the server-side fetch proxy may retrieve, in addition to the
# configured ICS URL and custom ticker feed. Nothing else is fetchable.
BUILTIN_FEEDS: Final[dict[str, tuple[str, str]]] = {
    "wtop": ("WTOP", "https://wtop.com/local/feed/"),
    "san": ("Straight Arrow News", "https://san.com/sa_editorial_type/top-stories/feed/"),
}
FETCH_MAX_BYTES: Final = 2 * 1024 * 1024
FETCH_TIMEOUT: Final = 15

WS_STATUS: Final = f"{DOMAIN}/status"
WS_CONFIG: Final = f"{DOMAIN}/config"
WS_SAVE_LAYOUT: Final = f"{DOMAIN}/save_layout"
WS_SAVE_TODO_TOKEN: Final = f"{DOMAIN}/save_todo_token"
WS_FETCH: Final = f"{DOMAIN}/fetch"
WS_WMATA: Final = f"{DOMAIN}/wmata"
WS_ESV: Final = f"{DOMAIN}/esv"
WS_LASTFM: Final = f"{DOMAIN}/lastfm"
WS_ALMANAC: Final = f"{DOMAIN}/almanac"
WS_SUBSCRIBE_CONFIG: Final = f"{DOMAIN}/subscribe_config"

# Sent to open pages when the options change (see __init__.py).
SIGNAL_OPTIONS_UPDATED: Final = f"{DOMAIN}_options_updated"

SERVICE_INSTALL_VA_ASSETS: Final = "install_view_assist_assets"
SERVICE_REMOVE_VA_ASSETS: Final = "remove_view_assist_assets"
