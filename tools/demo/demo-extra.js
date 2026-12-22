// EdgeDeck browser demo: sample answers for the newer plugins (Spotify, Lighting, Cooling, YouTube).
// All made up: song names, playlists, lyrics, comments and devices are samples, nobody's real data.
// The YouTube page plays "Big Buck Bunny" (Blender Foundation, CC BY 3.0) through YouTube's privacy-enhanced embed.
(() => {
  const svg = (s) => "data:image/svg+xml," + encodeURIComponent(s);
  const cover = (a, b, shape) => svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">` +
    `<stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs><rect width="100" height="100" fill="url(#g)"/>${shape}</svg>`);
  const RINGS = `<circle cx="50" cy="50" r="22" fill="none" stroke="#fff" stroke-opacity=".7" stroke-width="3"/><circle cx="50" cy="50" r="4" fill="#fff"/>`;
  const WAVE = `<path d="M10 60 Q30 30 50 60 T90 60" fill="none" stroke="#fff" stroke-opacity=".75" stroke-width="5"/>`;
  const SUN = `<circle cx="50" cy="58" r="20" fill="#fff" fill-opacity=".8"/><rect y="62" width="100" height="38" fill="#000" fill-opacity=".25"/>`;
  const GRID = `<path d="M20 20h60v60H20zM20 50h60M50 20v60" fill="none" stroke="#fff" stroke-opacity=".6" stroke-width="3"/>`;
  const MIC = `<rect x="40" y="22" width="20" height="36" rx="10" fill="#fff" fill-opacity=".8"/><path d="M30 50a20 20 0 0 0 40 0M50 70v10" stroke="#fff" stroke-width="4" fill="none"/>`;
  const STAR = `<path d="M50 20l8 20 22 2-17 14 6 22-19-12-19 12 6-22-17-14 22-2z" fill="#fff" fill-opacity=".8"/>`;

  /* ---------- Spotify ---------- */
  const NOW = cover("#7c3aed", "#14b8a6", RINGS);
  const lists = [["Late Night Coding", "Sample DJ", "#1e3a8a", "#22d3ee", WAVE], ["Morning Run", "You", "#f97316", "#facc15", SUN],
    ["Lo-fi Focus", "You", "#334155", "#a78bfa", RINGS], ["Weekend Mix", "Sample DJ", "#be185d", "#f472b6", STAR],
    ["Synthwave Drive", "You", "#4c1d95", "#f43f5e", GRID], ["Acoustic Evenings", "Sample DJ", "#14532d", "#86efac", WAVE],
    ["Deep Work", "You", "#0f172a", "#38bdf8", GRID], ["Throwbacks", "Sample DJ", "#7c2d12", "#fb923c", STAR]];
  const shows = [["The Sample Show", "Demo Studio", "#0e7490", "#67e8f9", MIC], ["Tech Talk Weekly", "Sample Media", "#3f3f46", "#a3e635", MIC],
    ["Stories at Night", "Demo Studio", "#312e81", "#c4b5fd", MIC]];
  const albums = [["Demo Tapes", "Sample Artist", "#7c3aed", "#14b8a6", RINGS], ["Neon Coast", "The Placeholders", "#9d174d", "#38bdf8", SUN],
    ["Quiet Rooms", "Example Trio", "#44403c", "#e7e5e4", WAVE]];
  const tile = (kind) => ([name, sub, a, b, s], i) => ({ kind, id: kind[0] + i, uri: `spotify:${kind}:${kind[0]}${i}`, name, sub, art: cover(a, b, s) });
  const SONGS = ["Night Drive", "City Lights", "Paper Planes", "Slow Motion", "After Hours", "Blue Hour", "Open Road", "Static Dreams",
    "Low Tide", "Golden Hour", "Afterglow", "Northbound"];
  const track = (name, i, art) => ({ uri: "spotify:track:t" + i, name, sub: i % 3 ? "Sample Artist" : "The Placeholders", ms: 160000 + (i * 23000) % 90000, art, n: i + 1 });
  const sp = { playing: true, start: Date.now() - 64000, shuffle: false, repeat: "off", vol: 62 };
  const player = () => {
    const m = window.demoMedia ? window.demoMedia() : null;
    return { active: true, playing: m ? m.status === "Playing" : true, progress: Math.round((m ? m.position : 64) * 1000), duration: 214000,
      shuffle: sp.shuffle, repeat: sp.repeat, device: { id: "pc", name: "This computer", volume: sp.vol, can_volume: true },
      title: "Night Drive", artist: "Sample Artist", album: "Demo Tapes", art: NOW, uri: "spotify:track:t0", kind: "track" };
  };
  function spotify(action, p) {
    if (action === "status") return { client_id: true, signed_in: true, redirect: "http://127.0.0.1:47823/callback", waiting: false, error: "", player: player() };
    if (action === "library") {
      if (p.kind === "playlists") return { tiles: lists.map(tile("playlist")), next: null };
      if (p.kind === "shows") return { tiles: shows.map(tile("show")), next: null };
      if (p.kind === "albums") return { tiles: albums.map(tile("album")), next: null };
      return { tracks: SONGS.map((s, i) => track(s, i, lists[i % lists.length] && cover(lists[i % 8][2], lists[i % 8][3], lists[i % 8][4]))), next: null };
    }
    if (action === "items") {
      const src = p.kind === "show" ? shows : p.kind === "album" ? albums : lists;
      const it = src[+String(p.id).slice(1)] || src[0], art = cover(it[2], it[3], it[4]);
      if (p.kind === "show") return { title: it[0], sub: it[1], uri: "spotify:show:" + p.id, art,
        tracks: ["A quiet start", "Ten small habits", "Questions from listeners", "Behind the microphone"].map((n, i) => ({ uri: "spotify:episode:e" + i, name: n, sub: `${12 - i * 3} Dec`, ms: 1800000 + i * 300000, art })) };
      return { title: it[0], sub: it[1], uri: `spotify:${p.kind}:${p.id}`, art, tracks: SONGS.slice(0, 9).map((s, i) => track(s, i, art)) };
    }
    if (action === "queue") return { now: track("Night Drive", 0, NOW), tracks: SONGS.slice(1, 6).map((s, i) => track(s, i + 1, NOW)) };
    if (action === "search") return { tracks: SONGS.filter((s) => s.toLowerCase().includes(String(p.q || "").toLowerCase().trim())).slice(0, 6).map((s, i) => track(s, i, NOW)),
      tiles: lists.slice(0, 4).map(tile("playlist")) };
    if (action === "devices") return { devices: [{ id: "pc", name: "This computer", type: "Computer", active: true }, { id: "ph", name: "Phone", type: "Smartphone", active: false }] };
    if (action === "control") {
      if (p.cmd === "shuffle") sp.shuffle = !!p.value;
      if (p.cmd === "repeat") sp.repeat = p.value;
      if (p.cmd === "volume") sp.vol = p.value;
      if (p.cmd === "toggle" || p.cmd === "pause") window.demoToggle && window.demoToggle(p.cmd === "pause");
      return { player: player() };
    }
    if (action === "play") return { player: player() };
    if (action === "enqueue" || action === "launch") return action === "launch" ? spotify("devices", p) : { ok: true };
    return {};
  }
  // our own sample lyrics, in time with the demo song
  const LYRICS = ["Streetlights paint the window", "The radio hums low", "We follow every turning", "Wherever the night roads go", "",
    "Hold the wheel, hold the moment", "Let the city fall behind", "Every mile a little lighter", "Every song a little kind", "",
    "Night drive, night drive", "Out where the quiet starts", "Night drive, night drive", "Just the engine and our hearts", "",
    "Morning waits beyond the hills", "But we're not there yet", "One more chorus, one more mile", "One we won't forget"];
  const lyrics = () => ({ title: "Night Drive", artist: "Sample Artist", synced: LYRICS.map((l, i) => [8 + i * 6, l]), plain: LYRICS.join("\n") });

  /* ---------- Lighting ---------- */
  const mode = (name, color = true, speed = false, bright = false) => ({ name, color, speed, bright, saves: false });
  const RAM_MODES = ["Direct", "Static", "Color Shift", "Color Pulse", "Rainbow Wave", "Color Wave", "Rain", "Off"].map((n, i) => ({ ...mode(n, !/rainbow|off/i.test(n), i > 1, i > 1), i }));
  const MB_MODES = ["Off", "Static", "Breathing", "Spectrum Cycle", "Rainbow"].map((n, i) => ({ ...mode(n, /static|breath/i.test(n), i > 1, true), i }));
  const devs = [
    { name: "DDR5 RAM 1", kind: "RAM", vendor: "Sample", modes: RAM_MODES, active: 6, preview: ["#ff2a6d", "#05d9e8"], slots: ["#ff2a6d", "#05d9e8"] },
    { name: "DDR5 RAM 2", kind: "RAM", vendor: "Sample", modes: RAM_MODES, active: 6, preview: ["#ff2a6d", "#05d9e8"], slots: ["#ff2a6d", "#05d9e8"] },
    { name: "Motherboard", kind: "Motherboard", vendor: "Sample", modes: MB_MODES, active: 1, preview: ["#b03dff"], slots: [] },
    { name: "Gaming mouse", kind: "Mouse", vendor: "Sample", modes: MB_MODES, active: 3, preview: ["#1aa3ff", "#3cff5a", "#ffd21a"], slots: [] },
  ].map((d, i) => ({ ...d, i, zones: [], leds: 8, colors: d.preview, speed: 50, bright: 100, effect: d.modes[d.active].name }));
  function lighting(action, p) {
    if (action === "set" || action === "off") {
      for (const i of action === "off" ? devs.map((d) => d.i) : p.devices || []) {
        const d = devs[i];
        if (!d) continue;
        if (action === "off") { d.active = d.modes.findIndex((m) => m.name === "Off"); if (d.active < 0) d.active = 0; d.preview = ["#000000"]; }
        if (p.mode != null && d.modes[p.mode]) d.active = p.mode;
        if (p.color) {
          if (d.slots.length > 1 && p.slot != null) { d.slots[p.slot] = p.color; d.preview = d.slots.slice(); }
          else if (/static|direct|breath|color|rain/i.test(d.modes[d.active].name)) { d.preview = [p.color]; if (d.slots.length > 1) d.slots = [p.color, d.slots[1]]; }
          else { d.active = d.modes.findIndex((m) => m.name === "Static"); d.preview = [p.color]; }
        }
        if (p.mode != null && /off/i.test(d.modes[d.active].name)) d.preview = ["#000000"];
        else if (p.mode != null && d.preview[0] === "#000000") d.preview = ["#b03dff"];
        d.effect = d.modes[d.active].name;
        d.slots = d.kind === "RAM" && /shift|pulse|wave|rain/i.test(d.effect) && !/rainbow/i.test(d.effect) ? (d.slots.length > 1 ? d.slots : [d.preview[0], "#05d9e8"]) : [];
      }
    }
    return { online: true, devices: devs.map((d) => ({ ...d, colors: d.preview })), profiles: ["Default", "Movie night"], note: "" };
  }

  /* ---------- Cooling ---------- */
  const t0 = Date.now();
  const wob = (base, amp, period) => base + amp * Math.sin((Date.now() - t0) / period);
  const scr = { show: "gauge", brightness: 80, turn: 0 };
  function temps() { return { cpu: wob(52, 5, 4100), gpu: wob(46, 4, 5300), liquid: wob(31.4, .4, 9000), cpuL: wob(24, 14, 2600), gpuL: wob(38, 20, 3300) }; }
  function cooling(action, p) {
    const t = temps();
    if (action === "screen") { if (p.show) scr.show = p.show; if (p.brightness != null) scr.brightness = p.brightness; if (p.turn != null) scr.turn = p.turn;
      if (p.url || p.picture) return { ...cooling("state"), job: { state: "error", msg: "Sending pictures needs the real cooler, not the demo." } }; }
    if (action === "preview") return { show: scr.show, img: scr.show === "gauge" ? dialImage(t) : null };
    if (action === "set") return cooling("state");
    return {
      sensors: [{ group: "CPU", name: "CPU", kind: "temp", value: t.cpu, unit: "°C" },
        { group: "AIO cooler", name: "Coolant temp", kind: "temp", value: t.liquid, unit: "°C" },
        { group: "AIO cooler", name: "Pump speed", kind: "fan", value: wob(2230, 8, 3000), unit: "rpm" },
        { group: "AIO cooler", name: "Fan speed", kind: "fan", value: wob(710, 20, 4000), unit: "rpm" },
        { group: "RAM", name: "RAM stick 1", kind: "temp", value: wob(38.5, .3, 7000), unit: "°C" },
        { group: "RAM", name: "RAM stick 2", kind: "temp", value: wob(36.8, .3, 7000), unit: "°C" },
        { group: "Drives", name: "Drive 1", kind: "temp", value: 41.9, unit: "°C" }],
      liquidctl: true, dial: true, coolers: [{ match: "AIO cooler", name: "AIO cooler (sample)", pump: true, fan: true, lcd: true }],
      choices: { "AIO cooler": { profile: "balanced" } }, screens: { "AIO cooler": { ...scr } }, job: { state: "", msg: "" },
      preview_v: { "AIO cooler": scr.show + ":" + Math.floor(Date.now() / 1500) },
      profiles: [{ id: "silent", name: "Silent" }, { id: "balanced", name: "Balanced" }, { id: "performance", name: "Performance" }],
      fixed_min: { pump: 50, fan: 20 } };
  }
  // the CPU + GPU dial, drawn like the real one (lcd_helper.py) but in the browser
  function dialImage(t) {
    const c = document.createElement("canvas"); c.width = c.height = 240;
    const x = c.getContext("2d"), cx = 120;
    x.fillStyle = "#000"; x.fillRect(0, 0, 240, 240); x.lineCap = "butt";
    const arc = (r, w, a0, a1, col) => { x.beginPath(); x.strokeStyle = col; x.lineWidth = w; x.arc(cx, cx, r, a0 * Math.PI / 180, a1 * Math.PI / 180); x.stroke(); };
    const col = (v, base) => v >= 85 ? "#f87171" : v >= 72 ? "#fb923c" : base;
    for (const [v, load, left, base] of [[t.cpu, t.cpuL, true, "#5eead4"], [t.gpu, t.gpuL, false, "#a78bfa"]]) {
      const [lo, hi] = left ? [94, 266] : [-86, 86];
      arc(107, 13, lo, hi, "#26283a"); arc(94, 4, lo, hi, "#1a1c24");
      const s = (hi - lo) * v / 100, sl = (hi - lo) * load / 100;
      if (left) { arc(107, 13, lo, lo + s, col(v, base)); arc(94, 4, lo, lo + sl, base + "bb"); }
      else { arc(107, 13, hi - s, hi, col(v, base)); arc(94, 4, hi - sl, hi, base + "bb"); }
      const px = left ? cx - 52 : cx + 52;
      x.textAlign = "center"; x.textBaseline = "middle";
      x.fillStyle = base; x.font = "700 17px Inter, 'Noto Sans', sans-serif"; x.fillText(left ? "CPU" : "GPU", px, cx - 46);
      x.fillStyle = "#f0f3fa"; x.font = "700 62px Inter, 'Noto Sans', sans-serif"; x.fillText(Math.round(v), px, cx + 4);
      x.fillStyle = "#969cac"; x.font = "700 14px Inter, 'Noto Sans', sans-serif"; x.fillText(`°C · ${Math.round(load)}%`, px, cx + 40);
    }
    x.strokeStyle = "#323642"; x.lineWidth = 2; x.beginPath(); x.moveTo(cx, cx - 58); x.lineTo(cx, cx + 40); x.stroke();
    x.fillStyle = "#78beff"; x.font = "700 15px Inter, 'Noto Sans', sans-serif"; x.fillText(`LIQUID ${t.liquid.toFixed(1)}°`, cx, cx + 74);
    return c.toDataURL("image/png");
  }

  /* ---------- YouTube: a real video over the panel, with sample comments beside the player ---------- */
  const VIDEO = "aqz-KE-bpKQ";  // Big Buck Bunny, Blender Foundation (CC BY 3.0)
  const COMMENTS = [["@sample_viewer", "The animation still holds up so well after all these years.", "2 years ago", "1.2K", "34"],
    ["@demo.user", "Watching this on a tiny touch screen next to my keyboard is oddly satisfying.", "1 month ago", "86", "3"],
    ["@open_movies_fan", "Open movies like this are such a gift. Thanks, Blender!", "5 months ago", "640", "12"],
    ["@placeholder_42", "The butterfly scene gets me every time.", "3 weeks ago", "210", "7"],
    ["@example.account", "Came for the bunny, stayed for the soundtrack.", "1 year ago", "455", "9"],
    ["@test_pattern", "Who else is here from a rendering tutorial?", "8 months ago", "98", "21"]];
  const avatar = (i) => svg(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="hsl(${i * 57 % 360} 55% 45%)"/></svg>`);
  let site = null;
  function openSite(msg) {
    closeSite(true);
    const r = msg.rect || {};
    site = document.createElement("div");
    site.className = "demo-site";
    site.style.cssText = `position:fixed;left:${r.x}px;top:${r.y}px;width:${r.w}px;height:${r.h}px;z-index:40;border-radius:${msg.radius || 24}px;` +
      `background:rgb(${msg.card || "10,12,18"});border:1px solid rgba(255,255,255,.12);box-shadow:0 12px 40px rgba(0,0,0,.5);overflow:hidden;display:flex;flex-direction:column`;
    // sized by the panel's own rem, like the app's bar; YouTube's player drawn larger and scaled down, so its
    // controls keep their proportions on a small window
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 10;
    const k = Math.min(1, (r.w - 1 * rem) / 1100), btn = `all:unset;cursor:pointer;padding:${.33 * rem}px ${1.15 * rem}px;border-radius:999px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.1)`;
    site.innerHTML = `<div style="display:flex;gap:${.65 * rem}px;align-items:center;padding:${.65 * rem}px ${.8 * rem}px ${.5 * rem}px;font:600 ${1.08 * rem}px Inter,'Noto Sans',sans-serif;color:#eef1f6">` +
      `<button data-a="back" style="${btn}">‹  Back</button><button data-a="stop" style="${btn}">✕</button>` +
      `<span style="flex:1;text-align:center;letter-spacing:${.17 * rem}px;color:rgba(238,241,246,.55)">YOUTUBE</span><span style="width:${10 * rem}px"></span></div>` +
      `<div class="yt" style="flex:1;position:relative;margin:0 ${.5 * rem}px ${.5 * rem}px;border-radius:0 0 ${1.5 * rem}px ${1.5 * rem}px;overflow:hidden;background:#000">` +
      `<iframe style="position:absolute;left:0;top:0;border:0;width:${100 / k}%;height:${100 / k}%;transform:scale(${k});transform-origin:0 0" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen ` +
      `src="https://www.youtube-nocookie.com/embed/${VIDEO}?autoplay=1&mute=1&rel=0&playsinline=1&hl=en&iv_load_policy=3&enablejsapi=1${window.DEMO_YT_START ? "&start=" + window.DEMO_YT_START : ""}" title="Big Buck Bunny"></iframe></div>`;
    site.addEventListener("click", (e) => { const a = e.target.closest("button")?.dataset.a; if (a) { closeSite(); window.siteClosed && window.siteClosed(); } });
    document.body.appendChild(site);
    setTimeout(() => window.siteFeed && window.siteFeed("youtube", { kind: "comments", id: VIDEO, title: "Big Buck Bunny · Blender Foundation (CC BY)",
      count: "6 comments", items: COMMENTS.map(([a, t, when, likes, replies], i) => ({ a, av: avatar(i), t, when, likes, replies })) }), 900);
  }
  function closeSite() { if (site) { site.remove(); site = null; } }
  window.webkit = window.webkit || { messageHandlers: { edgedeck: { postMessage: (s) => {
    let m; try { m = JSON.parse(s); } catch { return; }
    if (m.type === "site" && m.site === "youtube") openSite(m);
    else if (m.type === "site_close") closeSite();
  } } } };
  // avatars here are data: URLs; let the panel's https-only check accept them in the demo
  window.DEMO_OK_URL = (u) => /^data:image\/svg\+xml,/.test(u || "");

  const MANIFESTS = [
    ["spotify", "Spotify", "Your Spotify on the panel: playlists, podcasts, albums, liked songs, search, the queue and devices.", ["network", "accounts"]],
    ["youtube", "YouTube", "YouTube itself over the middle of the panel, with the video's comments beside the player.", ["network", "accounts"]],
    ["lighting", "Lighting", "RGB on your motherboard, RAM, cooler and more: colours, effects and profiles, through OpenRGB.", ["hardware", "apps"]],
    ["cooling", "Cooling", "Temperatures, pump and fan speeds, cooler curves, and a CPU + GPU dial on an AIO cooler's screen.", ["hardware"]],
  ].map(([id, name, description, perms]) => ({ id, name, description, version: "1.0", icon: "icon.svg", permissions: perms.map((p) => ({ id: p, text: p })),
    default_on: false, icon_desktop: null, enabled: true }));
  window.DEMO_EXTRA = {
    plugins: MANIFESTS,
    lyrics,
    call(pid, action, p) {
      if (pid === "spotify") return spotify(action, p || {});
      if (pid === "lighting") return lighting(action, p || {});
      if (pid === "cooling") return cooling(action, p || {});
      return undefined;
    },
  };
})();
