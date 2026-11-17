// <rundown-tweaks-alerts night="false">
//
// Home Assistant alerts as toasts for the View Assist Rundown Tweaks clock
// view: the same door-open warning, broadcast and doorbell alerts the
// Rundown page shows in its HA Alerts panel, styled like Rundown's alert
// cards. Entities come from the integration options (the
// va_rundown_tweaks/config websocket command), so nothing is configured on
// the element itself. `night="true"` switches to the clock's red night palette.
//
//   door      — persistent while the front door sensor is on/open
//   backdoor  — the same for the back door sensor
//               (either shows its door's camera live, if one is set; tap it
//               for the camera's more-info dialog)
//   broadcast — each spoken announcement on this screen's speakers (or any,
//               naming the rooms, if it has none), for broadcastSeconds
//   doorbell  — each off -> on change of the doorbell sensor, for 15s
//
// While this device's own speaker is playing, a now-playing card also covers
// the date; tapping it opens the View Assist music view. Alerts stack on top.
import "./rundown-alert-icons.js";

const DOORBELL_SECONDS = 15;
const CONFIG_REFRESH_MS = 60_000;
const HASS_RETRY_MS = 2_000;
const PLAYING_POLL_MS = 2_000;
const PLAYING_GRACE_MS = 5_000; // rides out the gap between tracks
const CAM_SNAPSHOT_MS = 1_500; // snapshot refresh when the live stream fails
const PRIORITY = ["doorbell", "broadcast", "door", "backdoor"];
const DOORS = [
  { type: "door", label: "Front", entity: "door", operator: "operator", camera: "doorCamera" },
  { type: "backdoor", label: "Back", entity: "backDoor", operator: "backOperator", camera: "backDoorCamera" },
];

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const isReal = (s) => s != null && s !== "" && s !== "unknown" && s !== "unavailable";

// One watcher per page, shared by every element: button-card re-creates its
// custom-field HTML when it re-renders (e.g. day -> night), and an alert
// that is on screen must survive that.
class AlertWatcher {
  constructor() {
    this.views = new Set();
    this.alerts = new Map(); // type -> { type, kind, title, sub, msg, endsAt, total }
    this.timers = new Map();
    this.states = {};
    this.ent = {};
    this.cams = {};
    this.cfgKey = null;
    this.unsub = null;
    this.annUnsub = null;
    this.syncing = false;
    this.started = false;
    this.disabled = false;
    this.playing = null; // { title, artist, art }
    this.playingKey = "";
    this.progress = null; // 0..1, or null when the player reports no duration
    this.lastPlayed = 0;
  }

  attach(view) {
    this.views.add(view);
    view.update(this.list());
    view.setPlaying(this.playing);
    view.setProgress(this.progress);
    if (!this.started) {
      this.started = true;
      this._sync();
      setInterval(() => this._sync(), CONFIG_REFRESH_MS);
      setInterval(() => this._pollPlaying(), PLAYING_POLL_MS);
    }
  }

  detach(view) {
    this.views.delete(view);
  }

  list() {
    return PRIORITY.filter((t) => this.alerts.has(t)).map((t) => this.alerts.get(t));
  }

  _notify() {
    const list = this.list();
    this.views.forEach((v) => v.update(list));
  }

  _hass() {
    return document.querySelector("home-assistant")?.hass;
  }

  // This device's speakers, in the order the View Assist device lists them.
  _ownPlayers(hass) {
    try {
      const attrs = hass?.states[localStorage.getItem("view_assist_sensor")]?.attributes;
      return attrs ? [attrs.musicplayer_device, attrs.mediaplayer_device].filter(Boolean) : [];
    } catch {
      return []; // storage blocked
    }
  }

  // The music view on the dashboard this clock is on, on this device.
  openPlaybackControls() {
    const hass = this._hass();
    let device;
    try {
      device = localStorage.getItem("view_assist_sensor");
    } catch {
      return;
    }
    if (!hass || !device) return;
    const dashboard = location.pathname.split("/")[1] || "view-assist";
    Promise.resolve(hass.callService("view_assist", "navigate", { device, path: `/${dashboard}/music` })).catch((err) =>
      console.warn("Rundown playback controls:", err?.message || err)
    );
  }

  // Reads the frontend's live states, so this costs no requests. A title is
  // required: spoken announcements play on the same speakers without one.
  _pollPlaying() {
    const hass = this._hass();
    const states = this._ownPlayers(hass).map((id) => hass.states[id]).filter(Boolean);
    const active = this.disabled
      ? []
      : states.filter((s) => s.state === "playing" && s.attributes.media_title);
    let next = null;
    if (active.length) {
      const a = active[0].attributes;
      // Prefer art served through Home Assistant: another player's direct
      // http:// link would be blocked on an https page.
      const pics = active.map((s) => s.attributes.entity_picture).filter(Boolean);
      next = {
        title: a.media_title,
        artist: a.media_artist || a.media_album_name || "",
        art: pics.find((u) => u.startsWith("/")) || pics[0] || "",
      };
      this.progress = this._progressOf(active);
      this.lastPlayed = Date.now();
    } else if (this.playing && Date.now() - this.lastPlayed < PLAYING_GRACE_MS) {
      return;
    }
    const key = JSON.stringify(next);
    if (key !== this.playingKey) {
      this.playingKey = key;
      this.playing = next;
      this.views.forEach((v) => v.setPlaying(next));
    }
    this.views.forEach((v) => v.setProgress(next ? this.progress : null));
  }

  // The position is only reported now and then, so add the time since.
  _progressOf(players) {
    const a = players.find((s) => s.attributes.media_duration > 0)?.attributes;
    if (!a || a.media_position == null) return null;
    const since = a.media_position_updated_at ? (Date.now() - new Date(a.media_position_updated_at)) / 1000 : 0;
    return Math.min(1, Math.max(0, (a.media_position + Math.max(0, since)) / a.media_duration));
  }

  async _sync() {
    if (this.syncing) return;
    const hass = this._hass();
    if (!hass?.connection) {
      setTimeout(() => this._sync(), HASS_RETRY_MS);
      return;
    }
    this.syncing = true;
    try {
      let cfg;
      try {
        cfg = await hass.callWS({ type: "va_rundown_tweaks/config" });
      } catch (err) {
        // Integration disabled or removed: stop showing anything.
        if (err && (err.code === "not_loaded" || err.code === "unknown_command")) {
          this.disabled = true;
          this._reset({});
          if (this.annUnsub) {
            Promise.resolve(this.annUnsub()).catch(() => {});
            this.annUnsub = null;
          }
        }
        return;
      }
      this.disabled = false;
      this.broadcastSeconds = Number(cfg.broadcastSeconds) || 15;
      const ent = {
        door: (cfg.haFrontDoorEntity || "").trim(),
        operator: (cfg.haFrontDoorOperatorEntity || "").trim(),
        backDoor: (cfg.haBackDoorEntity || "").trim(),
        backOperator: (cfg.haBackDoorOperatorEntity || "").trim(),
        doorbell: (cfg.haDoorbellEntity || "").trim(),
      };
      if (!this.annUnsub) {
        try {
          this.annUnsub = await hass.connection.subscribeMessage((a) => this._onAnnouncement(a), {
            type: "va_rundown_tweaks/subscribe_announcements",
          });
        } catch (err) {
          console.warn("Rundown announcements:", err?.message || err); // retried on the next sync
        }
      }
      // Cameras are read from the frontend's states when shown, so they are
      // not subscribed to, but changing one still re-reads the alerts.
      const cams = {
        doorCamera: (cfg.haFrontDoorCameraEntity || "").trim(),
        backDoorCamera: (cfg.haBackDoorCameraEntity || "").trim(),
      };
      const key = JSON.stringify([ent, cams]);
      if (key === this.cfgKey) return;
      this.cams = cams;
      this._reset(ent, key);
      const ids = [...new Set(Object.values(ent).filter(Boolean))];
      if (!ids.length) return;
      this.unsub = await hass.connection.subscribeMessage((m) => this._onMessage(m), {
        type: "subscribe_entities",
        entity_ids: ids,
      });
    } catch (err) {
      console.warn("Rundown alerts:", err?.message || err);
      this.cfgKey = null; // retry on the next sync
    } finally {
      this.syncing = false;
    }
  }

  _reset(ent, key = null) {
    if (this.unsub) {
      Promise.resolve(this.unsub()).catch(() => {});
      this.unsub = null;
    }
    this.timers.forEach(clearTimeout);
    this.timers.clear();
    this.alerts.clear();
    this.states = {};
    this.ent = ent;
    this.cfgKey = key;
    this._notify();
  }

  // subscribe_entities sends the full state first ({a}) — again after every
  // reconnect — then compressed changes ({c}). Transitions only count from
  // changes, so a stale broadcast or a doorbell that was already on never
  // pops up just because the view loaded or the connection came back.
  _onMessage(m) {
    const initial = !!m.a;
    const prev = { ...this.states };
    for (const [id, st] of Object.entries(m.a || {})) this.states[id] = st.s;
    for (const [id, diff] of Object.entries(m.c || {})) {
      if (diff["+"]?.s != null) this.states[id] = diff["+"].s;
    }
    const { doorbell } = this.ent;

    if (doorbell && !initial && prev[doorbell] === "off" && this.states[doorbell] === "on") {
      this._show({ type: "doorbell", title: "Doorbell", sub: "Someone is at the door" }, DOORBELL_SECONDS);
    }

    for (const d of DOORS) {
      const door = this.ent[d.entity];
      if (!door) continue;
      const operator = this.ent[d.operator];
      const open = this.states[door] === "on" || this.states[door] === "open";
      const who = operator && isReal(this.states[operator]) ? this.states[operator] : "";
      const sub = who ? `Opened by ${who}` : "";
      const cam = this.cams[d.camera] || "";
      const cur = this.alerts.get(d.type);
      if (open && (!cur || cur.sub !== sub || cur.cam !== cam)) {
        this.alerts.set(d.type, { type: d.type, kind: "door", title: `${d.label} Door Open`, sub, cam });
        this._notify();
      } else if (!open && cur) {
        this.alerts.delete(d.type);
        this._notify();
      }
    }
  }

  // Only the speakers of this screen's View Assist device count; a screen
  // with none shows everything and names the rooms.
  _onAnnouncement(a) {
    let own = [];
    try {
      const attrs = this._hass()?.states[localStorage.getItem("view_assist_sensor")]?.attributes;
      if (attrs) own = [attrs.mic_device, attrs.mediaplayer_device, attrs.musicplayer_device].filter(Boolean);
    } catch {
      /* storage blocked */
    }
    if (own.length && a.speakers.length && !a.speakers.some((s) => own.includes(s))) return;
    const rooms = !own.length && a.rooms.length ? `Played in ${a.rooms.join(", ")}` : "";
    this._show({ type: "broadcast", title: "Announcement", msg: a.message, sub: rooms }, this.broadcastSeconds);
  }

  // The camera's MJPEG stream, authorised by the access token in its state.
  camUrl(entity, snapshot) {
    const token = this._hass()?.states[entity]?.attributes?.access_token;
    if (!token) return "";
    const base = `/api/${snapshot ? "camera_proxy" : "camera_proxy_stream"}/${encodeURIComponent(entity)}?token=${encodeURIComponent(token)}`;
    return snapshot ? `${base}&t=${Date.now()}` : base;
  }

  // Showing an alert that is already up restarts its countdown.
  _show(alert, seconds) {
    clearTimeout(this.timers.get(alert.type));
    this.alerts.set(alert.type, { ...alert, endsAt: Date.now() + seconds * 1000, total: seconds });
    this.timers.set(
      alert.type,
      setTimeout(() => {
        this.timers.delete(alert.type);
        this.alerts.delete(alert.type);
        this._notify();
      }, seconds * 1000)
    );
    this._notify();
  }
}

const watcher = (globalThis.__rundownTweaksAlerts ??= new AlertWatcher());

// Rundown design tokens (see rundown.html :root) and its .ha-alert card
// language, sized in vh like the rest of the clock view.
const CSS = `
:host { position:absolute; inset:0; display:block; pointer-events:none;
  --text:#e2e4e6; --text-rgb:226,228,230; --text-dim:#9ca3af;
  --danger:#cf6b64; --danger-rgb:207,107,100; --good:#8fcfab;
  --surface:rgba(8,9,9,.80); --border:rgba(255,255,255,.18);
  font-family:'IBM Plex Sans','Helvetica Neue',sans-serif; -webkit-font-smoothing:antialiased; }
:host([night="true"]) { --text:#ff0000; --text-rgb:255,0,0; --text-dim:rgba(255,0,0,.7);
  --danger:#ff0000; --danger-rgb:255,0,0; --good:#ff0000; --surface:rgba(0,0,0,.85); --border:rgba(255,0,0,.35); }
.np { pointer-events:auto; cursor:pointer; -webkit-tap-highlight-color:transparent; position:absolute; left:50%; top:65vh; height:15vh; width:clamp(320px,64vw,780px); max-width:92vw; transform:translateX(-50%);
  display:flex; align-items:center; gap:2vw; padding:1.4vh 1.6vw; box-sizing:border-box;
  background:rgba(8,9,9,.92); border:1px solid var(--border); border-left:4px solid var(--good); border-radius:4px;
  backdrop-filter:blur(8px); -webkit-backdrop-filter:blur(8px); box-shadow:0 8px 32px rgba(0,0,0,.45);
  animation:fadeUpNp .25s ease forwards; }
.np:active { filter:brightness(1.35); }
.np.out { pointer-events:none; animation:fadeDownNp .25s ease forwards; }
:host([night="true"]) .np { background:rgba(0,0,0,.92); }
:host([night="true"]) .np-art { opacity:.35; filter:grayscale(1); }
.np-bar { position:absolute; left:0; right:0; bottom:0; height:3px; background:rgba(255,255,255,.1); overflow:hidden; border-radius:0 0 3px 0; }
.np-bar[hidden] { display:none; }
.np-bar i { display:block; height:100%; background:var(--good); transform-origin:left center; transform:scaleX(0); }
.np-art { flex-shrink:0; height:100%; aspect-ratio:1; border-radius:3px; object-fit:cover; display:block; }
.np-ic { flex-shrink:0; height:100%; aspect-ratio:1; display:flex; align-items:center; justify-content:center; color:var(--text-dim); }
.np-ic .wx-svg { width:60%; height:60%; fill:none; stroke:none; overflow:visible; }
.np-body { flex:1; min-width:0; display:flex; flex-direction:column; justify-content:center; gap:.3vh; }
.np-title { font-weight:700; font-size:3.4vh; line-height:1.2; color:var(--text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.np-artist { font-size:2.7vh; line-height:1.2; color:var(--text-dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.np-viz { flex-shrink:0; display:flex; align-items:flex-end; gap:3px; height:3.4vh; }
.np-viz i { width:3px; height:100%; border-radius:1px; background:var(--good); transform-origin:bottom; animation:npDance .7s ease-in-out infinite alternate; }
.np-viz i:nth-child(2) { animation-delay:-.4s; } .np-viz i:nth-child(3) { animation-delay:-.2s; } .np-viz i:nth-child(4) { animation-delay:-.55s; }
@keyframes npDance { from { transform:scaleY(.2); } to { transform:scaleY(1); } }
@keyframes fadeUpNp { from { opacity:0; margin-top:8px; } to { opacity:1; margin-top:0; } }
@keyframes fadeDownNp { from { opacity:1; margin-top:0; } to { opacity:0; margin-top:8px; } }
@media (orientation:portrait) { .np { top:50vh; } }
.stack { position:absolute; left:50%; bottom:4vh; transform:translateX(-50%);
  width:clamp(320px,64vw,780px); max-width:92vw; display:flex; flex-direction:column; gap:1.4vh; }
.toast { position:relative; display:flex; flex-direction:column; justify-content:center; gap:1.4vh;
  padding:2.4vh 2.6vw; background:var(--surface); border:1px solid var(--border); border-left-width:4px; border-radius:4px;
  backdrop-filter:blur(8px); -webkit-backdrop-filter:blur(8px); box-shadow:0 8px 32px rgba(0,0,0,.45);
  overflow:hidden; animation:fadeUp .25s ease forwards; }
.toast.out { animation:fadeDown .25s ease forwards; }
.toast::before { content:''; position:absolute; inset:0; pointer-events:none; }
.toast--door { border-left-color:var(--danger); }
.toast--door::before { background:rgba(var(--danger-rgb),.14); }
.toast--doorbell { border-left-color:var(--text); }
.toast--doorbell::before { background:rgba(var(--text-rgb),.07); }
.row { position:relative; display:flex; align-items:center; gap:2.8vw; min-width:0; }
.ic { flex-shrink:0; position:relative; width:7.5vh; height:7.5vh; margin-left:.6vw; display:flex; overflow:visible; color:var(--text); }
.toast--door .ic { color:var(--danger); }
.ic .wx-svg { width:100%; height:100%; position:relative; z-index:1; fill:none; stroke:none; overflow:visible; }
.ic .ha-alert-arcs { inset:-38%; width:176%; height:176%; }
.body { flex:1; min-width:0; display:flex; flex-direction:column; gap:.5vh; }
.title { font-weight:700; font-size:3.8vh; line-height:1.15; color:var(--text); text-transform:uppercase; letter-spacing:.05em; }
.sub { font-size:2.9vh; color:var(--text-dim); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.msg { font-size:3.3vh; color:var(--text); line-height:1.35; overflow:hidden; display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; }
.cam { position:relative; display:block; align-self:center; width:auto; height:auto; max-width:100%; max-height:40vh; border-radius:3px;
  pointer-events:auto; cursor:pointer; -webkit-tap-highlight-color:transparent; }
:host([night="true"]) .cam { opacity:.35; filter:grayscale(1); }
.progress { position:relative; flex-shrink:0; height:.5vh; min-height:3px; border-radius:1px; background:rgba(255,255,255,.1); overflow:hidden; }
.fill { height:100%; width:100%; background:var(--good); transform-origin:left center; }
@keyframes fadeUp { from { opacity:0; transform:translateY(8px); } to { opacity:1; transform:none; } }
@keyframes fadeDown { from { opacity:1; transform:none; } to { opacity:0; transform:translateY(8px); } }
`;

class RundownTweaksAlerts extends HTMLElement {
  connectedCallback() {
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" }).innerHTML =
        `<style>${globalThis.RundownAlertIcons.ARCS_CSS}${CSS}</style><div class="stack"></div>`;
    }
    watcher.attach(this);
  }

  disconnectedCallback() {
    watcher.detach(this);
    window.removeEventListener("resize", this._onResize);
  }

  setPlaying(p) {
    const root = this.shadowRoot;
    if (!root) return;
    const old = root.querySelector(".np:not(.out)");
    if (!p) {
      if (old) {
        old.classList.add("out");
        setTimeout(() => old.remove(), 260);
      }
      return;
    }
    const { ICONS } = globalThis.RundownAlertIcons;
    const icon = `<div class="np-ic">${ICONS.music}</div>`;
    const el = old || document.createElement("div");
    el.className = "np";
    el.innerHTML =
      (p.art ? `<img class="np-art" src="${esc(p.art)}" alt="">` : icon) +
      `<div class="np-body"><div class="np-title">${esc(p.title)}</div>` +
      (p.artist ? `<div class="np-artist">${esc(p.artist)}</div>` : "") +
      `</div><div class="np-viz"><i></i><i></i><i></i><i></i></div>` +
      `<div class="np-bar" hidden><i></i></div>`;
    const img = el.querySelector("img");
    if (img) img.onerror = () => img.replaceWith(Object.assign(document.createElement("div"), { className: "np-ic", innerHTML: ICONS.music }));
    if (!old) {
      // The clock card has tap handling of its own underneath this.
      for (const type of ["pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend"]) {
        el.addEventListener(type, (e) => e.stopPropagation());
      }
      el.addEventListener("click", (e) => {
        e.stopPropagation();
        watcher.openPlaybackControls();
      });
      root.insertBefore(el, root.querySelector(".stack"));
    }
    this._placePlaying();
    if (!this._onResize) this._onResize = () => this._placePlaying();
    window.addEventListener("resize", this._onResize);
  }

  // Glides between readings; a new track or a seek jumps straight there.
  setProgress(frac) {
    const bar = this.shadowRoot?.querySelector(".np:not(.out) .np-bar");
    if (!bar) return;
    bar.hidden = frac == null;
    if (frac == null) return;
    const fill = bar.firstElementChild;
    const jump = Math.abs(frac - (this._shownProgress ?? 0)) > 0.05 || fill.style.transform === "";
    fill.style.transition = jump ? "none" : `transform ${PLAYING_POLL_MS}ms linear`;
    fill.style.transform = `scaleX(${frac})`;
    this._shownProgress = frac;
  }

  // Sit exactly over the date, found by the date-format clock the view puts
  // there; a customised view without it keeps the CSS position.
  _placePlaying() {
    const el = this.shadowRoot?.querySelector(".np:not(.out)");
    const date = this.getRootNode().querySelector?.("viewassist-clock[format*='%b']");
    if (!el || !date) return;
    const box = date.getBoundingClientRect(), host = this.getBoundingClientRect();
    if (!box.height) return;
    const h = Math.max(box.height * 1.25, window.innerHeight * 0.13);
    el.style.top = `${box.top + box.height / 2 - h / 2 - host.top}px`;
    el.style.height = `${h}px`;
    el.style.left = `${box.left + box.width / 2 - host.left}px`;
  }

  update(list) {
    const stack = this.shadowRoot?.querySelector(".stack");
    if (!stack) return;
    const keep = new Set();
    // Most urgent on top. The list is always in priority order, so a new
    // toast is inserted after the previous one and existing toasts never
    // move — moving a node would cancel its countdown transition.
    let prev = null;
    list.forEach((a) => {
      const sig = JSON.stringify([a.title, a.sub, a.msg, a.endsAt, a.cam]);
      keep.add(a.type);
      const el = stack.querySelector(`.toast[data-type="${a.type}"]:not(.out)`);
      if (el && el.dataset.sig === sig) {
        prev = el;
        return;
      }
      const fresh = this._toast(a, sig);
      if (el) el.replaceWith(fresh);
      else if (prev) prev.after(fresh);
      else stack.prepend(fresh);
      this._countdown(fresh, a);
      this._startCam(fresh, a.cam);
      prev = fresh;
    });
    stack.querySelectorAll(".toast:not(.out)").forEach((el) => {
      if (keep.has(el.dataset.type)) return;
      el.classList.add("out");
      setTimeout(() => el.remove(), 260);
    });
  }

  _toast(a, sig) {
    const { ICONS, ARCS } = globalThis.RundownAlertIcons;
    const el = document.createElement("div");
    el.className = `toast toast--${a.kind || a.type}`;
    el.dataset.type = a.type;
    el.dataset.sig = sig;
    el.innerHTML =
      `<div class="row"><div class="ic">${ARCS}${ICONS[a.kind || a.type]}</div><div class="body">` +
      `<div class="title">${esc(a.title)}</div>` +
      (a.msg ? `<div class="msg">${esc(a.msg)}</div>` : "") +
      (a.sub ? `<div class="sub">${esc(a.sub)}</div>` : "") +
      `</div></div>` +
      (a.cam ? `<img class="cam" alt="">` : "") +
      (a.endsAt ? `<div class="progress"><div class="fill"></div></div>` : "");
    return el;
  }

  // Live feed, or a snapshot every CAM_SNAPSHOT_MS if the stream fails. Tap
  // for the camera's more-info dialog; the clock card underneath has tap
  // handling of its own, so its events stop here.
  _startCam(el, entity) {
    const img = el.querySelector("img.cam");
    if (!img || !entity) return;
    const snapshots = () => {
      img.onerror = null;
      const tick = () => {
        if (!img.isConnected) return;
        const url = watcher.camUrl(entity, true);
        if (url) img.src = url;
        setTimeout(tick, CAM_SNAPSHOT_MS);
      };
      tick();
    };
    const url = watcher.camUrl(entity, false);
    if (url) {
      img.onerror = snapshots;
      img.src = url;
    } else {
      snapshots();
    }
    for (const type of ["pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend"]) {
      img.addEventListener(type, (e) => e.stopPropagation());
    }
    img.addEventListener("click", (e) => {
      e.stopPropagation();
      this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: entity }, bubbles: true, composed: true }));
    });
  }

  // Counts the bar down from however much of the alert's time is left, so a
  // re-created element picks up where the previous one was.
  _countdown(el, a) {
    const fill = el.querySelector(".fill");
    if (!fill) return;
    const left = Math.max(0, (a.endsAt - Date.now()) / 1000);
    fill.style.transform = `scaleX(${a.total ? left / a.total : 0})`;
    void fill.offsetWidth;
    fill.style.transition = `transform ${left}s linear`;
    fill.style.transform = "scaleX(0)";
  }
}

if (!customElements.get("rundown-tweaks-alerts")) {
  customElements.define("rundown-tweaks-alerts", RundownTweaksAlerts);
}
