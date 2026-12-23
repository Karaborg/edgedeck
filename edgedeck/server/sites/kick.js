// EdgeDeck: runs in Kick's page on the panel and hands the chat to EdgeDeck's player card. Reads it the way
// the page does (Kick's own /api/v2 with your session):
//  - a live channel: the newest messages, every 2 seconds;
//  - a past broadcast (/<channel>/videos/<id>): the chat as it was at the point you're watching (chat replay),
//    following the video when you pause or skip.
// Nothing is sent anywhere else, and nothing is written in the chat.
(() => {
  if (window.__edgedeckFeed) return;
  window.__edgedeckFeed = true;
  const post = (m) => { try { window.webkit.messageHandlers.edgedeckSite.postMessage(JSON.stringify(m)); } catch (e) {} };
  const NOT_CHANNELS = /^(categories|category|browse|following|search|signup|login|settings|dashboard|terms-of-service|privacy-policy|community-guidelines|video|clips|popout)$/i;
  const get = (u) => fetch(u, { credentials: "same-origin" }).then((r) => r.json());
  const item = (x) => ({ id: String(x.id || ""), u: (x.sender && x.sender.username) || "",
    c: (x.sender && x.sender.identity && x.sender.identity.color) || "", t: x.content || "" });
  const when = (s) => Date.parse(String(s || "").replace(" ", "T").replace(/(\d)$/, "$1Z"));
  let key = null, chan = null, timer = 0, lastId = "", vod = null;

  async function live() {
    try {
      const m = await get(`/api/v2/channels/${chan.id}/messages`);
      const items = ((m && m.data && m.data.messages) || []).filter((x) => x && x.type === "message").slice(0, 50).reverse().map(item);
      const top = items.length ? items[items.length - 1].id : "";
      if (top !== lastId) { lastId = top; post({ kind: "chat", id: key, title: chan.title, viewers: chan.viewers, items }); }
    } catch (e) {}
  }

  function video() {  // the biggest video on the page: the broadcast
    let best = null, area = 0;
    for (const v of document.querySelectorAll("video")) { const r = v.getBoundingClientRect(), a = r.width * r.height; if (a > area) { area = a; best = v; } }
    return best;
  }
  async function replay() {
    const v = video();
    if (!v || !vod) return;
    const now = vod.start + v.currentTime * 1000, mine = vod;
    if (Math.abs(now - vod.at) > 30000 || now < vod.at - 3000) { vod.msgs = new Map(); vod.from = now - 30000; }  // skipped: start over
    vod.at = now;
    for (let n = 0; n < 4 && vod.from < now; n++) {  // Kick gives a few seconds of chat per call
      try {
        const m = await get(`/api/v2/channels/${chan.id}/messages?start_time=${new Date(vod.from).toISOString()}`);
        if (vod !== mine) return;
        const msgs = ((m && m.data && m.data.messages) || []).filter((x) => x && x.type === "message");
        let last = vod.from;
        for (const x of msgs) { const t = when(x.created_at); if (t >= 0) { vod.msgs.set(String(x.id), [t, item(x)]); last = Math.max(last, t); } }
        vod.from = Math.max(last, vod.from + 1000) + (msgs.length ? 0 : 4000);
      } catch (e) { break; }
    }
    for (const [id, [t]] of vod.msgs) if (t < now - 120000) vod.msgs.delete(id);  // keep it small
    const items = [...vod.msgs.values()].filter(([t]) => t <= now).sort((a, b) => a[0] - b[0]).slice(-50).map((p) => p[1]);
    const top = (items.length ? items[items.length - 1].id : "") + "|" + items.length;
    if (top !== lastId) { lastId = top; post({ kind: "chat", replay: true, id: key, title: chan.title, items }); }
  }

  async function check() {
    const p = location.pathname.split("/").filter(Boolean), s = p[0] || "";
    const isChan = /^[A-Za-z0-9_-]{2,40}$/.test(s) && !NOT_CHANNELS.test(s);
    const uuid = isChan && p[1] === "videos" && /^[0-9a-f-]{36}$/i.test(p[2] || "") ? p[2].toLowerCase() : null;
    const want = isChan && (p.length === 1 || uuid) ? s.toLowerCase() + (uuid ? "/" + uuid : "") : null;
    if (want === key) return;
    key = want; chan = null; vod = null; lastId = ""; clearInterval(timer);
    if (!want) { post({ kind: "none" }); return; }
    try {
      const slug = want.split("/")[0], c = await get(`/api/v2/channels/${slug}`);
      if (key !== want) return;
      if (!c || !c.id) { post({ kind: "none" }); return; }
      if (uuid) {
        const list = await get(`/api/v2/channels/${slug}/videos`);
        if (key !== want) return;
        const b = (Array.isArray(list) ? list : []).find((x) => x && x.video && String(x.video.uuid).toLowerCase() === uuid);
        const start = b && when(b.start_time);
        if (!b || !(start > 0)) { post({ kind: "none" }); return; }
        chan = { id: c.id, title: b.session_title || slug };
        vod = { start, at: -1e15, from: 0, msgs: new Map() };
        replay(); timer = setInterval(replay, 2000);
      } else {
        if (!c.livestream) { post({ kind: "none" }); return; }
        chan = { id: c.id, title: c.livestream.session_title || (c.user && c.user.username) || slug, viewers: c.livestream.viewer_count || 0 };
        live(); timer = setInterval(live, 2000);
      }
    } catch (e) { post({ kind: "none" }); }
  }
  window.__edgedeckResend = () => { key = undefined; check(); };  // the site came back on the panel
  setInterval(check, 1500);
  check();
})();
