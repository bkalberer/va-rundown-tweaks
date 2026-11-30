// View Assist Rundown Tweaks — Voice card, shown as the "rundownvoice" View
// Assist view (reached from the Rundown button bar).
//
// A full-screen page for talking to Pipecat Assist in realtime, dressed like
// Rundown: the Rundown photo slideshow behind a scrim, and the Pipecat Assist
// card restyled to match the Rundown theme in use. M3 Luxe gets a frosted
// tonal card; every other theme gets the original Glass look. The card keeps
// doing all the audio work; this file only hosts and restyles it.
//
// The card rebuilds its shadow root with innerHTML on every state change, so
// the restyle goes in adoptedStyleSheets, which survive that and come after
// the card's own <style> in the cascade.

const CARD_TAG = "pipecat-assist-card";
// The accent drives the card's visualiser glow: M3 primary teal, or Glass --hi.
const ACCENTS = { m3: "#82d5cb", glass: "#c8cdd2" };
const FONTS_ID = "va-rundown-voice-fonts";
const FONTS_URL = {
  m3: "https://fonts.googleapis.com/css2?family=Roboto+Flex:opsz,wdth,wght@8..144,25..151,100..1000&display=swap",
  glass: "https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@300;400;500;600&display=swap",
};
const SIGNED_PREFIXES = ["/api/va_rundown_tweaks/photo/", "/immich/"];

const PANEL_CSS = `
  :host {
    --m3-surface: #0e1514;
    --m3-on: #dde4e2;
    --m3-on-var: #bec9c6;
    --m3-chip: rgba(37,43,42,.7);
    --font-sans: 'Roboto Flex', Roboto, system-ui, -apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
    display: block;
    position: relative;
    height: 100%;
    min-height: 100dvh;
    overflow: hidden;
    background: var(--m3-surface);
    color: var(--m3-on);
    font-family: var(--font-sans);
    font-variant-numeric: tabular-nums;
  }
  .bg, .scrim { position: absolute; inset: 0; }
  .slide {
    position: absolute; inset: -4%;
    background: center / cover no-repeat;
    opacity: 0;
    transition: opacity 1.6s cubic-bezier(.2,0,0,1);
  }
  .slide.on { opacity: 1; animation: kb var(--kb-dur, 25s) linear forwards; }
  @keyframes kb { from { transform: scale(1); } to { transform: scale(1.06); } }
  .scrim {
    background: linear-gradient(to bottom, rgba(14,21,20,.45) 0%, rgba(14,21,20,.25) 45%, rgba(14,21,20,.6) 100%);
  }
  .shell {
    position: relative;
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    height: 100dvh;
    box-sizing: border-box;
    padding: 0 clamp(16px, 3vw, 40px) clamp(16px, 3vw, 40px);
  }
  /* Room for the Rundown button bar, which floats over the view. */
  :host([sidebar="right"]) .shell { padding-right: var(--sidebar-pad); }
  :host([sidebar="left"]) .shell { padding-left: var(--sidebar-pad); }
  header {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 64px;
  }
  .label {
    display: inline-flex; align-items: center; gap: 8px;
    font-size: 15px; font-weight: 500; letter-spacing: .01em;
    color: var(--m3-on-var);
  }
  .label svg { width: 20px; height: 20px; fill: currentColor; }
  .clock {
    margin-left: auto;
    font-size: clamp(22px, 2.6vw, 34px);
    font-weight: 400;
    font-variation-settings: 'wdth' 100, 'opsz' 48;
    color: var(--m3-on);
  }
  main { display: grid; place-items: center; min-height: 0; }
  .frame { width: min(100%, 820px); height: min(100%, 680px); }
  .frame > * { display: block; height: 100%; }
  .notice {
    max-width: 520px;
    padding: 24px 28px;
    border-radius: 28px;
    background: rgba(22,29,28,.62);
    -webkit-backdrop-filter: blur(28px) saturate(1.2);
    backdrop-filter: blur(28px) saturate(1.2);
    font-size: 17px; line-height: 1.45;
    color: var(--m3-on-var);
  }
  /* Glass: Rundown's original theme, IBM Plex and hairline-bordered glass. */
  :host([theme="glass"]) {
    --m3-surface: #080909;
    --m3-on: #e2e4e6;
    --m3-on-var: #a3aab4;
    --font-sans: 'IBM Plex Sans', 'Helvetica Neue', sans-serif;
  }
  :host([theme="glass"]) .scrim {
    background: linear-gradient(to bottom, rgba(5,6,8,.75) 0%, rgba(5,6,8,.58) 55%, rgba(5,6,8,.80) 100%);
  }
  :host([theme="glass"]) .label {
    font-size: 12px; font-weight: 600; letter-spacing: .14em; text-transform: uppercase;
  }
  :host([theme="glass"]) .clock { font-weight: 300; letter-spacing: -.01em; font-variation-settings: normal; }
  :host([theme="glass"]) .notice {
    border-radius: 4px;
    border: 1px solid rgba(255,255,255,.085);
    background: rgba(255,255,255,.055);
    -webkit-backdrop-filter: blur(20px);
    backdrop-filter: blur(20px);
  }
  @media (prefers-reduced-motion: reduce) {
    .slide { transition: none; }
    .slide.on { animation: none; }
  }
`;

// Restyles for the card's shadow root, one per theme. Selectors follow
// pipecat-assist-card 0.2.7; if a card update renames them the card just falls
// back to its own look.
const CARD_CSS = {};
CARD_CSS.m3 = `
  :host { display: block; height: 100%; }
  ha-card {
    height: 100% !important;
    max-height: none !important;
    border: 0 !important;
    border-radius: 28px !important;
    background: rgba(22,29,28,.62) !important;
    -webkit-backdrop-filter: blur(28px) saturate(1.2);
    backdrop-filter: blur(28px) saturate(1.2);
    box-shadow: none !important;
    color: #dde4e2 !important;
    font-family: 'Roboto Flex', Roboto, system-ui, -apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
  }
  .wrap, .wrap.compact {
    max-height: none !important;
    padding: clamp(18px, 2.4vw, 28px) clamp(20px, 2.8vw, 32px) 0 !important;
  }
  h3 {
    font-size: clamp(20px, 2.2vw, 26px) !important;
    font-weight: 600 !important;
    color: #dde4e2 !important;
  }
  .status-pill {
    min-height: 28px !important;
    padding: 4px 12px !important;
    border: 0 !important;
    border-radius: 8px !important;
    box-shadow: none !important;
    background: rgba(37,43,42,.7) !important;
    color: #bec9c6 !important;
    font-size: 13px !important;
    font-weight: 600 !important;
  }
  .status-pill.connecting { background: #334b48 !important; color: #cce8e3 !important; }
  .status-pill.connected { background: #00504a !important; color: #9ef2e7 !important; }
  .status-pill.error { background: #93000a !important; color: #ffdad6 !important; }
  button, button.main-button {
    min-height: 56px !important;
    padding: 0 26px !important;
    border-radius: 16px !important;
    background: #82d5cb !important;
    color: #003733 !important;
    box-shadow: none !important;
    font-size: 16px !important;
    font-weight: 600 !important;
    letter-spacing: .01em;
  }
  .head:has(.status-pill.connecting) button.main-button,
  .head:has(.status-pill.connected) button.main-button {
    background: #93000a !important;
    color: #ffdad6 !important;
  }
  button:hover { transform: none !important; filter: brightness(1.06) !important; box-shadow: none !important; }
  .transcript-layer { top: clamp(84px, 9vw, 100px) !important; left: clamp(20px, 2.8vw, 32px) !important; right: clamp(20px, 2.8vw, 32px) !important; }
  .transcript-placeholder {
    color: #bec9c6 !important;
    font-size: clamp(20px, 2.3vw, 28px) !important;
    font-weight: 400 !important;
    text-shadow: none !important;
  }
  .transcript-msg { text-shadow: none !important; }
  .transcript-msg.user {
    color: #bec9c6 !important;
    font-size: clamp(16px, 1.7vw, 20px) !important;
    font-weight: 400 !important;
  }
  .transcript-msg.assistant {
    color: #dde4e2 !important;
    font-size: clamp(21px, 2.5vw, 30px) !important;
    line-height: 1.32 !important;
    font-weight: 500 !important;
  }
  .visualizer-shell::before { border-top-color: rgba(130,213,203,.5) !important; }
  .visualizer-shell::after { opacity: .7; }
  .version { color: rgba(190,201,198,.45) !important; }
`;

CARD_CSS.glass = `
  :host { display: block; height: 100%; }
  ha-card {
    height: 100% !important;
    max-height: none !important;
    border: 1px solid rgba(255,255,255,.085) !important;
    border-radius: 4px !important;
    background: rgba(255,255,255,.055) !important;
    -webkit-backdrop-filter: blur(20px);
    backdrop-filter: blur(20px);
    box-shadow: none !important;
    color: #e2e4e6 !important;
    font-family: 'IBM Plex Sans', 'Helvetica Neue', sans-serif;
  }
  .wrap, .wrap.compact {
    max-height: none !important;
    padding: clamp(16px, 2vw, 24px) clamp(18px, 2.4vw, 28px) 0 !important;
  }
  .head { padding-bottom: 14px; border-bottom: 1px solid rgba(255,255,255,.055); }
  h3 {
    font-size: 13px !important;
    font-weight: 600 !important;
    letter-spacing: .14em !important;
    text-transform: uppercase;
    color: #a3aab4 !important;
  }
  .status-pill {
    min-height: 22px !important;
    padding: 2px 8px !important;
    border: 1px solid rgba(255,255,255,.1) !important;
    border-radius: 2px !important;
    box-shadow: none !important;
    background: transparent !important;
    color: #8a919b !important;
    font-family: 'IBM Plex Mono', 'Courier New', monospace;
    font-size: 11px !important;
    font-weight: 500 !important;
    letter-spacing: .08em;
    text-transform: uppercase;
  }
  .status-pill.connecting { color: #c8cdd2 !important; border-color: rgba(255,255,255,.3) !important; }
  .status-pill.connected { color: #8fcfab !important; border-color: rgba(143,207,171,.4) !important; }
  .status-pill.error { color: #cf6b64 !important; border-color: rgba(207,107,100,.4) !important; }
  button, button.main-button {
    min-height: 44px !important;
    padding: 0 22px !important;
    border: 1px solid rgba(255,255,255,.9) !important;
    border-radius: 2px !important;
    background: rgba(255,255,255,.9) !important;
    color: #000 !important;
    box-shadow: none !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    letter-spacing: .08em;
    text-transform: uppercase;
  }
  .head:has(.status-pill.connecting) button.main-button,
  .head:has(.status-pill.connected) button.main-button {
    background: transparent !important;
    color: #cf6b64 !important;
    border-color: rgba(207,107,100,.45) !important;
  }
  button:hover { transform: none !important; filter: none !important; box-shadow: none !important; background: #fff !important; }
  .head:has(.status-pill.connecting) button.main-button:hover,
  .head:has(.status-pill.connected) button.main-button:hover { background: rgba(207,107,100,.08) !important; }
  .transcript-layer { top: clamp(78px, 8vw, 92px) !important; left: clamp(18px, 2.4vw, 28px) !important; right: clamp(18px, 2.4vw, 28px) !important; }
  .transcript-placeholder {
    color: #a3aab4 !important;
    font-size: clamp(20px, 2.3vw, 28px) !important;
    font-weight: 300 !important;
    text-shadow: 0 1px 3px rgba(0,0,0,.7), 0 0 14px rgba(0,0,0,.35) !important;
  }
  .transcript-msg { text-shadow: 0 1px 3px rgba(0,0,0,.7), 0 0 14px rgba(0,0,0,.35) !important; }
  .transcript-msg.user {
    color: #a3aab4 !important;
    font-size: clamp(15px, 1.6vw, 19px) !important;
    font-weight: 400 !important;
  }
  .transcript-msg.assistant {
    color: #e2e4e6 !important;
    font-size: clamp(21px, 2.5vw, 30px) !important;
    line-height: 1.35 !important;
    font-weight: 300 !important;
  }
  .visualizer-shell::before { border-top-color: rgba(255,255,255,.3) !important; }
  .visualizer-shell::after { opacity: .5; }
  .version { color: #8a919b !important; font-family: 'IBM Plex Mono', 'Courier New', monospace; }
`;

const VOICE_ICON = '<svg viewBox="0 0 24 24"><path d="M9 5a4 4 0 1 1 0 8 4 4 0 0 1 0-8m0 10c2.67 0 8 1.34 8 4v2H1v-2c0-2.66 5.33-4 8-4m7.76-9.64C18.78 7.56 18.78 10.61 16.76 12.64l-1.68-1.69c.84-1.18.84-2.71 0-3.89l1.68-1.7M20.07 2c3.93 4.05 3.9 10.11 0 14l-1.63-1.63c2.77-3.18 2.77-7.72 0-10.74L20.07 2z"/></svg>';

const cardSheets = {};
function restyleCard(card, skin) {
  if (!card.shadowRoot) return false;
  if (!cardSheets[skin]) {
    cardSheets[skin] = new CSSStyleSheet();
    cardSheets[skin].replaceSync(CARD_CSS[skin]);
  }
  if (!card.shadowRoot.adoptedStyleSheets.includes(cardSheets[skin])) {
    card.shadowRoot.adoptedStyleSheets = [...card.shadowRoot.adoptedStyleSheets, cardSheets[skin]];
  }
  return true;
}

class VaRundownVoiceCard extends HTMLElement {
  constructor() {
    super();
    this._photos = [];
    this._photoIdx = 0;
    this._interval = 22;
  }

  // sidebar_position / sidebar_pad are filled in by the integration when the
  // Rundown button bar is on, so the card draws the bar and leaves room for it.
  setConfig(config) {
    this._config = config || {};
  }

  getCardSize() {
    return 12;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._card) this._card.hass = hass;
    if (this._menu) this._menu.hass = hass;
    if (first) {
      this._render();
      this._start();
    }
  }

  connectedCallback() {
    if (this._hass && !this._clockTimer) this._startTimers();
  }

  disconnectedCallback() {
    clearInterval(this._clockTimer);
    clearInterval(this._photoTimer);
    this._clockTimer = this._photoTimer = undefined;
  }

  _render() {
    if (this.shadowRoot) return;
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>${PANEL_CSS}</style>
      <div class="bg" aria-hidden="true"><div class="slide"></div><div class="slide"></div></div>
      <div class="scrim" aria-hidden="true"></div>
      <div class="shell">
        <header>
          <span class="label">${VOICE_ICON}Voice</span>
          <span class="clock"></span>
        </header>
        <main><div class="frame"></div></main>
      </div>`;
    const side = this._config && this._config.sidebar_position;
    if (side) {
      this.setAttribute("sidebar", side === "left" ? "left" : "right");
      this.style.setProperty("--sidebar-pad", this._config.sidebar_pad || "clamp(70px, 9vw, 110px)");
      if (customElements.get("view-assist-menu-card")) {
        this._menu = document.createElement("view-assist-menu-card");
        this._menu.setConfig({ position: side, reverse: true });
        this._menu.hass = this._hass;
        this.shadowRoot.appendChild(this._menu);
      }
    }
    this._startTimers();
  }

  // The look follows Rundown's theme setting: M3 Luxe, or Glass for the rest.
  // ?theme=glass or ?theme=m3 on the view URL previews the other one.
  async _start() {
    let cfg = {};
    try {
      cfg = await this._hass.callWS({ type: "va_rundown_tweaks/config" });
    } catch (err) {
      console.warn("Voice card: Rundown config unavailable", err);
    }
    const asked = new URLSearchParams(window.location.search).get("theme");
    const skin = asked === "glass" || asked === "m3" ? asked : cfg.theme === "m3_luxe" ? "m3" : "glass";
    this.setAttribute("theme", skin);
    this._mountCard(skin);
    this._loadRundown(cfg, skin);
  }

  _startTimers() {
    this._tick();
    this._clockTimer = setInterval(() => this._tick(), 15000);
    if (this._photos.length > 1 && !this._photoTimer) {
      this._photoTimer = setInterval(() => this._nextPhoto(), this._interval * 1000);
    }
  }

  _tick() {
    const el = this.shadowRoot && this.shadowRoot.querySelector(".clock");
    if (el) el.textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }

  async _mountCard(skin) {
    const frame = this.shadowRoot.querySelector(".frame");
    const defined = await Promise.race([
      customElements.whenDefined(CARD_TAG).then(() => true),
      new Promise((resolve) => setTimeout(() => resolve(false), 15000)),
    ]);
    if (!defined) {
      frame.innerHTML = `<div class="notice">The Pipecat Assist card didn't load. Check that the Pipecat Assist integration is running, then reload this page.</div>`;
      return;
    }
    const card = document.createElement(CARD_TAG);
    card.setConfig({ type: `custom:${CARD_TAG}`, name: "Claude", transport: "auto", accent_color: ACCENTS[skin] });
    card.hass = this._hass;
    frame.replaceChildren(card);
    this._card = card;
    // The card attaches its shadow root in setConfig; wait a frame if not.
    if (!restyleCard(card, skin)) requestAnimationFrame(() => restyleCard(card, skin));
  }

  // Photos and fonts come from the Rundown config, so this page shows the
  // same slideshow as the screens.
  _loadRundown(cfg, skin) {
    const fontsId = `${FONTS_ID}-${skin}`;
    if (cfg.loadFonts && !document.getElementById(fontsId)) {
      const link = Object.assign(document.createElement("link"), {
        id: fontsId,
        rel: "stylesheet",
        href: FONTS_URL[skin],
      });
      document.head.appendChild(link);
    }
    this._interval = Number(cfg.bgInterval) || 22;
    this._localPath = cfg.bgLocalPath || "";
    this._photos = [...(cfg.bgImages || [])];
    if (cfg.bgShuffle) this._photos.sort(() => Math.random() - 0.5);
    if (!this._photos.length) return;
    this._nextPhoto();
    clearInterval(this._photoTimer);
    if (this._photos.length > 1) {
      this._photoTimer = setInterval(() => this._nextPhoto(), this._interval * 1000);
    }
  }

  async _photoUrl(url) {
    if (SIGNED_PREFIXES.some((p) => url.startsWith(p))) {
      return (await this._hass.callWS({ type: "auth/sign_path", path: url, expires: 600 })).path;
    }
    if (this._localPath && !/^(?:[a-z+]+:)?\/\//i.test(url) && !url.startsWith("/") && !url.startsWith("data:")) {
      return (this._localPath.endsWith("/") ? this._localPath : `${this._localPath}/`) + url;
    }
    return url;
  }

  async _nextPhoto() {
    if (document.hidden || !this._photos.length) return;
    const raw = this._photos[this._photoIdx % this._photos.length];
    this._photoIdx += 1;
    let url;
    try {
      url = await this._photoUrl(raw);
    } catch (err) {
      console.warn("Voice card: could not sign photo", err);
      return;
    }
    const img = new Image();
    img.onload = () => {
      const slides = this.shadowRoot.querySelectorAll(".slide");
      const next = slides[0].classList.contains("on") ? slides[1] : slides[0];
      const prev = next === slides[0] ? slides[1] : slides[0];
      next.style.backgroundImage = `url("${url.replace(/"/g, "%22")}")`;
      next.style.setProperty("--kb-dur", `${this._interval + 3}s`);
      next.classList.remove("on");
      void next.offsetWidth; // restart the slow zoom
      next.classList.add("on");
      prev.classList.remove("on");
    };
    img.src = url;
  }
}

if (!customElements.get("va-rundown-voice-card")) {
  customElements.define("va-rundown-voice-card", VaRundownVoiceCard);
}
