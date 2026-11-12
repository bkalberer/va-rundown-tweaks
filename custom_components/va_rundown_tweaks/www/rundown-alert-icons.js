// View Assist Rundown Tweaks — shared Home Assistant alert icons.
//
// Used by the Rundown page's HA Alerts panel/slide and by the clock view's
// <rundown-tweaks-alerts> toasts. Loaded as a classic <script> by
// rundown.html and imported by rundown-alerts-toast.js; either way it
// defines globalThis.RundownAlertIcons.
//
// As with rundown-wx-icons.js, stroke/fill live on the drawn shapes, never
// on the outer <svg>, which both hosts style with `stroke:none`.
(function (root) {
  const svg = (paths) =>
    `<svg viewBox="0 0 24 24" class="wx-svg" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`;

  const ICONS = {
    door: svg(
      '<path stroke="currentColor" d="M4 21V5.2a1 1 0 0 1 .78-.97l7-1.75A1 1 0 0 1 13 3.45V21"/>' +
        '<path stroke="currentColor" d="M4 21h16"/><path stroke="currentColor" d="m16.5 6.2 3.5.8v14"/>' +
        '<circle cx="10.3" cy="12.5" r="1" fill="currentColor" stroke="none"/>'
    ),
    broadcast: svg(
      '<path stroke="currentColor" d="M3 10v4a1 1 0 0 0 1 1h2l4.5 4.5a.5.5 0 0 0 .85-.36V4.86a.5.5 0 0 0-.85-.36L6 9H4a1 1 0 0 0-1 1Z"/>' +
        '<path stroke="currentColor" d="M15.5 8.5a5 5 0 0 1 0 7"/><path stroke="currentColor" d="M18.5 5.5a9 9 0 0 1 0 13"/>'
    ),
    music: svg(
      '<path stroke="currentColor" d="M9 18V5l12-2v13"/><circle stroke="currentColor" cx="6" cy="18" r="3"/>' +
        '<circle stroke="currentColor" cx="18" cy="16" r="3"/>'
    ),
    doorbell: svg(
      '<path stroke="currentColor" d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/>' +
        '<path stroke="currentColor" d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>'
    ),
  };

  // Three pairs of arcs (near/mid/far, each pair flanking the icon on
  // opposite sides) that cycle in as 1 pair, then 2, then all 3, then fade
  // together and restart — see the ha-arc-1/2/3 keyframes, which encode the
  // whole build-up/fade timeline directly (not animation-delay, which can't
  // express "stay joined together" across three staggered loops).
  const ARCS = `<svg class="ha-alert-arcs" viewBox="0 0 48 48">
  <circle class="ha-arc ha-arc-1" cx="24" cy="24" r="12" transform="rotate(-40 24 24)" />
  <circle class="ha-arc ha-arc-1" cx="24" cy="24" r="12" transform="rotate(140 24 24)" />
  <circle class="ha-arc ha-arc-2" cx="24" cy="24" r="17" transform="rotate(-40 24 24)" />
  <circle class="ha-arc ha-arc-2" cx="24" cy="24" r="17" transform="rotate(140 24 24)" />
  <circle class="ha-arc ha-arc-3" cx="24" cy="24" r="22" transform="rotate(-40 24 24)" />
  <circle class="ha-arc ha-arc-3" cx="24" cy="24" r="22" transform="rotate(140 24 24)" />
</svg>`;

  const ARCS_CSS =
    ".ha-alert-arcs{position:absolute;inset:-55%;width:210%;height:210%;overflow:visible;pointer-events:none;z-index:0}" +
    ".ha-arc{fill:none;stroke:currentColor;stroke-width:2.5;stroke-linecap:round;opacity:0}" +
    ".ha-arc-1{stroke-dasharray:9 66;animation:ha-arc-1 4s ease-in-out infinite}" +
    ".ha-arc-2{stroke-dasharray:13 94;animation:ha-arc-2 4s ease-in-out infinite}" +
    ".ha-arc-3{stroke-dasharray:16 122;animation:ha-arc-3 4s ease-in-out infinite}" +
    "@keyframes ha-arc-1{0%,8%,85%,100%{opacity:0}16%,80%{opacity:1}}" +
    "@keyframes ha-arc-2{0%,25%,85%,100%{opacity:0}33%,80%{opacity:1}}" +
    "@keyframes ha-arc-3{0%,45%,85%,100%{opacity:0}53%,80%{opacity:1}}";

  root.RundownAlertIcons = { ICONS, ARCS, ARCS_CSS };
})(globalThis);
