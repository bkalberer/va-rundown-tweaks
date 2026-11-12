"""Pair TV and kiosk browsers with Home Assistant by QR code.

A browser that opens Rundown on its own (a smart TV, a Fire TV stick) has
no signed-in Home Assistant frontend to borrow a session from. It asks for
a pairing code, shows it as a QR code and waits. An admin scans it, checks
the request on the /va-rundown-tweaks-pair page and approves it, and the
display then receives a long-lived access token for a dedicated non-admin
"Rundown Display" user: one token per display, so each can be signed out on
its own, and deleting that user signs out every display at once.

The display waits with a secret that is never part of the QR code, so
someone who photographs the screen can't collect the token.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import timedelta
import hmac
from http import HTTPStatus
import secrets
import time
from typing import Any

from aiohttp import web
import voluptuous as vol

from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.auth.models import TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN, User
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.http import KEY_HASS
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, FRONTEND_VERSION, STATIC_URL
from .http import _is_loaded

DATA_PAIRING = f"{DOMAIN}_pairing"
STORAGE_KEY = f"{DOMAIN}.displays"
STORAGE_VERSION = 1

PAIR_PANEL_PATH = "va-rundown-tweaks-pair"
PAIR_PANEL_COMPONENT = "va-rundown-tweaks-pair"
PAIR_API = f"/api/{DOMAIN}/pair"

DISPLAY_USER_NAME = "Rundown Display"
TOKEN_LIFESPAN = timedelta(days=3650)
PAIR_TTL = 600  # seconds a code stays valid
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I to misread

# The start endpoint needs no login, so it is bounded: a display asks for a
# new code every PAIR_TTL, or when its page is reloaded.
MAX_PENDING = 30
MAX_PENDING_PER_IP = 5
STARTS_PER_IP = 20
STARTS_WINDOW = 600


class PairingError(Exception):
    """A pairing request that can't be carried out."""

    def __init__(self, code: str, message: str) -> None:
        """Keep a websocket error code with the message."""
        super().__init__(message)
        self.code = code


@dataclass
class PendingPairing:
    """A display waiting for approval."""

    code: str
    secret: str
    ip: str
    user_agent: str
    created: float
    status: str = "pending"  # pending | approved | denied
    token: str | None = None
    token_id: str | None = None
    name: str = ""

    @property
    def expires(self) -> float:
        """When the code stops working."""
        return self.created + PAIR_TTL


def _new_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_code(code: Any) -> str:
    """Accept a code typed with or without the dash, in any case."""
    raw = "".join(c for c in str(code).upper() if c.isalnum())
    return f"{raw[:4]}-{raw[4:]}" if len(raw) == 8 else ""


class DisplayPairing:
    """Pending pairings (in memory) and paired displays (stored)."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialise."""
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data: dict[str, Any] = {"user_id": None, "displays": {}}
        self._pending: dict[str, PendingPairing] = {}
        self._starts: dict[str, deque[float]] = {}

    async def async_load(self) -> None:
        """Load the paired-display records."""
        if data := await self._store.async_load():
            self._data = {"user_id": data.get("user_id"), "displays": dict(data.get("displays") or {})}

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(lambda: self._data, 1)

    @callback
    def _purge(self) -> None:
        now = time.time()
        for code, pending in list(self._pending.items()):
            if pending.expires > now:
                continue
            del self._pending[code]
            # Approved but never collected: nobody holds this token, so drop it.
            if pending.token_id:
                self._revoke(pending.token_id)
        for ip, starts in list(self._starts.items()):
            while starts and starts[0] < now - STARTS_WINDOW:
                starts.popleft()
            if not starts:
                del self._starts[ip]

    @callback
    def start(self, ip: str, user_agent: str) -> PendingPairing:
        """Issue a new code for a display."""
        self._purge()
        starts = self._starts.setdefault(ip, deque())
        if (
            len(starts) >= STARTS_PER_IP
            or len(self._pending) >= MAX_PENDING
            or sum(p.ip == ip for p in self._pending.values()) >= MAX_PENDING_PER_IP
        ):
            raise PairingError("rate_limited", "Too many pairing requests; try again in a few minutes")
        now = time.time()
        starts.append(now)
        code = _new_code()
        while code in self._pending:
            code = _new_code()
        pending = PendingPairing(
            code=code,
            secret=secrets.token_urlsafe(32),
            ip=ip,
            user_agent=user_agent[:300],
            created=now,
        )
        self._pending[code] = pending
        return pending

    @callback
    def poll(self, code: Any, secret: Any) -> dict[str, Any]:
        """Tell a waiting display how its request stands.

        A wrong secret looks exactly like an expired code.
        """
        self._purge()
        pending = self._pending.get(normalize_code(code))
        if pending is None or not hmac.compare_digest(pending.secret, str(secret)):
            return {"status": "expired"}
        if pending.status == "approved":
            del self._pending[pending.code]
            return {"status": "approved", "token": pending.token, "name": pending.name}
        if pending.status == "denied":
            del self._pending[pending.code]
            return {"status": "denied"}
        return {"status": "pending", "expires_in": max(0, int(pending.expires - time.time()))}

    @callback
    def get(self, code: Any) -> PendingPairing | None:
        """Return a request that is still waiting for a decision."""
        self._purge()
        pending = self._pending.get(normalize_code(code))
        return pending if pending and pending.status == "pending" else None

    @callback
    def deny(self, code: Any) -> None:
        """Refuse a request."""
        if (pending := self.get(code)) is None:
            raise PairingError("not_found", "This code has expired or was already used")
        pending.status = "denied"

    async def async_approve(self, code: Any, name: str, approver: User) -> str:
        """Issue the display its token; it collects it on its next poll."""
        if (pending := self.get(code)) is None:
            raise PairingError("not_found", "This code has expired or was already used")
        user = await self._async_display_user(create=True)
        assert user is not None
        refresh_token = await self.hass.auth.async_create_refresh_token(
            user,
            client_name=self._unique_client_name(user, name),
            token_type=TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN,
            access_token_expiration=TOKEN_LIFESPAN,
        )
        pending.token = self.hass.auth.async_create_access_token(refresh_token)
        pending.token_id = refresh_token.id
        pending.status = "approved"
        pending.name = name
        self._data["displays"][refresh_token.id] = {
            "name": name,
            "paired_at": dt_util.utcnow().isoformat(),
            "paired_by": approver.name,
            "ip": pending.ip,
        }
        self._save()
        return name

    @staticmethod
    def _unique_client_name(user: User, name: str) -> str:
        # Home Assistant allows one long-lived token per name for a user.
        taken = {t.client_name for t in user.refresh_tokens.values()}
        base = f"Rundown: {name}"
        candidate, n = base, 2
        while candidate in taken:
            candidate, n = f"{base} ({n})", n + 1
        return candidate

    async def _async_display_user(self, *, create: bool = False) -> User | None:
        if (user_id := self._data.get("user_id")) and (user := await self.hass.auth.async_get_user(user_id)):
            if not user.is_active:
                raise PairingError(
                    "user_inactive",
                    f"The {DISPLAY_USER_NAME} user is deactivated; activate it under Settings → People",
                )
            return user
        if not create:
            return None
        # A regular non-admin user with no login: it can only be used through
        # the tokens issued here.
        user = await self.hass.auth.async_create_user(
            DISPLAY_USER_NAME, group_ids=[GROUP_ID_USER], local_only=True
        )
        self._data = {"user_id": user.id, "displays": {}}
        self._save()
        return user

    async def async_list(self) -> list[dict[str, Any]]:
        """Paired displays, oldest first."""
        try:
            user = await self._async_display_user()
        except PairingError:
            user = None
        displays: list[dict[str, Any]] = []
        for token_id, record in list(self._data["displays"].items()):
            token = user.refresh_tokens.get(token_id) if user else None
            if token is None:
                # Signed out elsewhere (e.g. the user was deleted).
                del self._data["displays"][token_id]
                self._save()
                continue
            displays.append(
                {
                    "id": token_id,
                    **record,
                    "last_used_at": token.last_used_at.isoformat() if token.last_used_at else None,
                    "last_used_ip": token.last_used_ip,
                }
            )
        return sorted(displays, key=lambda d: d["paired_at"])

    @callback
    def _revoke(self, token_id: str) -> bool:
        token = self.hass.auth.async_get_refresh_token(token_id)
        found = token is not None and token.user.id == self._data.get("user_id")
        if found:
            self.hass.auth.async_remove_refresh_token(token)
        if self._data["displays"].pop(token_id, None) is not None:
            self._save()
            return True
        return found

    @callback
    def remove(self, token_id: str) -> bool:
        """Sign a display out; its open connection closes straight away."""
        return self._revoke(token_id)

    async def async_remove_all(self) -> None:
        """Delete the display user, signing out every display."""
        try:
            user = await self._async_display_user()
        except PairingError:
            user = await self.hass.auth.async_get_user(self._data.get("user_id") or "")
        if user is not None:
            await self.hass.auth.async_remove_user(user)
        self._pending.clear()
        self._data = {"user_id": None, "displays": {}}
        await self._store.async_remove()


# ── HTTP: what the display itself calls (no login) ─────────────────────────
class PairStartView(HomeAssistantView):
    """Give a display a new pairing code."""

    url = f"{PAIR_API}/start"
    name = f"{DOMAIN}:pair_start"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Start pairing."""
        hass = request.app[KEY_HASS]
        if not _is_loaded(hass):
            return self.json_message("View Assist Rundown Tweaks is not set up", HTTPStatus.NOT_FOUND)
        try:
            pending = hass.data[DATA_PAIRING].start(
                request.remote or "", request.headers.get("User-Agent", "")
            )
        except PairingError as err:
            return self.json_message(str(err), HTTPStatus.TOO_MANY_REQUESTS)
        return self.json(
            {
                "code": pending.code,
                "secret": pending.secret,
                "expires_in": PAIR_TTL,
                "pair_path": f"/{PAIR_PANEL_PATH}?code={pending.code}",
            }
        )


class PairPollView(HomeAssistantView):
    """Let a waiting display collect its token once approved."""

    url = f"{PAIR_API}/poll"
    name = f"{DOMAIN}:pair_poll"
    requires_auth = False

    async def post(self, request: web.Request) -> web.Response:
        """Check a pairing request."""
        hass = request.app[KEY_HASS]
        if not _is_loaded(hass):
            return self.json_message("View Assist Rundown Tweaks is not set up", HTTPStatus.NOT_FOUND)
        try:
            data = await request.json()
        except ValueError:
            return self.json_message("Invalid JSON", HTTPStatus.BAD_REQUEST)
        if not isinstance(data, dict):
            return self.json_message("Invalid request", HTTPStatus.BAD_REQUEST)
        return self.json(hass.data[DATA_PAIRING].poll(data.get("code", ""), data.get("secret", "")))


# ── Websocket: the approval page (admins only) ─────────────────────────────
def _pairing(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> DisplayPairing | None:
    if not _is_loaded(hass):
        connection.send_error(msg["id"], "not_loaded", "View Assist Rundown Tweaks is not set up")
        return None
    return hass.data[DATA_PAIRING]


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/pair/info", vol.Required("code"): str})
@websocket_api.require_admin
@callback
def ws_pair_info(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Describe a waiting display so the admin can check it is theirs."""
    if (pairing := _pairing(hass, connection, msg)) is None:
        return
    if (pending := pairing.get(msg["code"])) is None:
        connection.send_error(msg["id"], "not_found", "This code has expired or was already used")
        return
    now = time.time()
    connection.send_result(
        msg["id"],
        {
            "code": pending.code,
            "ip": pending.ip,
            "user_agent": pending.user_agent,
            "age": int(now - pending.created),
            "expires_in": max(0, int(pending.expires - now)),
            "user_name": DISPLAY_USER_NAME,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/pair/approve",
        vol.Required("code"): str,
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_pair_approve(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Approve a display."""
    if (pairing := _pairing(hass, connection, msg)) is None:
        return
    try:
        name = await pairing.async_approve(msg["code"], msg["name"], connection.user)
    except PairingError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], {"name": name})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/pair/deny", vol.Required("code"): str})
@websocket_api.require_admin
@callback
def ws_pair_deny(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Refuse a display."""
    if (pairing := _pairing(hass, connection, msg)) is None:
        return
    try:
        pairing.deny(msg["code"])
    except PairingError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/displays"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_displays(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """List paired displays."""
    if (pairing := _pairing(hass, connection, msg)) is None:
        return
    connection.send_result(msg["id"], {"displays": await pairing.async_list(), "user_name": DISPLAY_USER_NAME})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/displays/remove", vol.Required("id"): str})
@websocket_api.require_admin
@callback
def ws_displays_remove(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Sign a display out."""
    if (pairing := _pairing(hass, connection, msg)) is None:
        return
    if not pairing.remove(msg["id"]):
        connection.send_error(msg["id"], "not_found", "No such display")
        return
    connection.send_result(msg["id"], {})


async def async_setup_pairing(hass: HomeAssistant) -> None:
    """Register the pairing endpoints (once per run, like the other views)."""
    pairing = DisplayPairing(hass)
    await pairing.async_load()
    hass.data[DATA_PAIRING] = pairing
    hass.http.register_view(PairStartView())
    hass.http.register_view(PairPollView())
    for command in (ws_pair_info, ws_pair_approve, ws_pair_deny, ws_displays, ws_displays_remove):
        websocket_api.async_register_command(hass, command)


async def async_register_pair_panel(hass: HomeAssistant) -> None:
    """The approval page: admins only, and not listed in the sidebar."""
    async_remove_pair_panel(hass)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PAIR_PANEL_PATH,
        webcomponent_name=PAIR_PANEL_COMPONENT,
        module_url=f"{STATIC_URL}/{PAIR_PANEL_COMPONENT}.js?v={FRONTEND_VERSION}",
        require_admin=True,
        config={},
    )


@callback
def async_remove_pair_panel(hass: HomeAssistant) -> None:
    """Remove the approval page."""
    frontend.async_remove_panel(hass, PAIR_PANEL_PATH, warn_if_unknown=False)
