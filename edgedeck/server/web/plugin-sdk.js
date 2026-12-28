// EdgeDeck plugin SDK: include with <script src="/plugin-sdk.js"></script> in a plugin's index.html.
// The plugin runs in a sandboxed frame; edgedeck.call() asks the panel to run an action of this
// plugin's backend (backend.py: handle(action, payload, ctx)) and resolves with its result.
(() => {
  let seq = 0, shown = true, iconKey = "";
  // While the panel shows something else over this plugin (it's the main view and you're on the apps page, or a
  // website is up), its repeating timers wait: no polling for a screen nobody sees. They pick up on the next tick.
  const every = window.setInterval.bind(window);
  window.setInterval = (fn, ms, ...args) => every(() => { if (shown) typeof fn === "function" ? fn(...args) : 0; }, ms);
  const waiting = new Map();
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || !e.data) return;
    if (e.data.edgedeck === "visible") { shown = !!e.data.on; return; }
    if (e.data.edgedeck === "theme") {  // the panel's theme colours, and the key app icons open with
      iconKey = String(e.data.icons || "");
      for (const [k, v] of Object.entries(e.data.vars || {})) if (/^--[a-z0-9-]+$/.test(k)) document.documentElement.style.setProperty(k, String(v));
      return;
    }
    if (e.data.edgedeck !== "reply") return;
    const w = waiting.get(e.data.seq);
    if (!w) return;
    waiting.delete(e.data.seq);
    e.data.ok ? w.resolve(e.data.result) : w.reject(new Error(e.data.error || "failed"));
  });
  let lastPing = 0;  // touches inside the plugin count as activity for the panel's idle timer
  const active = () => { const t = Date.now(); if (t - lastPing > 2000) { lastPing = t; window.parent.postMessage({ edgedeck: "activity" }, "*"); } };
  ["pointerdown", "keydown", "wheel", "scroll"].forEach((n) => window.addEventListener(n, active, { passive: true, capture: true }));
  // A sideways swipe moves the panel's middle pages, like outside a plugin. Not when it starts on
  // something that scrolls sideways itself, a slider or a text field; a swipe from the right edge always counts.
  let sw = null;
  const sideways = (el) => {
    for (; el && el !== document.documentElement; el = el.parentElement) {
      if (el.matches?.("input, select, textarea, [data-noswipe]")) return true;
      const cs = getComputedStyle(el);
      if (cs.touchAction === "none") return true;
      if (/(auto|scroll)/.test(cs.overflowX) && el.scrollWidth > el.clientWidth + 2) return true;
    }
    return false;
  };
  window.addEventListener("pointerdown", (e) => {
    sw = { x: e.clientX, y: e.clientY, t: Date.now(), edge: e.clientX > innerWidth - 40, blocked: sideways(e.target) };
  }, { passive: true, capture: true });
  window.addEventListener("pointerup", (e) => {
    if (!sw) return;
    const dx = e.clientX - sw.x, dy = e.clientY - sw.y, s = sw;
    sw = null;
    if ((s.blocked && !s.edge) || Date.now() - s.t > 900 || Math.abs(dx) < 70 || Math.abs(dx) < Math.abs(dy) * 1.6) return;
    window.parent.postMessage({ edgedeck: "swipe", dir: dx < 0 ? "left" : "right" }, "*");
  }, { passive: true, capture: true });
  window.addEventListener("pointercancel", () => { sw = null; }, { passive: true, capture: true });
  window.parent.postMessage({ edgedeck: "hello" }, "*");
  // Shared pieces (see plugin-sdk.css): the home-screen class, filled sliders and the settings sheet.
  if (location.hash === "#home") document.documentElement.classList.add("home");  // no ‹ Back on the main view
  const fill = (r) => { const min = r.min === "" ? 0 : +r.min, max = r.max === "" ? 100 : +r.max; r.style.setProperty("--p", ((+r.value - min) / (max - min || 1)) * 100 + "%"); };
  window.addEventListener("input", (e) => { if (e.target.matches?.('input[type="range"]')) fill(e.target); }, true);
  const fillAll = () => document.querySelectorAll('input[type="range"]').forEach(fill);
  new MutationObserver(fillAll).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["value"] });
  document.addEventListener("DOMContentLoaded", fillAll);
  // <button data-sheet="id"> opens <aside class="ed-sheet" id="id">; its ✕, the dimmed part or Escape closes it
  document.addEventListener("click", (e) => {
    const open = e.target.closest?.("[data-sheet]");
    if (open) { const sh = document.getElementById(open.dataset.sheet); if (sh) { sh.hidden = false; fillAll(); } return; }
    const sh = e.target.closest?.(".ed-sheet");
    if (sh && (e.target === sh || e.target.closest("[data-close]"))) sh.hidden = true;
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".ed-sheet:not([hidden])").forEach((s) => { s.hidden = true; }); });
  window.edgedeck = {
    // An app's icon: icon("org.mozilla.firefox.desktop"), or one from the icon theme: icon("firefox")
    icon: (name) => `/api/icon/${encodeURIComponent((/\.desktop$/.test(name) ? "desktop:" : "icon:") + name)}?k=${iconKey}`,
    call(action, payload = {}) {
      return new Promise((resolve, reject) => {
        const s = ++seq;
        waiting.set(s, { resolve, reject });
        window.parent.postMessage({ edgedeck: "call", seq: s, action, payload }, "*");
        setTimeout(() => { if (waiting.delete(s)) reject(new Error("no answer")); }, 60000);
      });
    },
    close() { window.parent.postMessage({ edgedeck: "close" }, "*"); },
    // open this plugin's website over the panel (the app decides which sites a plugin may open)
    openSite(site) { window.parent.postMessage({ edgedeck: "site", site }, "*"); },
  };
})();
