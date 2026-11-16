"""Background photos from an Immich album, through Home Assistant's Immich integration.

The Immich integration publishes albums as a media source
(media-source://immich/<server>|albums|<album>). Going through it keeps the
Immich API key on the server: each photo resolves to an authenticated
/immich/... path on Home Assistant, which the page signs like folder photos.
"""

from __future__ import annotations

import asyncio
import logging
import time

from homeassistant.components import media_source
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

ROOT = "media-source://immich"
# A new photo in the album shows up within this long.
CACHE_SECONDS = 15 * 60
# Browsing goes to the Immich server; don't let a dead server hang the
# options dialog or the page config.
TIMEOUT_SECONDS = 10
# The Immich integration lets network errors (aiohttp.ClientError,
# timeouts) out of media source browsing, not only HomeAssistantError, so
# any failure there is treated as "Immich is unavailable right now".
_CACHE_KEY = f"{DOMAIN}_immich_cache"


async def list_albums(hass: HomeAssistant) -> list[tuple[str, str]]:
    """Return (media id, label) for every album on every Immich server."""
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            root = await media_source.async_browse_media(hass, ROOT)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Immich media source not available: %s", err)
        return []
    servers = root.children or []
    albums: list[tuple[str, str]] = []
    for server in servers:
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS):
                collections = await media_source.async_browse_media(hass, server.media_content_id)
                folder = next(
                    (c for c in collections.children or [] if c.media_content_id.endswith("|albums")), None
                )
                if folder is None:
                    continue
                listing = await media_source.async_browse_media(hass, folder.media_content_id)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Could not list Immich albums on %s: %s", server.title, err)
            continue
        for album in listing.children or []:
            label = f"{server.title}: {album.title}" if len(servers) > 1 else album.title
            albums.append((album.media_content_id, label))
    return sorted(albums, key=lambda a: a[1].lower())


async def album_photo_urls(hass: HomeAssistant, album_id: str) -> list[str]:
    """Return the Home Assistant paths of the album's photos (videos are skipped).

    Cached for CACHE_SECONDS. If Immich can't be reached, the last good list
    is kept so the slideshow carries on.
    """
    cache: dict[str, tuple[float, list[str]]] = hass.data.setdefault(_CACHE_KEY, {})
    hit = cache.get(album_id)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            album = await media_source.async_browse_media(hass, album_id)
        urls = []
        for item in album.children or []:
            if item.media_class != "image" and not (item.media_content_type or "").startswith("image/"):
                continue
            play = await media_source.async_resolve_media(hass, item.media_content_id, None)
            urls.append(play.url)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Could not load the Immich album for the background: %s", err)
        return hit[1] if hit else []
    cache[album_id] = (time.monotonic(), urls)
    return urls
