// EdgeDeck plugin SDK: include with <script src="/plugin-sdk.js"></script> in a plugin's index.html.
// The plugin runs in a sandboxed frame; edgedeck.call() asks the panel to run an action of this
// plugin's backend (backend.py: handle(action, payload, ctx)) and resolves with its result.
(() => {
  let seq = 0;
  const waiting = new Map();
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || !e.data || e.data.edgedeck !== "reply") return;
    const w = waiting.get(e.data.seq);
    if (!w) return;
    waiting.delete(e.data.seq);
    e.data.ok ? w.resolve(e.data.result) : w.reject(new Error(e.data.error || "failed"));
  });
  let lastPing = 0;  // touches inside the plugin count as activity for the panel's idle timer
  const active = () => { const t = Date.now(); if (t - lastPing > 2000) { lastPing = t; window.parent.postMessage({ edgedeck: "activity" }, "*"); } };
  ["pointerdown", "keydown", "wheel", "scroll"].forEach((n) => window.addEventListener(n, active, { passive: true, capture: true }));
  window.edgedeck = {
    call(action, payload = {}) {
      return new Promise((resolve, reject) => {
        const s = ++seq;
        waiting.set(s, { resolve, reject });
        window.parent.postMessage({ edgedeck: "call", seq: s, action, payload }, "*");
        setTimeout(() => { if (waiting.delete(s)) reject(new Error("no answer")); }, 60000);
      });
    },
    close() { window.parent.postMessage({ edgedeck: "close" }, "*"); },
  };
})();
