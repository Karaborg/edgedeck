// EdgeDeck browser demo: sample answers for the plugins that need an account or a program running
// (OBS, Steam, Pi-hole, Servers, DNS leak test, Macros, Audio) and Kick's live chat.
// All made up: names, addresses, games and messages are samples, nobody's real data.
// Kick's page plays "Sintel" (Blender Foundation, CC BY 3.0) through YouTube's privacy-enhanced embed.
(() => {
  const svg = (s) => "data:image/svg+xml," + encodeURIComponent(s);
  const now = () => Date.now() / 1000;

  /* ---------- OBS: connected, a scene with a live preview drawn here ---------- */
  const obs = { current: "Gameplay", rec: { active: true, paused: false, t0: Date.now() - 754000 }, live: { active: true, t0: Date.now() - 3725000 },
    muted: { "Mic/Aux": false, "Desktop Audio": false, "Music": true, "Discord": false },
    db: { "Mic/Aux": -3.5, "Desktop Audio": -8.2, "Music": -20, "Discord": -6 }, vcam: false,
    sources: { "Gameplay": [[1, "Webcam", "v4l2_input", true], [2, "Alerts", "browser_source", true], [3, "Chat overlay", "browser_source", false], [4, "Game capture", "pipewire-screen-capture-source", true], [5, "Background", "image_source", true]],
               "Just chatting": [[1, "Webcam", "v4l2_input", true], [2, "Chat overlay", "browser_source", true], [3, "Background", "image_source", true]] } };
  const SCENES = ["Starting soon", "Gameplay", "Just chatting", "Be right back", "Ending"];
  const hms = (ms) => { const s = Math.floor(ms / 1000); return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60].map((v) => String(v).padStart(2, "0")).join(":"); };
  function obsPreview() {
    const c = document.createElement("canvas"); c.width = 640; c.height = 360;
    const x = c.getContext("2d"), t = Date.now() / 1000;
    const g = x.createLinearGradient(0, 0, 640, 360);
    const pal = { "Starting soon": ["#1e1b4b", "#7c3aed"], "Gameplay": ["#0c4a6e", "#0f766e"], "Just chatting": ["#3b0764", "#be185d"],
      "Be right back": ["#1f2937", "#475569"], "Ending": ["#431407", "#c2410c"] }[obs.current] || ["#111", "#333"];
    g.addColorStop(0, pal[0]); g.addColorStop(1, pal[1]); x.fillStyle = g; x.fillRect(0, 0, 640, 360);
    if (obs.current === "Gameplay") {  // a little landscape that moves: a road toward the horizon
      x.fillStyle = "#fbbf24"; x.beginPath(); x.arc(470, 120, 46, 0, 7); x.fill();
      x.fillStyle = "#0b2530"; x.beginPath(); x.moveTo(0, 230); for (let i = 0; i <= 640; i += 40) x.lineTo(i, 200 + 22 * Math.sin(i / 70 + t / 3)); x.lineTo(640, 360); x.lineTo(0, 360); x.fill();
      x.fillStyle = "#1e293b"; x.beginPath(); x.moveTo(280, 230); x.lineTo(360, 230); x.lineTo(560, 360); x.lineTo(80, 360); x.fill();
      x.strokeStyle = "#fde68a"; x.lineWidth = 5; for (let k = 0; k < 6; k++) { const p = ((t * 0.6 + k / 6) % 1); x.beginPath(); x.moveTo(320, 232 + p * p * 128); x.lineTo(320, 232 + Math.min(1, p + .06) ** 2 * 128); x.stroke(); }
      x.fillStyle = "rgba(0,0,0,.45)"; x.fillRect(20, 20, 150, 112); x.strokeStyle = "#5eead4"; x.lineWidth = 3; x.strokeRect(20, 20, 150, 112);
      x.fillStyle = "#cbd5e1"; x.beginPath(); x.arc(95, 66, 22, 0, 7); x.fill(); x.fillRect(62, 92, 66, 40);
    } else {
      x.fillStyle = "#fff"; x.textAlign = "center"; x.font = "700 44px Inter, 'Noto Sans', sans-serif"; x.fillText(obs.current, 320, 190);
    }
    x.fillStyle = "rgba(0,0,0,.5)"; x.fillRect(440, 316, 190, 32); x.fillStyle = "#fff"; x.font = "600 18px Inter, sans-serif"; x.textAlign = "left"; x.fillText("@sample_streamer", 452, 338);
    return c.toDataURL("image/jpeg", .82);
  }
  function obsStatus(p) {
    const r = obs.rec, l = obs.live;
    return { connected: true, running: true, ws_enabled: true, current: obs.current, scenes: SCENES,
      record: { active: r.active, paused: r.paused, time: r.active ? hms(Date.now() - r.t0) : "" },
      stream: { active: l.active, time: l.active ? hms(Date.now() - l.t0) : "", skipped: 12, total: 223000 },
      stats: { cpu: 6.4, fps: 60, render_skipped: 3, render_total: 223400 },
      audio: Object.entries(obs.muted).map(([name, muted]) => ({ name, muted, db: obs.db[name] })), vcam: obs.vcam,
      sources: (obs.sources[obs.current] || [[1, obs.current + " text", "text_ft2_source_v2", true], [2, "Background", "image_source", true]]).map(([id, name, kind, on]) => ({ id, name, kind, on })),
      preview: p && p.preview ? obsPreview() : undefined };
  }
  function obsCall(action, p) {
    if (action === "status") return obsStatus(p);
    if (action === "levels") { const t = Date.now() / 300; return { "Mic/Aux": obs.muted["Mic/Aux"] ? 0 : .35 + .3 * Math.abs(Math.sin(t)), "Desktop Audio": .5 + .25 * Math.sin(t * 1.7), "Music": 0, "Discord": .15 * Math.abs(Math.sin(t * 2.3)) }; }
    if (action === "scene") obs.current = p.name;
    if (action === "mute") obs.muted[p.name] = !obs.muted[p.name];
    if (action === "volume") { obs.db[p.name] = p.db; return { ok: true }; }
    if (action === "source") { const it = (obs.sources[p.scene] || []).find((x) => x[0] === p.id); if (it) it[3] = !!p.on; }
    if (action === "vcam_start" || action === "vcam_stop") obs.vcam = action === "vcam_start";
    if (action === "record_start") obs.rec = { active: true, paused: false, t0: Date.now() };
    if (action === "record_stop") obs.rec.active = false;
    if (action === "record_pause") obs.rec.paused = !obs.rec.paused;
    if (action === "stream_start") obs.live = { active: true, t0: Date.now() };
    if (action === "stream_stop") obs.live.active = false;
    return obsStatus({ preview: true });
  }

  /* ---------- Steam: a sample library with made-up games and covers ---------- */
  const GAMES = [["Starfall Odyssey", "#1e3a8a", "#38bdf8", 4120, 0.2], ["Iron Harvest Farm", "#365314", "#bef264", 2210, 1], ["Neon Drift", "#701a75", "#f472b6", 1530, 2],
    ["Deep Hollow", "#0f172a", "#64748b", 980, 3], ["Sky Courier", "#0c4a6e", "#7dd3fc", 760, 5], ["Pixel Kingdoms", "#7c2d12", "#fdba74", 3400, 8],
    ["Frostbound", "#164e63", "#e0f2fe", 610, 12], ["Circuit Breakers", "#422006", "#facc15", 455, 16], ["Moonlit Garden", "#312e81", "#c4b5fd", 290, 25],
    ["Tidal Racers", "#134e4a", "#5eead4", 150, 40], ["Ashen Crown", "#450a0a", "#f87171", 2890, 60], ["Little Lighthouse", "#1e293b", "#fde68a", 75, 90]];
  const gameArt = (name, a, b) => svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 900"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs>` +
    `<rect width="600" height="900" fill="url(#g)"/><circle cx="430" cy="250" r="120" fill="#fff" fill-opacity=".14"/><path d="M0 640 L180 470 L300 580 L430 430 L600 600 V900 H0z" fill="#000" fill-opacity=".28"/>` +
    `<text x="300" y="770" font-family="Inter, 'Noto Sans', sans-serif" font-size="58" font-weight="800" fill="#fff" text-anchor="middle">${name.toUpperCase()}</text></svg>`);
  const steamGames = () => GAMES.map(([name, a, b, mins, days], i) => ({ appid: 900000 + i, name, minutes: mins, last_played: Math.round(now() - days * 86400),
    playing: i === 0, updating: i === 4, progress: i === 4 ? 64 : null, has_art: true }));
  function steamCall(action, p) {
    if (action === "games") return { installed: true, games: steamGames() };
    if (action === "art") { const g = GAMES[+p.appid - 900000]; return g ? { data: gameArt(g[0], g[1], g[2]), wide: false } : { data: null }; }
    if (action === "launch") return { ok: true };
    return {};
  }

  /* ---------- Pi-hole and Servers ---------- */
  const piholeHistory = () => Array.from({ length: 48 }, (_, i) => { const total = Math.round(260 + 180 * Math.sin(i / 7) + 90 * Math.sin(i / 2.3) + 120); return { t: now() - (47 - i) * 1800, total, blocked: Math.round(total * (.16 + .06 * Math.sin(i / 5))) }; });
  function piholeCall(action) {
    if (action === "setup") return { connected: true, address: "pi.hole" };
    if (action === "overview") return { total: 48213, blocked: 9876, percent: 20.5, gravity: 178422, history: piholeHistory(),
      time: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), enabled: true,
      top_blocked: [["ads.example-tracker.net", 2104], ["metrics.sample-analytics.com", 1388], ["telemetry.demo-app.io", 902], ["pixel.placeholder-ads.com", 611], ["beacon.example.org", 377]].map(([domain, count]) => ({ domain, count })),
      top_clients: [["Desktop", "192.168.1.20", 18320], ["Phone", "192.168.1.31", 9877], ["Living room TV", "192.168.1.44", 6512], ["Laptop", "192.168.1.25", 4410]].map(([name, ip, count]) => ({ name, ip, count })) };
    return {};
  }
  const SERVERS = [{ id: "s1", name: "Home server", kind: "ssh", host: "homeserver.local", user: "admin",
      data: { uptime: 1296000, model: "Mini PC", os: "Debian 13", cpu: 7, temp: 46, load: [0.32, 0.28, 0.25], mem_used: 3.1e9, mem_total: 16e9, disk_used: 612e9, disk_total: 1e12 } },
    { id: "s2", name: "Raspberry Pi", kind: "ssh", host: "raspberrypi.local", user: "pi",
      data: { uptime: 4060800, model: "Raspberry Pi 5", os: "Raspberry Pi OS", cpu: 12, temp: 52, load: [0.41, 0.36, 0.30], mem_used: 1.4e9, mem_total: 8e9, disk_used: 21e9, disk_total: 64e9, throttled: 0 } },
    { id: "s3", name: "NAS", kind: "node_exporter", url: "http://nas.local:9100",
      data: { uptime: 7776000, os: "TrueNAS", cpu: 3, temp: 38, load: [0.12, 0.10, 0.09], mem_used: 9.8e9, mem_total: 32e9, disk_used: 10.9e12, disk_total: 12e12 } }];
  const serversCall = (action) => action === "status" ? SERVERS.map((d) => ({ ...d, state: { ok: true, t: now(), fails: 0, data: d.data } })) : { ok: true };

  /* ---------- DNS leak test: a finished test, made-up addresses ---------- */
  function dnsCall(action) {
    if (action === "status" || action === "start") return { phase: "done", leak: false, error: "", when: now() - 120, conclusion: "ok",
      ip: [{ ip: "203.0.113.24", provider: "AS64500 Example Broadband", country: "Netherlands" }],
      dns: [{ ip: "198.51.100.53", provider: "AS64500 Example Broadband", country: "Netherlands", same_provider: true },
            { ip: "198.51.100.54", provider: "AS64500 Example Broadband", country: "Netherlands", same_provider: true }] };
    return {};
  }

  /* ---------- Macros: a page of buttons ---------- */
  let macros = { pages: [{ name: "Stream", buttons: [
    { id: "m1", label: "Go live", icon: "i:rec", color: "#ef4444", steps: [{ t: "keys", keys: "ctrl+shift+f9" }] },
    { id: "m2", label: "Scene: Gameplay", icon: "i:gamepad", color: "#22c55e", steps: [{ t: "keys", keys: "ctrl+f2" }] },
    { id: "m3", label: "Mute mic", icon: "i:mic", color: "#f43f5e", steps: [{ t: "action", what: "mic" }] },
    { id: "m4", label: "Clip that", icon: "i:video", color: "#a855f7", steps: [{ t: "keys", keys: "ctrl+shift+c" }] },
    { id: "m5", label: "Discord mute", icon: "i:headphones", color: "#6366f1", steps: [{ t: "keys", keys: "ctrl+shift+m" }] },
    { id: "m6", label: "Be right back", icon: "i:coffee", color: "#f59e0b", steps: [{ t: "keys", keys: "ctrl+f4" }, { t: "text", text: "Back in 5 minutes!" }] },
    { id: "m7", label: "Screenshot", icon: "i:camera", color: "#3b82f6", steps: [{ t: "action", what: "screenshot" }] },
    { id: "m8", label: "Open dashboard", icon: "i:globe", color: "#06b6d4", steps: [{ t: "url", url: "https://example.com/dashboard" }] },
    { id: "m9", label: "Play / Pause", icon: "i:play", color: "#14b8a6", steps: [{ t: "media", what: "playpause" }] },
    { id: "m10", label: "Lock", icon: "i:lock", color: "#64748b", steps: [{ t: "action", what: "lock" }] }] },
    { name: "Work", buttons: [{ id: "w1", label: "Terminal", icon: "i:terminal", color: "#0ea5e9", steps: [{ t: "app", desktop: "org.gnome.Ptyxis.desktop", name: "Terminal" }] }] }] };
  function macrosCall(action, p) {
    if (action === "load") return { ...macros, apps: [{ desktop: "org.gnome.Ptyxis.desktop", name: "Terminal" }, { desktop: "org.mozilla.firefox.desktop", name: "Firefox" }], layout: "us", error: "" };
    if (action === "save") { macros = { pages: p.pages }; return macros; }
    if (action === "list") return macros.pages.flatMap((pg) => pg.buttons.map((b) => ({ id: b.id, label: b.label, icon: b.icon, color: b.color, page: pg.name })));
    return { ok: true };
  }

  /* ---------- Audio: sample devices ---------- */
  const audio = { sinks: [["alsa_output.hdmi", "Monitor speakers (HDMI)", 45, true], ["alsa_output.usb-headset", "Wireless headset", 70, false], ["alsa_output.analog", "Desk speakers", 60, false]],
    sources: [["alsa_input.usb-headset", "Wireless headset mic", 85, true], ["alsa_input.usb-cam", "Webcam microphone", 60, false]] };
  const audioState = () => ({
    sinks: audio.sinks.map(([name, label, volume, def], i) => ({ index: 40 + i, name, label, volume, muted: false, default: def, unplugged: false })),
    sources: audio.sources.map(([name, label, volume, def], i) => ({ index: 60 + i, name, label, volume, muted: false, default: def, unplugged: false })),
    apps: [{ index: 90, name: "Firefox", media: "Night Drive · Sample Artist", volume: 80, muted: false, sink: 40 }, { index: 91, name: "Discord", media: "", volume: 65, muted: false, sink: 41 }] });
  function audioCall(action, p) {
    const list = p.kind === "source" ? audio.sources : audio.sinks;
    if (action === "default") list.forEach((d) => { d[3] = d[0] === p.target; });
    if (action === "volume") { const d = list.find((x) => x[0] === p.target); if (d) d[2] = p.value; }
    return audioState();
  }

  /* ---------- Kick: a live stream page with its chat beside the player ---------- */
  const CHAT = [["sample_viewer", "#38bdf8", "this map looks amazing"], ["demo_user", "#a78bfa", "first time catching the stream live!"], ["placeholder42", "#f472b6", "GG"],
    ["open_movies_fan", "#4ade80", "the soundtrack is so good [emote:1:catJam]"], ["example_acct", "#facc15", "how long have you been streaming today?"],
    ["test_pattern", "#fb923c", "LUL"], ["night_owl", "#5eead4", "hello from the other side of the world"], ["sample_mod", "#f87171", "reminder: be kind in chat :)"]];
  let kickTimer = null;
  function kickSite(msg) {
    const r = msg.rect || {}, rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 10;
    const el = document.createElement("div");
    el.className = "demo-site";
    el.style.cssText = `position:fixed;left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px;z-index:40;border-radius:${msg.radius || 24}px;` +
      `background:rgb(${msg.card || "10,12,18"});border:1px solid rgba(255,255,255,.12);box-shadow:0 12px 40px rgba(0,0,0,.5);overflow:hidden;display:flex;flex-direction:column`;
    const btn = `all:unset;cursor:pointer;padding:${.33 * rem}px ${1.15 * rem}px;border-radius:999px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.1)`;
    el.innerHTML = `<div style="display:flex;gap:${.65 * rem}px;align-items:center;padding:${.65 * rem}px ${.8 * rem}px ${.5 * rem}px;font:600 ${1.08 * rem}px Inter,'Noto Sans',sans-serif;color:#eef1f6">` +
      `<button data-a="back" style="${btn}">‹  Back</button><button data-a="stop" style="${btn}">✕</button>` +
      `<span style="flex:1;text-align:center;letter-spacing:${.17 * rem}px;color:rgba(238,241,246,.55)">KICK</span><span style="width:${10 * rem}px"></span></div>` +
      `<div style="flex:1;position:relative;margin:0 ${.5 * rem}px ${.5 * rem}px;border-radius:0 0 ${1.5 * rem}px ${1.5 * rem}px;overflow:hidden;background:#0b0e11;display:flex">` +
      `<div style="flex:1;display:flex;flex-direction:column;min-width:0"><div style="position:relative;flex:1;background:#000">` +
      `<iframe style="position:absolute;inset:0;width:100%;height:100%;border:0" allow="autoplay; encrypted-media" src="https://www.youtube-nocookie.com/embed/eRsGyueVLvQ?autoplay=1&mute=1&controls=0&rel=0&playsinline=1&iv_load_policy=3" title="Sintel (Blender Foundation, CC BY 3.0)"></iframe>` +
      `<span style="position:absolute;left:${rem}px;top:${rem}px;background:#53fc18;color:#000;font:800 ${.9 * rem}px Inter,sans-serif;padding:${.15 * rem}px ${.5 * rem}px;border-radius:${.3 * rem}px">LIVE</span></div>` +
      `<div style="display:flex;align-items:center;gap:${.8 * rem}px;padding:${.7 * rem}px ${rem}px;font:600 ${1.05 * rem}px Inter,sans-serif;color:#eef1f6">` +
      `<i style="width:${2.6 * rem}px;height:${2.6 * rem}px;border-radius:50%;background:linear-gradient(135deg,#53fc18,#0ea5e9);display:block"></i>` +
      `<div><div>sample_streamer</div><div style="font-weight:400;color:rgba(238,241,246,.6);font-size:${.9 * rem}px">Open movie night: Sintel · 1,284 watching</div></div></div></div></div>`;
    el.addEventListener("click", (e) => { if (e.target.closest("button")?.dataset.a) { el.remove(); clearInterval(kickTimer); window.siteClosed && window.siteClosed(); } });
    document.body.appendChild(el);
    let n = 5;
    const feed = () => window.siteFeed && window.siteFeed("kick", { kind: "chat", id: "sample_streamer", title: "Open movie night: Sintel", viewers: 1284,
      items: Array.from({ length: n }, (_, i) => { const [u, c, t] = CHAT[i % CHAT.length]; return { id: "c" + i, u, c, t }; }) });
    setTimeout(feed, 700);
    clearInterval(kickTimer); kickTimer = setInterval(() => { n = Math.min(40, n + 1); feed(); }, 2200);
    return el;
  }
  // Discord, Blitz and Tracker.gg are their own sites (with your sign-in); the demo shows where they'd open
  function placeholderSite(msg) {
    const r = msg.rect || {}, names = { discord: "Discord", blitz: "Blitz", tracker: "Tracker.gg" };
    const el = document.createElement("div");
    el.className = "demo-site";
    el.style.cssText = `position:fixed;left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px;z-index:40;border-radius:${msg.radius || 24}px;background:rgb(${msg.card || "10,12,18"});` +
      `border:1px solid rgba(255,255,255,.12);display:grid;place-items:center;text-align:center;color:#eef1f6;font:500 1.3rem Inter,'Noto Sans',sans-serif;padding:3rem`;
    el.innerHTML = `<div><div style="font-size:2rem;font-weight:700;margin-bottom:.6rem">${names[msg.site] || msg.site}</div>` +
      `<div style="color:rgba(238,241,246,.6);max-width:40rem">In EdgeDeck, ${names[msg.site] || msg.site}'s own site opens here over the middle of the panel, with your own sign-in. The live demo can't show it.</div>` +
      `<button style="margin-top:1.4rem;font:inherit;padding:.6rem 1.4rem;border-radius:999px;border:0;background:rgba(255,255,255,.1);color:#eef1f6">‹ Back</button></div>`;
    el.querySelector("button").onclick = () => { el.remove(); window.siteClosed && window.siteClosed(); };
    document.body.appendChild(el);
    return el;
  }
  let other = null;
  const handler = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.edgedeck;
  if (handler && handler.postMessage) {
    const prev = handler.postMessage;
    handler.postMessage = (s) => {
      let m; try { m = JSON.parse(s); } catch { return prev(s); }
      if (m.type === "site" && m.site !== "youtube") { if (other) other.remove(); other = m.site === "kick" ? kickSite(m) : placeholderSite(m); return; }
      if (m.type === "site_close" && other) { other.remove(); other = null; clearInterval(kickTimer); }
      return prev(s);
    };
  }

  /* ---------- hook into the demo ---------- */
  const extra = window.DEMO_EXTRA;
  const prevCall = extra.call;
  extra.call = (pid, action, p) => {
    p = p || {};
    if (pid === "obs") return obsCall(action, p);
    if (pid === "steam") return steamCall(action, p);
    if (pid === "pihole") return piholeCall(action, p);
    if (pid === "servers") return serversCall(action, p);
    if (pid === "dnsleak") return dnsCall(action, p);
    if (pid === "macros") return macrosCall(action, p);
    if (pid === "audio") return audioCall(action, p);
    if (pid === "claude" && action === "overview" && window.DEMO_CLAUDE_ASK) {  // a permission request waiting on the panel
      const o = JSON.parse(JSON.stringify(window.DEMO.plugin["claude/overview"]));
      Object.assign(o.sessions[0], { state: "permission", ago: 5, permission: { id: "p1", tool: "Bash", what: "npm install chart.js", state: "asking" } });
      return o;
    }
    return prevCall(pid, action, p);
  };
  window.DEMO_MACROS = () => macrosCall("list");
  // two Macros buttons among the quick actions, as you can set them up in Settings
  const L = window.DEMO && window.DEMO.get["/api/layout"];
  if (L && L.actions && !L.actions.some((a) => a.id === "macro")) {
    const mac = (b) => ({ id: "macro", macro: b.id, label: b.label, icon: "macro", macro_icon: b.icon, color: b.color, hold: false });
    const keep = (id) => L.actions.find((a) => a.id === id);
    L.actions = [keep("mic"), keep("output"), keep("screenshot"), mac(macros.pages[0].buttons[0]), mac(macros.pages[0].buttons[3]), keep("lock"), keep("sleep"), keep("shutdown")]
      .filter(Boolean).map((a, i) => ({ ...a, index: i }));
  }
})();
