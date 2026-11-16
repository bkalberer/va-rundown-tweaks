"""Background photos from an Immich album, through HA's Immich media source."""

from unittest.mock import patch

from homeassistant.components.media_source import BrowseMediaSource, PlayMedia
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.va_rundown_tweaks import immich
from custom_components.va_rundown_tweaks.const import DOMAIN

SERVER = "media-source://immich/abc"
ALBUM = f"{SERVER}|albums|a1"


def _node(content_id, title, mclass="directory", ctype="", children=None):
    return BrowseMediaSource(
        domain="immich", identifier=content_id.removeprefix("media-source://immich/") or None,
        media_class=mclass, media_content_type=ctype, title=title,
        can_play=False, can_expand=children is not None, children=children,
    )


TREE = {
    immich.ROOT: _node(immich.ROOT, "Immich", children=[_node(SERVER, "Photos")]),
    SERVER: _node(SERVER, "Photos", children=[
        _node(f"{SERVER}|albums", "Albums"), _node(f"{SERVER}|people", "People"),
    ]),
    f"{SERVER}|albums": _node(f"{SERVER}|albums", "Albums", children=[
        _node(ALBUM, "Family"), _node(f"{SERVER}|albums|a2", "Beach"),
    ]),
    ALBUM: _node(ALBUM, "Family", children=[
        _node(f"{ALBUM}|p1|one.jpg|image/jpeg", "one.jpg", "image", "image/jpeg"),
        _node(f"{ALBUM}|v1|clip.mp4|video/mp4", "clip.mp4", "video", "video/mp4"),
        _node(f"{ALBUM}|p2|two.heic|image/heic", "two.heic", "image", "image/heic"),
    ]),
}


async def _browse(hass, content_id, **_):
    return TREE[content_id]


async def _resolve(hass, content_id, target):
    asset = content_id.split("|")[3]
    return PlayMedia(f"/immich/abc/{asset}/fullsize/image/jpeg", "image/jpeg")


async def test_lists_albums_by_name(hass: HomeAssistant):
    with patch.object(immich.media_source, "async_browse_media", _browse):
        assert await immich.list_albums(hass) == [(f"{SERVER}|albums|a2", "Beach"), (ALBUM, "Family")]


async def test_no_immich_means_no_albums(hass: HomeAssistant):
    async def missing(hass, content_id, **_):
        raise HomeAssistantError("no immich")

    with patch.object(immich.media_source, "async_browse_media", missing):
        assert await immich.list_albums(hass) == []


async def test_album_photos_skip_videos_and_keep_last_good_list(hass: HomeAssistant):
    with (
        patch.object(immich.media_source, "async_browse_media", _browse),
        patch.object(immich.media_source, "async_resolve_media", _resolve),
    ):
        urls = await immich.album_photo_urls(hass, ALBUM)
    assert urls == ["/immich/abc/p1/fullsize/image/jpeg", "/immich/abc/p2/fullsize/image/jpeg"]

    async def down(hass, content_id, **_):
        raise HomeAssistantError("immich is down")

    hass.data[immich._CACHE_KEY][ALBUM] = (0.0, urls)  # expired
    with patch.object(immich.media_source, "async_browse_media", down):
        assert await immich.album_photo_urls(hass, ALBUM) == urls


async def test_background_step_saves_album(hass: HomeAssistant):
    hass.config.components.update({"frontend", "http", "lovelace", "panel_custom", "websocket_api"})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"use_24h": False})
    entry.add_to_hass(hass)
    with patch.object(immich.media_source, "async_browse_media", _browse):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        flow_id = result["flow_id"]
        result = await hass.config_entries.options.async_configure(flow_id, {"next_step_id": "background"})
        assert result["step_id"] == "background"
        base = {"bg_shuffle": False, "bg_interval": 22}
        result = await hass.config_entries.options.async_configure(flow_id, {**base, "bg_source": "immich"})
        assert result["errors"] == {"bg_immich_album": "immich_album_required"}
        result = await hass.config_entries.options.async_configure(
            flow_id, {**base, "bg_source": "immich", "bg_immich_album": ALBUM}
        )
    assert result["type"] is FlowResultType.MENU
    assert entry.options["bg_source"] == "immich"
    assert entry.options["bg_immich_album"] == ALBUM


async def test_unreachable_server_does_not_break_the_dialog(hass: HomeAssistant):
    async def offline(hass, content_id, **_):
        if content_id == immich.ROOT:
            return TREE[content_id]
        raise OSError("Cannot connect to host photos.example:443")

    with patch.object(immich.media_source, "async_browse_media", offline):
        assert await immich.list_albums(hass) == []
        assert await immich.album_photo_urls(hass, f"{SERVER}|albums|zz") == []
