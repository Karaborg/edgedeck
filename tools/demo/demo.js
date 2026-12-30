// EdgeDeck browser demo: the real panel with sample answers instead of the service.
// Built into the site by tools/demo/build.py; window.DEMO holds the recorded answers.
(() => {
  const D = window.DEMO, realFetch = window.fetch.bind(window);
  const qs = new URLSearchParams(location.search);
  const cfg = D.get["/api/config"];
  if (qs.get("theme") && typeof EDGEDECK_THEMES !== "undefined" && EDGEDECK_THEMES[qs.get("theme")]) {
    const t = EDGEDECK_THEMES[qs.get("theme")];
    Object.assign(cfg, { theme: qs.get("theme"), accent_cpu: t.cpu, accent_gpu: t.gpu });
  }
  Object.assign(cfg, { idle_home: 0, home_screen: "system" });
  // Phones and tablets: the three turning background layers are each four times the panel, about 250 MB apiece on an iPhone,
  // and iOS closes the page. Same colours, standing still and painted into the page.
  if (matchMedia("(hover: none) and (pointer: coarse)").matches) {
    const still = document.createElement("style");
    still.textContent = ".bg .aurora { animation: none; will-change: auto; }";
    document.head.appendChild(still);
  }
  window.demoIcon = (id) => D.icons[id] || "icon.svg";

  // a song that keeps playing
  const art = "data:image/svg+xml," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7c3aed"/><stop offset="1" stop-color="#14b8a6"/></linearGradient></defs><rect width="100" height="100" fill="url(#g)"/><circle cx="50" cy="50" r="22" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="3"/><circle cx="50" cy="50" r="4" fill="#fff"/></svg>');
  const song = { playing: true, start: Date.now() - 64000, pausedAt: 0, length: 214 };
  const media = () => {
    const pos = ((song.playing ? Date.now() : song.pausedAt) - song.start) / 1000 % song.length;
    return { active: true, app: "spotify", status: song.playing ? "Playing" : "Paused", title: "Night Drive",
             artist: "Sample Artist", album: "Demo Tapes", art, length: song.length, position: pos };
  };

  // one popup a little while after opening, to show how they look
  const opened = Date.now(), answered = new Set();
  const alerts = () => (Date.now() > (window.demoAlertAt || opened + 35000) && !answered.has("water")) ? [{ id: "water", plugin: "water",
    plugin_name: "Water reminder", accent: "#60a5fa", title: "Time for some water",
    text: "It's been 2 hours. Glasses today: 5 of 8.", actions: [{ id: "drank", label: "I drank" }, { id: "snooze", label: "In 15 min" }] }] : [];

  const notes = [["Firefox", "org.mozilla.firefox", "Download finished", "edgedeck-linux-x86_64.flatpak (31 MB)", 60],
                 ["Steam", "steam", "Update complete", "Your library is up to date", 240],
                 ["Discord", "com.discordapp.Discord", "Game night", "Anyone up for a match at 9?", 900],
                 ["Spotify", "com.spotify.Client", "Now playing", "Night Drive by Sample Artist", 1500]];
  let water = D.plugin["water/status"], stats = 0;

  window.demoMedia = media;  // demo-extra.js: Spotify's sample player follows the same song
  window.demoToggle = (pauseOnly) => { if (song.playing) song.pausedAt = Date.now(); else if (!pauseOnly) song.start += Date.now() - song.pausedAt; else return; song.playing = !song.playing; };
  function plugin(pid, action, p) {
    const k = `${pid}/${action}`;
    const ex = window.DEMO_EXTRA && window.DEMO_EXTRA.call(pid, action, p);
    if (ex !== undefined) return ex;
    if (pid === "leagues" && (action === "league" || action === "teams")) return D.plugin[`leagues/${action}:${p.league}`] || { table: [], matches: [], teams: [] };
    if (pid === "leagues" && action === "logo") return { data: p.url };
    if (pid === "finance" && (action === "set" || action === "add_custom")) return D.plugin["finance/quotes"];
    if (pid === "notifications") return { items: notes.map(([app, desktop, summary, body, ago], i) => ({ id: i + 1, app, desktop, pic: desktop + ".desktop", icon: "", summary, body, ago })),
                                          mode: "listening", error: null, nobody_shows: false, settings: { popups: true, muted: [], server: false } };
    if (action === "alert") { answered.add(String(p.alert)); return {}; }  // a popup was answered: don't show it again
    if (pid === "water" && water) {
      if (action === "drank") water = { ...water, glasses: (water.glasses || 0) + 1 };
      if (action === "undo") water = { ...water, glasses: Math.max(0, (water.glasses || 0) - 1) };
      return water;
    }
    if (k in D.plugin) return D.plugin[k];
    if (pid === "speedtest" && action === "start") return { started: false };
    return {};
  }

  const json = (o) => new Response(JSON.stringify(o), { headers: { "Content-Type": "application/json" } });
  window.fetch = async (url, opt = {}) => {
    const u = typeof url === "string" ? url : url.url;
    if (!u.startsWith("/api/")) return realFetch(url, opt);
    const path = u.split("?")[0];
    if (path === "/api/stats") return json(D.stats[stats++ % D.stats.length]);
    if (path === "/api/media") return json(media());
    if (path.startsWith("/api/media/")) { if (song.playing) song.pausedAt = Date.now(); else song.start += Date.now() - song.pausedAt; song.playing = !song.playing; return json({ ok: true }); }
    if (path === "/api/alerts") return json(window.DEMO_ALERTS || alerts());  // (screenshots set their own popup)
    if (path === "/api/lyrics") return json(window.DEMO_EXTRA ? window.DEMO_EXTRA.lyrics() : { none: true });  // our own sample lyrics
    if (path === "/api/chime") { const a = new Audio("sounds/chime.wav"); a.volume = 0.6; a.play().catch(() => {}); return json({ ok: true }); }
    if (path === "/api/plugins") return json(D.get["/api/plugins"]);
    if (path === "/api/macros") return json(window.DEMO_MACROS ? window.DEMO_MACROS() : []);
    if (path === "/api/config") return json(cfg);
    if (D.get[path]) return json(D.get[path]);
    const m = path.match(/^\/api\/plugin\/([^/]+)\/([^/]+)$/);
    if (m) return json({ ok: true, result: plugin(m[1], m[2], opt.body ? JSON.parse(opt.body) : {}) });
    if (path === "/api/plugin-layout") { Object.assign(cfg, JSON.parse(opt.body || "{}")); return json({ ok: true }); }
    return json({ ok: true, state: D.get["/api/state"] });  // buttons: nothing happens in a demo
  };

  // a small strip: what this is, themes, the Xeneon Edge shape, and where to get it
  addEventListener("DOMContentLoaded", () => {
    if (qs.has("bare")) return;
    const bar = document.createElement("div");
    bar.className = "demo-bar";
    const dots = Object.entries(EDGEDECK_THEMES).map(([id, t]) => `<a href="?theme=${id}${qs.has("edge") ? "&edge" : ""}" title="${t.name}" style="background:${t.cpu}" class="${cfg.theme === id ? "on" : ""}"></a>`).join("");
    bar.innerHTML = `<b>EdgeDeck</b><span>Live demo with sample data</span><span class="themes">${dots}</span>` +
      `<a class="link" href="edge.html${cfg.theme ? "?theme=" + cfg.theme : ""}" target="_top">Xeneon Edge shape</a>` +
      `<a class="link" href="./" target="_top">Fit this window</a>` +
      `<a class="get" href="https://github.com/Karaborg/edgedeck" target="_top">Get EdgeDeck ↗</a>`;
    document.body.appendChild(bar);
    const st = document.createElement("style");
    st.textContent = `.demo-bar{position:fixed;left:50%;bottom:.35rem;transform:translateX(-50%);z-index:90;display:flex;align-items:center;gap:1rem;
      padding:.35rem .5rem .35rem 1rem;border-radius:2rem;background:rgba(8,10,16,.82);border:1px solid rgba(255,255,255,.14);font-size:1.05rem;color:#eef1f6;
      backdrop-filter:blur(8px);box-shadow:0 .6rem 2rem rgba(0,0,0,.45);white-space:nowrap}
      .demo-bar span{color:rgba(238,241,246,.6)} .demo-bar .themes{display:flex;gap:.4rem}
      .demo-bar .themes a{width:1.1rem;height:1.1rem;border-radius:50%;border:2px solid transparent;display:block}
      .demo-bar .themes a.on{border-color:#fff} .demo-bar .link{color:#eef1f6;text-decoration:none;opacity:.75}
      .demo-bar .get{color:#062a24;background:var(--cpu);font-weight:700;padding:.35rem .9rem;border-radius:1.4rem;text-decoration:none}`;
    document.head.appendChild(st);
  });
})();
