// EdgeDeck: runs in Kick's page on the panel. On a live channel, reads the chat the way the page does (Kick's
// own /api/v2 with your session) every 2 seconds and hands the newest messages to EdgeDeck's player card.
// Nothing is sent anywhere else, and nothing is written in the chat.
(() => {
  if (window.__edgedeckFeed) return;
  window.__edgedeckFeed = true;
  const post = (m) => { try { window.webkit.messageHandlers.edgedeckSite.postMessage(JSON.stringify(m)); } catch (e) {} };
  const NOT_CHANNELS = /^(categories|category|browse|following|search|signup|login|settings|dashboard|terms-of-service|privacy-policy|community-guidelines|video|clips|popout)$/i;
  let slug = null, chan = null, timer = 0, lastId = "";
  async function tick() {
    if (!chan) return;
    try {
      const m = await fetch(`/api/v2/channels/${chan.id}/messages`, { credentials: "same-origin" }).then((r) => r.json());
      const msgs = (m && m.data && m.data.messages) || [];
      const items = msgs.filter((x) => x && x.type === "message").slice(0, 50).reverse().map((x) => ({
        id: String(x.id || ""), u: (x.sender && x.sender.username) || "", c: (x.sender && x.sender.identity && x.sender.identity.color) || "",
        t: x.content || "" }));
      const top = items.length ? items[items.length - 1].id : "";
      if (top !== lastId) { lastId = top; post({ kind: "chat", id: slug, title: chan.title, viewers: chan.viewers, items }); }
    } catch (e) {}
  }
  async function check() {
    const s = location.pathname.split("/")[1] || "";
    const want = /^[A-Za-z0-9_-]{2,40}$/.test(s) && !NOT_CHANNELS.test(s) && location.pathname.split("/").length <= 2 ? s.toLowerCase() : null;
    if (want === slug) return;
    slug = want; chan = null; lastId = ""; clearInterval(timer);
    if (!want) { post({ kind: "none" }); return; }
    try {
      const c = await fetch(`/api/v2/channels/${want}`, { credentials: "same-origin" }).then((r) => r.json());
      if (slug !== want) return;
      if (!c || !c.id || !c.livestream) { post({ kind: "none" }); return; }
      chan = { id: c.id, title: c.livestream.session_title || c.user?.username || want, viewers: c.livestream.viewer_count || 0 };
      tick(); timer = setInterval(tick, 2000);
    } catch (e) { post({ kind: "none" }); }
  }
  window.__edgedeckResend = () => { slug = undefined; check(); };  // the site came back on the panel
  setInterval(check, 1500);
  check();
})();
