// EdgeDeck: runs in YouTube's page on the panel. When a video is open, reads its top comments the way the page
// itself does (YouTube's own /youtubei/v1/next, with your session) and hands them to EdgeDeck's player card.
// Nothing is sent anywhere else, and nothing is posted or liked.
(() => {
  if (window.__edgedeckFeed) return;
  window.__edgedeckFeed = true;
  const post = (m) => { try { window.webkit.messageHandlers.edgedeckSite.postMessage(JSON.stringify(m)); } catch (e) {} };
  const find = (o, key, out = [], depth = 0) => {
    if (o && typeof o === "object" && depth < 60) for (const k in o) { if (k === key) out.push(o[k]); find(o[k], key, out, depth + 1); }
    return out;
  };
  const api = (body) => fetch("/youtubei/v1/next?prettyPrint=false", { method: "POST", credentials: "same-origin",
    headers: { "content-type": "application/json" }, body: JSON.stringify({ context: window.ytcfg.get("INNERTUBE_CONTEXT"), ...body }) }).then((r) => r.json());
  const text = (r) => (r && (r.simpleText || (r.runs || []).map((x) => x.text).join(""))) || "";
  let cur = null, seq = 0;
  const ready = async () => {  // runs from the page's start: wait for YouTube's own settings
    for (let i = 0; i < 80 && !(window.ytcfg && window.ytcfg.get && window.ytcfg.get("INNERTUBE_CONTEXT")); i++) await new Promise((r) => setTimeout(r, 250));
  };
  async function load(v) {
    const n = ++seq;
    await ready();
    const watch = await api({ videoId: v });
    const title = text(find(watch, "videoPrimaryInfoRenderer")[0]?.title) || document.title.replace(/ - YouTube$/, "");
    const sec = find(watch, "itemSectionRenderer").find((s) => s.sectionIdentifier === "comment-item-section");
    let token = sec && find(sec, "continuationCommand")[0]?.token, items = [], count = "";
    for (let page = 0; token && page < 2 && items.length < 40; page++) {
      const r = await api({ continuation: token });
      if (n !== seq) return;
      if (!page) count = text(find(r, "commentsHeaderRenderer")[0]?.countText);
      for (const e of find(r, "commentEntityPayload")) {
        items.push({ a: e.author?.displayName || "", av: e.author?.avatarThumbnailUrl || "", t: e.properties?.content?.content || "",
          when: e.properties?.publishedTime || "", likes: e.toolbar?.likeCountNotliked || "", replies: e.toolbar?.replyCount || "" });
      }
      const next = find(r, "continuationItemRenderer").pop();
      token = next && find(next, "continuationCommand")[0]?.token;
    }
    if (n !== seq) return;
    post({ kind: "comments", id: v, title, count, items: items.slice(0, 60), off: !sec });
  }
  function check() {
    const p = location.pathname;
    const v = p === "/watch" ? new URLSearchParams(location.search).get("v") : p.startsWith("/shorts/") ? p.split("/")[2] : null;
    if (v === cur) return;
    cur = v;
    if (!v || !/^[A-Za-z0-9_-]{6,20}$/.test(v)) { seq++; post({ kind: "none" }); return; }
    post({ kind: "comments", id: v, title: document.title.replace(/ - YouTube$/, ""), items: [], loading: true });
    setTimeout(() => { if (cur === v) load(v).catch(() => post({ kind: "comments", id: v, items: [], error: true })); }, 1200);
  }
  window.__edgedeckResend = () => { cur = undefined; check(); };  // the site came back on the panel
  setInterval(check, 1500);
  check();
})();
