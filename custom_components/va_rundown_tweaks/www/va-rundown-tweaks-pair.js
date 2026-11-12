// <va-rundown-tweaks-pair> — the /va-rundown-tweaks-pair page (admins only).
//
// Opened by scanning the QR code a TV or kiosk browser shows when it loads
// Rundown without a Home Assistant session (see pairing.py and
// connectDisplay() in rundown.html). Shows who is asking, lets an admin
// name and approve or decline the display, and lists paired displays so
// any of them can be signed out.

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function normalizeCode(text) {
  const raw = String(text || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
  return raw.length === 8 ? `${raw.slice(0, 4)}-${raw.slice(4)}` : "";
}

// A friendly default name and a short description from the user agent.
function describeDevice(ua) {
  const device = /AFT[A-Z0-9]*/.test(ua)
    ? "Fire TV"
    : /BRAVIA|GoogleTV|Android TV|SHIELD|AndroidTV/i.test(ua)
      ? "Android TV"
      : /Tizen/i.test(ua)
        ? "Samsung TV"
        : /Web0S|webOS/i.test(ua)
          ? "LG TV"
          : /CrKey/.test(ua)
            ? "Chromecast"
            : /Android/.test(ua)
              ? "Android device"
              : /iPad|iPhone/.test(ua)
                ? "iOS device"
                : "Display";
  const browser = /Fully/i.test(ua)
    ? "Fully Kiosk"
    : /Silk/.test(ua)
      ? "Silk"
      : /SamsungBrowser/.test(ua)
        ? "Samsung Internet"
        : /Firefox/.test(ua)
          ? "Firefox"
          : /Chrome/.test(ua)
            ? "Chrome"
            : /Safari/.test(ua)
              ? "Safari"
              : "";
  return { device, browser };
}

function ago(seconds) {
  if (seconds < 60) return "just now";
  const m = Math.round(seconds / 60);
  return m === 1 ? "1 minute ago" : `${m} minutes ago`;
}

function when(iso) {
  if (!iso) return "never";
  return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

const CSS = `
:host { display:block; min-height:100vh; box-sizing:border-box; background:var(--primary-background-color,#111);
  color:var(--primary-text-color,#e1e1e1); font-family:var(--ha-font-family-body, Roboto, "Noto", sans-serif); }
* { box-sizing:border-box; }
header { display:flex; align-items:center; gap:12px; height:56px; padding:0 12px; background:var(--app-header-background-color, var(--primary-color,#03a9f4));
  color:var(--app-header-text-color,#fff); font-size:20px; }
header button { all:unset; cursor:pointer; width:40px; height:40px; display:flex; align-items:center; justify-content:center; border-radius:50%; }
header button svg { width:24px; height:24px; fill:currentColor; }
main { max-width:640px; margin:0 auto; padding:16px; display:flex; flex-direction:column; gap:16px; }
.card { background:var(--card-background-color,#1c1c1c); border-radius:var(--ha-card-border-radius,12px);
  border:1px solid var(--divider-color, rgba(255,255,255,.12)); padding:16px; display:flex; flex-direction:column; gap:12px; }
h2 { margin:0; font-size:18px; font-weight:500; }
p { margin:0; line-height:1.5; color:var(--secondary-text-color,#9e9e9e); }
.code { font-family:"IBM Plex Mono","Roboto Mono",monospace; font-size:34px; font-weight:600; letter-spacing:.1em; text-align:center;
  padding:12px; border-radius:8px; background:var(--secondary-background-color, rgba(255,255,255,.05)); color:var(--primary-text-color); }
dl { margin:0; display:grid; grid-template-columns:auto 1fr; gap:6px 16px; }
dt { color:var(--secondary-text-color,#9e9e9e); }
dd { margin:0; overflow-wrap:anywhere; }
.ua { font-size:12px; color:var(--secondary-text-color,#9e9e9e); overflow-wrap:anywhere; }
.warn { padding:10px 12px; border-radius:8px; background:rgba(var(--rgb-warning-color, 255,166,0), .12); color:var(--primary-text-color); line-height:1.45; }
label { display:flex; flex-direction:column; gap:6px; font-size:14px; color:var(--secondary-text-color,#9e9e9e); }
input { font:inherit; font-size:16px; padding:12px; border-radius:8px; color:var(--primary-text-color);
  background:var(--input-fill-color, var(--secondary-background-color, rgba(255,255,255,.05)));
  border:1px solid var(--divider-color, rgba(255,255,255,.2)); }
input.codein { font-family:"IBM Plex Mono","Roboto Mono",monospace; text-transform:uppercase; letter-spacing:.1em; font-size:22px; text-align:center; }
.actions { display:flex; gap:8px; justify-content:flex-end; flex-wrap:wrap; }
button.btn { font:inherit; font-size:15px; font-weight:500; padding:10px 18px; border-radius:20px; cursor:pointer; border:1px solid transparent; }
button.primary { background:var(--primary-color,#03a9f4); color:var(--text-primary-color,#fff); }
button.plain { background:transparent; color:var(--primary-color,#03a9f4); border-color:var(--divider-color, rgba(255,255,255,.2)); }
button.danger { background:transparent; color:var(--error-color,#db4437); border-color:var(--divider-color, rgba(255,255,255,.2)); }
button:disabled { opacity:.5; cursor:default; }
.error { color:var(--error-color,#db4437); }
.ok { color:var(--success-color,#43a047); font-weight:500; }
ul { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; }
li { display:flex; align-items:center; gap:12px; padding:12px 0; border-top:1px solid var(--divider-color, rgba(255,255,255,.12)); }
li:first-child { border-top:0; }
li .grow { flex:1; min-width:0; }
li .name { font-weight:500; }
li .meta { font-size:13px; color:var(--secondary-text-color,#9e9e9e); }
`;

const MENU_ICON =
  '<svg viewBox="0 0 24 24"><path d="M3,6H21V8H3V6M3,11H21V13H3V11M3,16H21V18H3V16Z"/></svg>';

class VaRundownTweaksPair extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._code = normalizeCode(new URLSearchParams(location.search).get("code"));
    this._request = null; // pair/info result
    this._error = "";
    this._done = "";
    this._busy = false;
    this._displays = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._render();
      if (this._code) this._lookup(this._code);
      this._loadDisplays();
    }
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._hass) this._render();
  }

  async _lookup(code) {
    this._error = "";
    this._done = "";
    this._request = null;
    this._code = code;
    this._nameDraft = undefined;
    this._render();
    try {
      this._request = await this._hass.callWS({ type: "va_rundown_tweaks/pair/info", code });
    } catch (err) {
      this._error = err?.message || "Could not look up that code";
    }
    this._render();
  }

  async _loadDisplays() {
    try {
      this._displays = (await this._hass.callWS({ type: "va_rundown_tweaks/displays" })).displays;
    } catch (err) {
      this._displays = [];
      this._error = this._error || err?.message || "Could not load displays";
    }
    // Only this section: re-rendering the page would drop focus from the name field.
    const box = this.shadowRoot.querySelector("#displays");
    if (box) this._bindDisplays((box.innerHTML = this._displaysCard(), box));
    else this._render();
  }

  async _decide(approve) {
    if (this._busy || !this._request) return;
    const name = this.shadowRoot.querySelector("#name")?.value.trim() || "";
    if (approve && !name) {
      this._error = "Give the display a name.";
      this._render();
      return;
    }
    this._busy = true;
    this._error = "";
    this._render();
    try {
      if (approve) {
        await this._hass.callWS({ type: "va_rundown_tweaks/pair/approve", code: this._request.code, name });
        this._done = `${name} is connected. It will show Rundown in a few seconds.`;
      } else {
        await this._hass.callWS({ type: "va_rundown_tweaks/pair/deny", code: this._request.code });
        this._done = "Declined. The display will show a new code.";
      }
      this._request = null;
      this._code = "";
      history.replaceState(null, "", location.pathname);
      this._loadDisplays();
    } catch (err) {
      this._error = err?.message || "That didn't work";
    }
    this._busy = false;
    this._render();
  }

  async _signOut(id, name) {
    if (!confirm(`Sign out ${name}? It will show a new pairing code.`)) return;
    try {
      await this._hass.callWS({ type: "va_rundown_tweaks/displays/remove", id });
    } catch (err) {
      this._error = err?.message || "Could not sign out that display";
    }
    this._loadDisplays();
  }

  _requestCard() {
    const r = this._request;
    if (this._done) {
      return `<div class="card"><h2>Pair a display</h2><p class="ok">${esc(this._done)}</p>
        <div class="actions"><button class="btn plain" id="again">Pair another display</button></div></div>`;
    }
    if (!r) {
      return `<div class="card">
        <h2>Pair a display</h2>
        <p>Open Rundown on the TV or kiosk browser and enter the code it shows, or scan its QR code with your phone.</p>
        <label>Code on the display<input class="codein" id="code" maxlength="9" autocomplete="off" autocapitalize="characters" placeholder="ABCD-EFGH" value="${esc(this._code)}"></label>
        ${this._error ? `<p class="error">${esc(this._error)}</p>` : ""}
        <div class="actions"><button class="btn primary" id="find">Continue</button></div>
      </div>`;
    }
    const { device, browser } = describeDevice(r.user_agent);
    return `<div class="card">
      <h2>A display wants to connect</h2>
      <div class="code">${esc(r.code)}</div>
      <p>Check that this matches the code on the screen in front of you.</p>
      <dl>
        <dt>Device</dt><dd>${esc(device)}${browser ? ` · ${esc(browser)}` : ""}</dd>
        <dt>Address</dt><dd>${esc(r.ip || "unknown")}</dd>
        <dt>Requested</dt><dd>${esc(ago(r.age))} · code expires in ${Math.max(1, Math.round(r.expires_in / 60))} min</dd>
      </dl>
      <div class="ua">${esc(r.user_agent)}</div>
      <div class="warn">Approving signs this display in as the <b>${esc(r.user_name)}</b> user. It can read every
        entity's state and run actions, but not change Home Assistant's configuration. Only approve a display you can see.</div>
      <label>Name<input id="name" maxlength="60" value="${esc(this._nameDraft ?? (device === "Display" ? "" : device))}" placeholder="Living room TV"></label>
      ${this._error ? `<p class="error">${esc(this._error)}</p>` : ""}
      <div class="actions">
        <button class="btn danger" id="deny" ${this._busy ? "disabled" : ""}>Decline</button>
        <button class="btn primary" id="approve" ${this._busy ? "disabled" : ""}>Approve</button>
      </div>
    </div>`;
  }

  _displaysCard() {
    if (this._displays === null) return `<div class="card"><h2>Paired displays</h2><p>Loading…</p></div>`;
    if (!this._displays.length) {
      return `<div class="card"><h2>Paired displays</h2><p>No displays are paired yet.</p></div>`;
    }
    const rows = this._displays
      .map(
        (d) => `<li><div class="grow"><div class="name">${esc(d.name)}</div>
          <div class="meta">Paired ${esc(when(d.paired_at))} by ${esc(d.paired_by)} · last used ${esc(when(d.last_used_at))}</div></div>
          <button class="btn danger" data-id="${esc(d.id)}" data-name="${esc(d.name)}">Sign out</button></li>`
      )
      .join("");
    return `<div class="card"><h2>Paired displays</h2><ul>${rows}</ul></div>`;
  }

  _render() {
    if (!this._hass) return;
    const nameInput = this.shadowRoot.querySelector("#name");
    if (nameInput) this._nameDraft = nameInput.value;
    this.shadowRoot.innerHTML = `<style>${CSS}</style>
      <header>${this._narrow ? `<button id="menu" aria-label="Menu">${MENU_ICON}</button>` : ""}<span>Rundown displays</span></header>
      <main>${this._requestCard()}<div id="displays">${this._displaysCard()}</div></main>`;

    const $ = (sel) => this.shadowRoot.querySelector(sel);
    $("#menu")?.addEventListener("click", () =>
      this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }))
    );
    const find = () => {
      const code = normalizeCode($("#code").value);
      if (!code) {
        this._error = "Enter the 8-character code shown on the display.";
        this._render();
        return;
      }
      this._lookup(code);
    };
    $("#find")?.addEventListener("click", find);
    $("#code")?.addEventListener("keydown", (e) => e.key === "Enter" && find());
    $("#approve")?.addEventListener("click", () => this._decide(true));
    $("#deny")?.addEventListener("click", () => this._decide(false));
    $("#again")?.addEventListener("click", () => {
      this._done = "";
      this._nameDraft = undefined;
      this._render();
    });
    this._bindDisplays(this.shadowRoot);
  }

  _bindDisplays(root) {
    root.querySelectorAll("button[data-id]").forEach((b) =>
      b.addEventListener("click", () => this._signOut(b.dataset.id, b.dataset.name))
    );
  }
}

if (!customElements.get("va-rundown-tweaks-pair")) {
  customElements.define("va-rundown-tweaks-pair", VaRundownTweaksPair);
}
