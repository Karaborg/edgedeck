"use strict";

const $ = (id) => document.getElementById(id);
let CFG = { locale: "", hour12: false, units: "metric", weather: {} };
// Per-launch token from the EdgeDeck app (in the URL fragment, never sent over the network)
const TOKEN = new URLSearchParams(location.hash.slice(1)).get("token") || sessionStorage.getItem("edgedeck-token") || "";
sessionStorage.setItem("edgedeck-token", TOKEN);
// Reads that return your own data (config, notifications, media…) need the token too: add it to every
// request to the service, so other programs and other accounts on this computer can't read them.
{ const f = window.fetch.bind(window);
  window.fetch = (url, opt = {}) => typeof url === "string" && url.startsWith("/api/")
    ? f(url, { ...opt, headers: { "X-EdgeDeck-Token": TOKEN, ...(opt.headers || {}) } }) : f(url, opt); }

// Pictures that don't load: hidden, replaced (data-else) or removed. Here instead of in onerror="", which the page's policy blocks.
document.addEventListener("error", (e) => {
  const im = e.target;
  if (!(im instanceof HTMLImageElement) || !im.dataset.miss) return;
  const next = im.dataset.else;
  if (next) { delete im.dataset.else; im.src = next; } else if (im.dataset.miss === "remove") im.remove(); else im.style.visibility = "hidden";
}, true);
// <img> can't send the token: pictures open with a key in their address (see picture_key in server.py)
let PICS = {};
const loadPics = async () => { try { PICS = await fetch("/api/pictures").then((r) => r.json()); } catch {} };
const iconUrl = (id) => `/api/icon/${encodeURIComponent(id)}?k=${PICS.icon}`;
const wallpaperUrl = (id, rel) => `/api/wallpaper/${PICS.wallpaper}/${encodeURIComponent(id)}/${rel.split("/").map(encodeURIComponent).join("/")}`;

const post = (url, body) => fetch(url, { method: "POST", headers: { "X-EdgeDeck-Token": TOKEN, "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body) }).then((r) => r.json());
const okLocale = (l) => { try { return l && Intl.getCanonicalLocales(l)[0]; } catch { return ""; } };  // the system's language can be "C", which isn't one
const LOCALE = () => okLocale(CFG.locale) || okLocale(navigator.language) || "en-GB";

/* ───────── helpers ───────── */
const GB = 1024 ** 3;
const fmtGB = (b) => (b / GB).toFixed(b / GB >= 100 ? 0 : 1);
function fmtRate(bps) {
  const u = ["B/s", "KB/s", "MB/s", "GB/s"];
  let i = 0;
  while (bps >= 1000 && i < u.length - 1) { bps /= 1024; i++; }
  return `${bps.toFixed(bps < 10 && i > 0 ? 1 : 0)} ${u[i]}`;
}
function fmtTime(s) {
  if (!isFinite(s) || s < 0) s = 0;
  s = Math.floor(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}
function fmtUptime(s) {
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m`;
}
function tempColor(t, warn = 70, hot = 85) {
  if (t == null) return "";
  return t >= hot ? "var(--hot)" : t >= warn ? "var(--warn)" : "var(--text)";
}
const put = (e, v) => { v = v == null ? "" : String(v); if (e && e.textContent !== v) e.textContent = v; };  // writing the same text still costs a layout
const set = (id, v) => put($(id), v);

/* ───────── clock ───────── */
function tickClock() {
  const now = new Date();
  const hm = now.toLocaleTimeString(LOCALE(), { hour: "2-digit", minute: "2-digit", hour12: CFG.hour12 });
  set("hm", hm.replace(/\s?[AP]M/i, ""));
  set("sec", String(now.getSeconds()).padStart(2, "0"));
  set("date", now.toLocaleDateString(LOCALE(), { weekday: "long", day: "numeric", month: "long" }));
}

/* ───────── rings + sparklines ───────── */
const CIRC = 2 * Math.PI * 52;
function setRing(el, pct) {
  pct = Math.max(0, Math.min(100, pct || 0));
  el.querySelector(".arc").style.strokeDashoffset = CIRC * (1 - pct / 100);
  put(el.querySelector(".val"), Math.round(pct));
}

class Spark {
  constructor(canvas, color, len = 90) {
    this.c = canvas; this.ctx = canvas.getContext("2d"); this.color = color;
    this.data = new Array(len).fill(null);
  }
  push(v) { this.add(v); this.draw(); }
  add(v) { this.data.push(v); this.data.shift(); }  // keep the history while it's off screen, without drawing
  draw() {
    const { c, ctx } = this;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    // grid line
    ctx.strokeStyle = "rgba(255,255,255,0.05)"; ctx.lineWidth = 1;
    for (const f of [0.5]) { ctx.beginPath(); ctx.moveTo(0, h * f + .5); ctx.lineTo(w, h * f + .5); ctx.stroke(); }
    const n = this.data.length, step = w / (n - 1), pad = 3;
    const pts = [];
    this.data.forEach((v, i) => { if (v != null) pts.push([i * step, pad + (h - 2 * pad) * (1 - v / 100)]); });
    if (pts.length < 2) return;
    const path = new Path2D();
    path.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) {
      const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], mx = (x0 + x1) / 2;
      path.bezierCurveTo(mx, y0, mx, y1, x1, y1);
    }
    const fill = new Path2D(path);
    fill.lineTo(pts[pts.length - 1][0], h); fill.lineTo(pts[0][0], h); fill.closePath();
    const g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, this.color + "55"); g.addColorStop(1, this.color + "00");
    ctx.fillStyle = g; ctx.fill(fill);
    ctx.strokeStyle = this.color; ctx.lineWidth = 2; ctx.lineJoin = "round"; ctx.stroke(path);
    const [lx, ly] = pts[pts.length - 1];
    ctx.fillStyle = this.color; ctx.beginPath(); ctx.arc(lx - 2, ly, 3, 0, Math.PI * 2); ctx.fill();
  }
}

let cpuSpark, gpuSpark, ramSpark, lastStats = null;

/* ───────── system ───────── */
// Is the system monitor on screen? (the main view, or opened from the apps page) If not, the service skips the
// costly readings and the page skips drawing it; the battery card on the right still gets its devices.
const systemShown = () => !siteOpen && (homeId ? !$("sys-slot").hidden : cPage === 0);
async function pollStats() {
  try {
    const shown = systemShown();
    const r = await fetch(shown ? "/api/stats" : "/api/stats?lite", { cache: "no-store" });
    const d = await r.json();
    $("offline").classList.remove("show");
    if (!d.cpu) return;
    lastStats = d;
    if (shown) renderStats(d);
    else {
      if (d.devices) renderDevices(d.devices);
      if (cpuSpark) { cpuSpark.add(d.cpu.usage); ramSpark.add(d.mem.total ? (d.mem.used / d.mem.total) * 100 : null); gpuSpark.add(null); }
    }
  } catch {
    $("offline").classList.add("show");
  }
}

function renderStats(d) {
  const { cpu, gpu, mem, net, sensors: s, disks } = d;

  // CPU
  setRing($("cpu"), cpu.usage);
  set("cpu-name", cpu.name.replace(/\b(\d+)-Core Processor\b/, "").replace(/AMD |Intel\(R\) |Core\(TM\) /g, "").trim());
  set("cpu-temp", s.cpu_temp != null ? `${Math.round(s.cpu_temp)}°C` : "—");
  $("cpu-temp").style.color = tempColor(s.cpu_temp, 75, 88);
  set("cpu-power", s.cpu_power != null ? `${Math.round(s.cpu_power)} W` : "—");
  set("cpu-freq", cpu.freq_max ? `${(cpu.freq_max / 1000).toFixed(2)} GHz` : "—");
  cpuSpark.push(cpu.usage);

  const coresEl = $("cores");
  if (coresEl.children.length !== cpu.cores.length) {
    coresEl.innerHTML = cpu.cores.map(() => "<i></i>").join("");
  }
  cpu.cores.forEach((v, i) => coresEl.children[i].style.setProperty("--h", `${Math.max(3, v)}%`));

  // GPU
  if (gpu && gpu.name) {
    setRing($("gpu"), gpu.util);
    if (gpu.util == null) $("gpu").querySelector(".val").textContent = "–";  // Intel: busy % needs root
    set("gpu-name", gpu.name);
    set("gpu-temp", gpu.temp != null ? `${Math.round(gpu.temp)}°C` : "—");
    $("gpu-temp").style.color = tempColor(gpu.temp, 75, 85);
    set("gpu-power", gpu.power != null ? `${Math.round(gpu.power)} W` : "—");
    set("gpu-clock", gpu.clock != null ? `${Math.round(gpu.clock)} MHz` : "—");
    if (gpu.mem_total) {
      $("vram-bar").style.width = `${(gpu.mem_used / gpu.mem_total) * 100}%`;
      set("vram-txt", `${fmtGB(gpu.mem_used)} / ${fmtGB(gpu.mem_total)} GB`);
    } else set("vram-txt", "shared memory");
    if (gpu.util != null) gpuSpark.push(gpu.util);
  } else set("gpu-name", "No GPU data");

  // RAM
  const ramPct = (mem.used / mem.total) * 100;
  setRing($("ram"), ramPct);
  // the system sees a little less than what's installed: round up to the next usual size
  const ramGB = [2, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256, 384, 512, 768, 1024].find((x) => x >= mem.total / GB) || Math.round(mem.total / GB);
  set("ram-name", `${ramGB} GB${s.dimm && s.dimm.length ? ` · ${s.dimm.length} modules` : ""}`);
  set("ram-used", `${fmtGB(mem.used)} GB`);
  set("ram-cache", `${fmtGB(mem.cached || 0)} GB`);
  if (s.dimm && s.dimm.length) {
    set("ram-temp", s.dimm.map((t) => `${Math.round(t)}°`).join(" · "));
    $("ram-temp").style.color = tempColor(Math.max(...s.dimm), 60, 75);
  } else set("ram-temp", "—");
  $("swap-bar").style.width = mem.swap_total ? `${(mem.swap_used / mem.swap_total) * 100}%` : "0";
  set("swap-txt", `${fmtGB(mem.swap_used)} / ${fmtGB(mem.swap_total)} GB`);
  ramSpark.push(ramPct);

  // network
  set("net-rx", fmtRate(net.rx));
  set("net-tx", fmtRate(net.tx));

  // AIO
  if (s.coolant != null) {
    set("coolant", `${s.coolant.toFixed(1)}°C`);
    set("pump", `pump ${s.pump ?? "--"} · fan ${s.fan ?? "--"} rpm`);
  } else {
    $("aio-chip").querySelector(".muted").textContent = "Load average";
    set("coolant", cpu.load[0].toFixed(2));
    set("pump", `${cpu.load[1].toFixed(2)} · ${cpu.load[2].toFixed(2)}`);
  }

  // Disks: names are cut with "…" by CSS; 3 per page; nearly full disks always on page 1
  if (disks && disks.length) renderDisks(disks);
  if (d.devices) renderDevices(d.devices);

  // top 3 processes
  if (d.procs) {
    const P = d.procs;
    renderProcs("cpu-procs", P.cpu, (x) => `${x.v.toFixed(x.v < 10 ? 1 : 0)}%`);
    renderProcs("gpu-procs", P.gpu, (x) => x.sm > 0 ? `${Math.round(x.sm)}%` : x.fb >= 1024 ? `${(x.fb / 1024).toFixed(1)} GB` : `${Math.round(x.fb)} MB`);
    renderProcs("ram-procs", P.mem, (x) => `${fmtGB(x.v)} GB`);
  }

  set("uptime", fmtUptime(d.uptime));
  set("nvme", s.nvme && s.nvme.length ? `NVMe ${s.nvme.map((t) => Math.round(t) + "°").join(" · ")}` : "");
}

const PROC_NAMES = { "Isolated Web Co": "firefox", "Web Content": "firefox", "kwin_wayland": "KWin",
  "plasmashell": "Plasma", "Xwayland": "Xwayland" };
const prettyProc = (n) => PROC_NAMES[n] || n.replace(/\.exe$/i, "").replace(/\.x86_64$/, "").replace(/\.bin$/, "");
function renderProcs(id, rows, fmt) {
  const el = $(id);
  rows = rows || [];
  while (el.children.length < 3) el.insertAdjacentHTML("beforeend", `<li><b class="n"></b><b class="v"></b></li>`);
  for (let i = 0; i < 3; i++) {
    const li = el.children[i], x = rows[i];
    li.style.visibility = x ? "" : "hidden";
    if (!x) continue;
    const n = li.querySelector(".n"), v = li.querySelector(".v"), name = prettyProc(x.name), val = fmt(x);
    if (n.textContent !== name) n.textContent = name;
    if (v.textContent !== val) v.textContent = val;
  }
}

/* ───────── media ───────── */
let media = null, mediaAt = 0;

async function pollMedia() {
  try {
    // A site or Spotify open on the panel: its player first (not a video left in your browser).
    const prefer = siteOpen === "youtube" || siteOpen === "kick" ? siteOpen : openPlugin === "spotify" ? "spotify" : "";
    const r = await fetch("/api/media?prefer=" + prefer, { cache: "no-store" });
    media = await r.json();
    mediaAt = performance.now();
    renderMedia();
    updateLyrics();
  } catch {}
}

const APP_NAMES = { spotify: "Spotify", firefox: "Firefox", chromium: "Chromium", vlc: "VLC", mpv: "mpv",
  elisa: "Elisa", strawberry: "Strawberry", rhythmbox: "Rhythmbox", plasma: "Plasma" };

let lastArt = null;
function renderMedia() {
  const card = $("media");
  if (!media || !media.active) {
    card.classList.add("idle"); card.classList.remove("playing");
    set("m-app", "Media"); set("m-title", "Nothing playing");
    set("m-artist", "Play something in any music or video app");
    setArt(null); set("m-pos", "0:00"); set("m-len", "0:00"); $("m-bar").style.width = "0";
    return;
  }
  card.classList.remove("idle");
  card.classList.toggle("playing", media.status === "Playing");
  const app = media.app === "edgedeck" ? (SITE_NAMES[siteOpen] || "EdgeDeck") : APP_NAMES[media.app.toLowerCase()] || media.app;
  set("m-app", `${app} · ${media.status === "Playing" ? "playing" : "paused"}`);
  set("m-title", media.title || "Unknown track");
  set("m-artist", [media.artist, media.album].filter(Boolean).join(" — ") || "");
  setArt(media.art);
  tickProgress();
}

function tickProgress() {
  if (!media || !media.active) return;
  let pos = media.position;
  if (media.status === "Playing") pos += (performance.now() - mediaAt) / 1000;
  if (media.live) {  // a live stream: no end, so no bar; how long you've been watching
    $("m-bar").style.width = "100%"; set("m-len", "LIVE");
  } else if (media.length > 0) {
    pos = Math.min(pos, media.length);
    $("m-bar").style.width = `${(pos / media.length) * 100}%`;
    set("m-len", fmtTime(media.length));
  } else {
    $("m-bar").style.width = "0"; set("m-len", "--:--");
  }
  set("m-pos", fmtTime(pos));
}

function setArt(url) {
  if (url === lastArt) return;
  lastArt = url;
  const art = $("art"), bg = $("media-bg");
  if (!url) {
    art.style.backgroundImage = ""; art.classList.remove("has-art"); bg.style.backgroundImage = "";
    return;
  }
  const img = new Image();
  img.onload = () => {
    art.style.backgroundImage = `url("${url}")`; art.classList.add("has-art");
    bg.style.backgroundImage = `url("${url}")`;
  };
  img.src = url;
}

document.querySelectorAll(".controls button").forEach((b) => {
  b.addEventListener("click", async () => {
    await post(`/api/media/${b.dataset.cmd}`).catch(() => {});
    setTimeout(pollMedia, 150);
  });
});

/* ───────── weather (Open-Meteo, no API key needed) ───────── */
function wType(code) {
  if (code === 0) return "clear";
  if (code <= 2) return "partly";
  if (code === 3) return "cloudy";
  if (code === 45 || code === 48) return "fog";
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return "rain";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  if (code >= 95) return "storm";
  return "cloudy";
}
const W_DESC = {
  0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain", 71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Heavy snow showers", 95: "Thunderstorm", 96: "Thunderstorm, hail", 99: "Thunderstorm, hail",
};

function wIcon(code, day = true) {
  const t = wType(code);
  const sun = `<circle class="sunf" cx="12" cy="12" r="4.2"/><g class="sun">${[0,45,90,135,180,225,270,315].map((a) => {
    const r = (a * Math.PI) / 180, x1 = 12 + Math.cos(r) * 6.6, y1 = 12 + Math.sin(r) * 6.6, x2 = 12 + Math.cos(r) * 8.6, y2 = 12 + Math.sin(r) * 8.6;
    return `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"/>`; }).join("")}</g>`;
  const moon = `<path class="moon" d="M16.5 14.5A6.5 6.5 0 0 1 9.5 5a6.5 6.5 0 1 0 7 9.5z"/>`;
  const cloud = (dx = 0, dy = 0) => `<path class="cloud" transform="translate(${dx} ${dy})" d="M7 18h10a4 4 0 0 0 .4-8 5.5 5.5 0 0 0-10.6 1.5A3.3 3.3 0 0 0 7 18z"/>`;
  let body;
  switch (t) {
    case "clear": body = day ? sun : moon; break;
    case "partly": body = `<g transform="translate(-3 -3) scale(.8)">${day ? sun : moon}</g>${cloud(1.5, 2)}`; break;
    case "cloudy": body = cloud(0, 0); break;
    case "fog": body = `${cloud(0, -3)}<g class="fog"><line x1="5" y1="19" x2="19" y2="19"/><line x1="7" y1="22" x2="17" y2="22"/></g>`; break;
    case "rain": body = `${cloud(0, -3)}<g class="rain"><line x1="9" y1="18" x2="8" y2="21"/><line x1="13" y1="18" x2="12" y2="21"/><line x1="17" y1="18" x2="16" y2="21"/></g>`; break;
    case "snow": body = `${cloud(0, -3)}<g class="snow"><circle cx="9" cy="19.5" r=".6"/><circle cx="13" cy="21" r=".6"/><circle cx="17" cy="19.5" r=".6"/></g>`; break;
    case "storm": body = `${cloud(0, -3)}<path class="bolt" d="M13 15.5 10.5 19.5h3L11.5 23"/>`; break;
  }
  return `<svg class="wi" viewBox="0 0 24 24">${body}</svg>`;
}

let geo = null;
async function loadWeather() {
  try {
    const W = CFG.weather || {};
    if (W.lat == null || W.lon == null) { set("w-desc", "Set your location in EdgeDeck settings"); return; }
    geo = { latitude: W.lat, longitude: W.lon, name: W.name || "" };
    const imperial = CFG.units === "imperial";
    const url = `https://api.open-meteo.com/v1/forecast?latitude=${geo.latitude}&longitude=${geo.longitude}` +
      `&current=temperature_2m,apparent_temperature,weather_code,is_day` +
      `&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=16` + (imperial ? "&temperature_unit=fahrenheit" : "");
    const w = await fetch(url).then((r) => r.json());
    const c = w.current;
    $("w-icon").innerHTML = wIcon(c.weather_code, c.is_day);
    set("w-temp", Math.round(c.temperature_2m));
    set("w-desc", W_DESC[c.weather_code] || "");
    set("w-city", geo.name);
    set("w-feel", `${Math.round(c.apparent_temperature)}°`);
    set("w-hl", `${Math.round(w.daily.temperature_2m_max[0])}° / ${Math.round(w.daily.temperature_2m_min[0])}°`);

    // next 6 days
    const D = w.daily;
    let html = "";
    for (let i = 1; i < D.time.length; i++) {  // every day Open-Meteo has (up to 15 ahead); swipe to see more
      const dt = new Date(D.time[i] + "T12:00");
      const day = i < 7 ? dt.toLocaleDateString(LOCALE(), { weekday: "short" })
        : dt.toLocaleDateString(LOCALE(), { weekday: "short", day: "numeric" });
      const rain = D.precipitation_probability_max ? D.precipitation_probability_max[i] : null;
      html += `<div class="w-day"><div class="h">${i === 1 ? "Tomorrow" : day}</div>${wIcon(D.weather_code[i], true)}` +
        `<div class="t">${Math.round(D.temperature_2m_max[i])}°<span>${Math.round(D.temperature_2m_min[i])}°</span></div>` +
        `<div class="p">${rain != null && rain >= 20 ? `☂ ${rain}%` : ""}</div></div>`;
    }
    const keep = $("w-days").scrollLeft;
    $("w-days").innerHTML = html;
    $("w-days").scrollLeft = keep;
  } catch (e) {
    set("w-desc", "Weather unavailable");
  }
}

/* ───────── quick actions + app buttons (built from the config) ───────── */
const ICONS = {
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4"/>',
  speaker: '<path d="M11 5 6 9H2v6h4l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9.5 9.5 0 0 1 0 13"/>',
  screenshot: '<path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2"/><circle cx="12" cy="12" r="3.2"/>',
  moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2.2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  play: '<path d="M7 4v16l13-8z"/>',
  sleep: '<path d="M10 3H6v18h4zM18 3h-4v18h4z"/>',
  restart: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
  power: '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  windows: '<path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"/>',
  terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>',
  star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
};
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
let LAYOUT = null;

// a Macros button among the quick actions: its own colour and icon (the line icons come from the plugin)
function macroBadge(a) {
  const ic = String(a.macro_icon || ""), name = ic.startsWith("i:") ? ic.slice(2) : "";
  const inner = name ? `<svg viewBox="0 0 24 24" data-mi="${esc(name)}"><path d="${esc((window.MACRO_ICONS || {})[name] || "")}"/></svg>`
    : ic ? `<b class="em">${esc(ic)}</b>` : `<svg viewBox="0 0 24 24"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>`;
  return `<i class="mbadge" style="--c:${/^#[0-9a-f]{6}$/i.test(a.color) ? a.color : "#3b82f6"}">${inner}</i>`;
}
function loadMacroIcons() {
  if (window.MACRO_ICONS || !document.querySelector("[data-mi]")) return;
  const s = document.createElement("script"); s.src = "/plugins/macros/icons.js";
  s.onload = () => document.querySelectorAll("[data-mi]").forEach((g) => { g.firstChild.setAttribute("d", window.MACRO_ICONS[g.dataset.mi] || ""); });
  document.head.appendChild(s);
}
function buildButtons(L) {
  const acts = $("actions");
  acts.innerHTML = L.actions.map((a) => `<button class="act${a.hold ? " hold" : ""}${a.id === "shutdown" ? " danger" : ""}" data-index="${a.index}" data-kind="${esc(a.id)}">` +
    (a.id === "macro" ? macroBadge(a) : `<i class="mbadge"><svg viewBox="0 0 24 24">${ICONS[a.icon] || ICONS.star}</svg></i>`) + `<span>${esc(a.label)}</span>` +
    `${a.hold ? "<small>hold</small><i class=\"fill\"></i>" : a.id === "mic" || a.id === "output" ? `<small class="st">—</small>` : ""}</button>`).join("");
  acts.style.display = L.actions.length ? "" : "none";
  acts.querySelectorAll(".act").forEach(wireAction);
  loadMacroIcons();

  const apps = $("apps");
  apps.innerHTML = L.apps.map((a, i) => `<button class="app" data-index="${i}" data-app="${esc(a.id)}">` +
    `<img src="${iconUrl(a.id)}" alt="" data-miss="hide"><span>${esc(a.name)}</span><i class="dot"></i><i class="fill"></i></button>`).join("");
  apps.style.display = L.apps.length ? "" : "none";
  apps.classList.toggle("many", L.apps.length > 8);
  apps.querySelectorAll(".app").forEach(wireApp);
}

function applyState(st) {
  if (!st) return;
  if (LAYOUT && st.rev !== undefined && st.rev !== LAYOUT.rev) { location.reload(); return; } // settings changed
  document.querySelectorAll('.act[data-kind="mic"]').forEach((b) => {
    b.classList.toggle("muted", st.mic === "muted"); b.classList.toggle("on", st.mic === "on");
    b.querySelector(".st").textContent = st.mic === "muted" ? "muted" : st.mic === "on" ? "on" : "no device";
  });
  document.querySelectorAll('.act[data-kind="output"] .st').forEach((e) => { if (st.output) e.textContent = st.output; });
  if (st.apps) document.querySelectorAll(".app").forEach((b) => b.classList.toggle("running", !!st.apps[b.dataset.app]));
  if ("volume" in st) showVolume(st.volume);
}
async function pollState() {
  try { applyState(await fetch("/api/state", { cache: "no-store" }).then((r) => r.json())); } catch {}
}

async function doAction(btn) {
  if (btn.dataset.kind === "windows") return restartToWindows(btn);
  if (btn.dataset.kind === "restart" || btn.dataset.kind === "shutdown") showPower(btn.dataset.kind);
  btn.classList.add("done");
  setTimeout(() => btn.classList.remove("done"), 700);
  try {
    const r = await post(`/api/action/${btn.dataset.index}`);
    if (r.out && r.out.error) flashError(btn, r.out.error);
    applyState(r.state);
  } catch {}
}
function flashError(btn, msg) {  // a macro that couldn't run: say why under its name for a moment
  const sm = btn.querySelector("small.err") || btn.appendChild(Object.assign(document.createElement("small"), { className: "err" }));
  sm.textContent = msg.length > 40 ? msg.slice(0, 38) + "…" : msg; btn.classList.add("failed");
  clearTimeout(btn._et); btn._et = setTimeout(() => { sm.remove(); btn.classList.remove("failed"); }, 4000);
}
const HOLD_MS = 1200;
function wireAction(btn) {
  if (!btn.classList.contains("hold")) { btn.addEventListener("click", () => doAction(btn)); return; }
  // Sleep / restart / shut down: hold for 1.2 s so a stray touch does nothing
  let timer = null;
  const cancel = () => { clearTimeout(timer); timer = null; btn.classList.remove("pressing"); };
  btn.addEventListener("pointerdown", (e) => {
    e.preventDefault(); btn.setPointerCapture?.(e.pointerId);
    btn.classList.add("pressing");
    timer = setTimeout(() => { btn.classList.remove("pressing"); timer = null; doAction(btn); }, HOLD_MS);
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach((ev) => btn.addEventListener(ev, cancel));
  btn.addEventListener("contextmenu", (e) => e.preventDefault());
}

// App buttons: tap = open (or bring to front if running), hold 1 s = close
function wireApp(btn) {
  let timer = null, held = false;
  const send = async (op) => {
    btn.classList.add("done"); setTimeout(() => btn.classList.remove("done"), 700);
    try { applyState((await post(`/api/app/${btn.dataset.index}/${op}`)).state); } catch {}
    setTimeout(pollState, 2500); setTimeout(pollState, 7000);
  };
  const reset = () => { clearTimeout(timer); timer = null; btn.classList.remove("pressing", "holding"); };
  btn.addEventListener("pointerdown", (e) => {
    e.preventDefault(); btn.setPointerCapture?.(e.pointerId);
    held = false; btn.classList.add("pressing");
    if (btn.classList.contains("running")) requestAnimationFrame(() => btn.classList.add("holding"));
    timer = setTimeout(() => { held = true; reset(); if (btn.classList.contains("running")) send("close"); }, 1000);
  });
  btn.addEventListener("pointerup", () => { const wasTimer = timer !== null; reset(); if (wasTimer && !held) send(btn.classList.contains("running") ? "focus" : "open"); });
  ["pointercancel", "pointerleave"].forEach((ev) => btn.addEventListener(ev, reset));
  btn.addEventListener("contextmenu", (e) => e.preventDefault());
}

/* ───────── volume slider (system output) ───────── */
let volDragging = false, volSent = 0, volTimer = null;
function showVolume(v) {
  const box = $("vol");
  if (!v) { box.hidden = true; return; }
  box.hidden = false;
  box.classList.toggle("muted", !!v.muted);
  if (!volDragging) setVolBar(v.percent);
}
function setVolBar(p) {
  p = Math.max(0, Math.min(100, Math.round(p)));
  $("vol-fill").style.height = p + "%";
  const b = $("vol-pct"); b.textContent = p + "%"; b.style.bottom = p + "%";
  return p;
}
(() => {
  const track = $("vol-track"), box = $("vol");
  const at = (e) => { const r = track.getBoundingClientRect(); return (1 - (e.clientY - r.top) / r.height) * 100; };
  const send = (p) => {  // at most every 80 ms while dragging, and always the last value
    clearTimeout(volTimer);
    const go = () => { volSent = Date.now(); post(`/api/volume/${p}`).catch(() => {}); };
    if (Date.now() - volSent > 80) go(); else volTimer = setTimeout(go, 80);
  };
  track.addEventListener("pointerdown", (e) => {
    e.preventDefault(); e.stopPropagation(); track.setPointerCapture(e.pointerId);
    volDragging = true; box.classList.add("dragging"); box.classList.remove("muted"); send(setVolBar(at(e)));
  });
  track.addEventListener("pointermove", (e) => { if (volDragging) send(setVolBar(at(e))); });
  const end = () => { if (!volDragging) return; volDragging = false; box.classList.remove("dragging"); };
  track.addEventListener("pointerup", end); track.addEventListener("pointercancel", end);
  $("vol-mute").addEventListener("click", async (e) => {
    e.stopPropagation();
    try { showVolume((await post("/api/volume/mute")).volume); } catch {}
  });
  // the slider must not start a media ⇄ devices swipe
  box.addEventListener("pointerdown", (e) => e.stopPropagation());
})();

/* ───────── forecast row: swipe for later days, slides back to tomorrow after 5 s ───────── */
(() => {
  const row = $("w-days");
  let back;
  const later = () => { clearTimeout(back); back = setTimeout(() => row.scrollTo({ left: 0, behavior: "smooth" }), 5000); };
  row.addEventListener("scroll", () => { if (row.scrollLeft > 0) later(); }, { passive: true });
  // mouse drag too (touch scrolls natively)
  let x0 = null, s0 = 0;
  row.addEventListener("pointerdown", (e) => { if (e.pointerType === "mouse") { x0 = e.clientX; s0 = row.scrollLeft; } });
  window.addEventListener("pointermove", (e) => { if (x0 != null) row.scrollLeft = s0 - (e.clientX - x0); });
  window.addEventListener("pointerup", () => { x0 = null; });
})();

/* ───────── pages: disks, devices, media ⇄ devices ───────── */
function dots(el, n, cur) {
  if (n <= 1) { el.innerHTML = ""; return; }
  if (el.children.length !== n) el.innerHTML = "<i></i>".repeat(n);
  [...el.children].forEach((d, i) => d.classList.toggle("on", i === cur));
}
const DISKS_PER_PAGE = 3;
let diskPage = 0, diskPages = 1, diskTurned = Date.now();
function renderDisks(disks) {
  const pct = (x) => (x.used / x.total) * 100;
  let list = disks.slice();
  if (CFG.disk_order === "fullest") list.sort((a, b) => pct(b) - pct(a));
  list = [...list.filter((x) => pct(x) >= 90), ...list.filter((x) => pct(x) < 90)];
  diskPages = Math.ceil(list.length / DISKS_PER_PAGE);
  if (diskPages > 1 && Date.now() - diskTurned > 10000) { diskPage++; diskTurned = Date.now(); }  // turn by itself
  diskPage %= diskPages;
  const page = list.slice(diskPage * DISKS_PER_PAGE, diskPage * DISKS_PER_PAGE + DISKS_PER_PAGE);
  const el = $("disks");
  if (el.children.length !== page.length) {
    el.innerHTML = page.map(() => `<div class="disk"><span class="muted"></span><div class="bar"><i></i></div><b></b></div>`).join("");
  }
  page.forEach((x, i) => {
    const row = el.children[i], p = pct(x);
    const span = row.querySelector("span");
    put(span, x.label);
    if (span.title !== x.label) span.title = x.label;
    const bar = row.querySelector("i");
    bar.style.width = `${p}%`;
    bar.style.background = p > 90 ? "var(--hot)" : p > 75 ? "var(--warn)" : "var(--disk)";
    put(row.querySelector("b"), `${fmtGB(x.total - x.used)} GB free`);
  });
  dots($("disk-dots"), diskPages, diskPage);
}
$("disk-chip").addEventListener("click", () => { if (diskPages > 1) { diskPage++; diskTurned = Date.now(); if (lastStats) renderDisks(lastStats.disks); } });

const DEV_ICONS = {
  mouse: '<rect x="6" y="3" width="12" height="18" rx="6"/><path d="M12 7v4"/>',
  keyboard: '<rect x="2" y="6" width="20" height="12" rx="2"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10"/>',
  headset: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
  headphones: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="14" width="4" height="6" rx="1.5"/><rect x="17" y="14" width="4" height="6" rx="1.5"/>',
  gamepad: '<path d="M6 9h12a4 4 0 0 1 3.8 5.3l-1 3A2.5 2.5 0 0 1 16.4 18L14 15h-4l-2.4 3a2.5 2.5 0 0 1-4.4-.7l-1-3A4 4 0 0 1 6 9z"/><path d="M8 11v3M6.5 12.5h3M16 12h.01M18 13.5h.01"/>',
  phone: '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>',
  tablet: '<rect x="4" y="2" width="16" height="20" rx="2"/><path d="M11 18h2"/>',
  speaker: '<rect x="6" y="2" width="12" height="20" rx="2"/><circle cx="12" cy="14" r="3.5"/><path d="M12 6h.01"/>',
  watch: '<rect x="7" y="6" width="10" height="12" rx="3"/><path d="M9 6l1-4h4l1 4M9 18l1 4h4l1-4"/>',
  laptop: '<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/>',
  pen: '<path d="M4 20l4-1L19 8l-3-3L5 16z"/>', touchpad: '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 15h16M12 15v4"/>',
  remote: '<rect x="8" y="2" width="8" height="20" rx="2"/><circle cx="12" cy="7" r="1.5"/>',
  media: '<circle cx="12" cy="12" r="9"/><path d="M10 9l5 3-5 3z"/>',
  bluetooth: '<path d="M7 7l10 10-5 4V3l5 4L7 17"/>',
};
const BOLT = '<svg class="bolt" viewBox="0 0 24 24"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>';
const DEVS_PER_PAGE = 4;
let devPage = 0, devPages = 1, devTurned = Date.now(), lowest = null;
function renderDevices(all) {
  const hidden = new Set(CFG.hidden_devices || []), names = CFG.device_names || {}, kinds = CFG.device_kinds || {};
  const limit = CFG.low_battery ?? 20;
  const list = all.filter((x) => !hidden.has(x.id)).map((x) => ({ ...x, name: names[x.id] || x.name, kind: kinds[x.id] || x.kind }));
  const isLow = (x) => x.percent != null && x.percent <= limit && !x.charging;
  devPages = Math.max(1, Math.ceil(list.length / DEVS_PER_PAGE));
  if (devPages > 1 && Date.now() - devTurned > 10000) { devPage++; devTurned = Date.now(); }
  devPage %= devPages;
  const el = $("devlist");
  const page = list.slice(devPage * DEVS_PER_PAGE, devPage * DEVS_PER_PAGE + DEVS_PER_PAGE);
  const html = page.length ? page.map((x) => {
    const p = x.percent, cls = x.charging ? "charging" : isLow(x) ? "low" : p != null && p <= 40 ? "mid" : "";
    return `<li class="${cls}"><svg viewBox="0 0 24 24">${DEV_ICONS[x.kind] || DEV_ICONS.bluetooth}</svg>` +
      `<span class="n">${esc(x.name)}</span><div class="bar"><i style="width:${p ?? 0}%"></i></div>` +
      `<b class="v">${x.charging && x.estimated ? "charging" : p != null ? p + "%" : "—"}${x.charging ? BOLT : ""}</b></li>`;
  }).join("") : `<li class="empty">No wireless devices with a battery right now</li>`;
  if (el.innerHTML !== html) el.innerHTML = html;
  dots($("dev-dots"), devPages, devPage);
  const lows = list.filter(isLow);
  list.forEach((x) => { if (!isLow(x)) delete dismissed[x.id]; });  // charged again: warn again next time
  $("devices").classList.toggle("low", lows.length > 0);
  lowest = lows[0] || null;
  updateLowBadge();
}
$("devices").addEventListener("click", (e) => { if (devPages > 1 && !swiped) { devPage++; devTurned = Date.now(); if (lastStats) renderDevices(lastStats.devices || []); } });

// media ⇄ devices: swipe sideways (or tap the dots area) to switch
let PAGES = ["media", "devices"], sidePage = 0, swiped = false;
function setupPager() {
  PAGES = (CFG.side_pages || ["media", "devices"]).filter((p) => p === "media" || p === "devices");
  if (!PAGES.length) PAGES = ["media"];
  $("media").hidden = !PAGES.includes("media");
  $("devices").hidden = !PAGES.includes("devices");
  showSidePage(0);
  const pager = $("pager");
  let x0 = null, y0 = null;
  pager.addEventListener("pointerdown", (e) => { x0 = e.clientX; y0 = e.clientY; swiped = false; });
  pager.addEventListener("pointerup", (e) => {
    if (x0 == null) return;
    const dx = e.clientX - x0, dy = e.clientY - y0;
    x0 = null;
    if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5 && PAGES.length > 1) {
      swiped = true;
      showSidePage(sidePage + (dx < 0 ? 1 : -1));
      setTimeout(() => { swiped = false; }, 50);
    }
  });
  // a swipe that started on a media button must not also press it
  pager.addEventListener("click", (e) => { if (swiped) { e.stopPropagation(); e.preventDefault(); } }, true);
}
function showSidePage(i) {
  sidePage = Math.max(0, Math.min(PAGES.length - 1, i));
  $("track").style.transform = `translateX(-${sidePage * 100}%)`;
  dots($("pager-dots"), PAGES.length, sidePage);
  updateLowBadge();
}
/* ───────── the extra page beside the player: a video's comments, a stream's chat, or the song's lyrics ───────── */
// Comments and chat come from the YouTube / Kick page open on the panel (see server/sites/), lyrics from the
// service (/api/lyrics, LRCLIB). The page shows up by itself and goes away when there's nothing to show.
const extra = { site: null, lyr: null, lyrKey: "", line: -1 };
const SITE_NAMES = { youtube: "YouTube", kick: "Kick", blitz: "Blitz", tracker: "Tracker.gg" };
function extraKind() {
  if (CFG.side_extra === false) return null;
  if (extra.site) return extra.site.kind;
  return extra.lyr && !extra.lyr.none && openPlugin === "spotify" ? "lyrics" : null;  // lyrics while Spotify is open
}
function syncExtraPage(jump) {
  const want = !!extraKind(), has = PAGES.includes("extra"), cur = PAGES[sidePage];
  if (want && !has) PAGES.splice(PAGES.includes("media") ? PAGES.indexOf("media") + 1 : 0, 0, "extra");
  if (!want && has) PAGES.splice(PAGES.indexOf("extra"), 1);
  $("extra").hidden = !want;
  const i = PAGES.indexOf(jump && want ? "extra" : cur);
  showSidePage(i < 0 ? 0 : i);
}
const okUrl = (u) => /^https:\/\/[^\s"'<>]+$/.test(u || "") || (window.DEMO_OK_URL && window.DEMO_OK_URL(u)) ? u : "";
const okColor = (c) => /^#[0-9a-f]{3,8}$/i.test(c || "") ? c : "";
function kickText(t) {
  return esc(t).replace(/\[emote:(\d{1,12}):([^\]]{0,40})\]/g, (m, id, name) => `<img src="https://files.kick.com/emotes/${id}/fullsize" alt="${name}" loading="lazy">`);
}
function renderExtra() {
  const k = extraKind(), list = $("x-list");
  if (!k) return;
  if (k === "comments") {
    const d = extra.site;
    set("x-head", `YouTube · Comments${d.count ? " · " + d.count.replace(/\s*\D*$/, "") : ""}`);
    set("x-title", d.title || "");
    list.innerHTML = d.loading ? `<div class="muted">Loading comments…</div>` : d.off ? `<div class="muted">Comments are turned off for this video.</div>` :
      d.error ? `<div class="muted">Couldn't load the comments.</div>` : !d.items.length ? `<div class="muted">No comments yet.</div>` :
      d.items.map((c) => `<div class="x-c"><img src="${esc(okUrl(c.av))}" alt="" loading="lazy"><div><b>${esc(c.a)}</b><small>${esc(c.when)}</small>` +
        `<p>${esc(c.t)}</p><div class="meta">${c.likes ? "♥ " + esc(c.likes) : ""}${c.replies ? " · " + esc(c.replies) + " replies" : ""}</div></div></div>`).join("");
    if (extra.shownId !== d.id + (d.loading ? "l" : "")) { list.scrollTop = 0; extra.shownId = d.id + (d.loading ? "l" : ""); }
  } else if (k === "chat") {
    const d = extra.site, near = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
    set("x-head", d.replay ? "Kick · Chat replay" : `Kick · Live chat${d.viewers ? " · " + Number(d.viewers).toLocaleString(LOCALE()) + " watching" : ""}`);
    set("x-title", d.title || "");
    list.innerHTML = d.items.length ? d.items.map((m) => `<div class="x-m"><b style="color:${okColor(m.c) || "var(--cpu)"}">${esc(m.u)}</b>${kickText(m.t)}</div>`).join("")
      : `<div class="muted">Waiting for messages…</div>`;
    if (near || extra.shownId !== d.id) { list.scrollTop = list.scrollHeight; extra.shownId = d.id; }
  } else {
    const L = extra.lyr;
    set("x-head", "Lyrics");
    set("x-title", [L.title, L.artist].filter(Boolean).join(" — "));
    list.innerHTML = L.instrumental ? `<div class="muted">Instrumental</div>` :
      L.synced ? L.synced.map((l, i) => `<div class="x-l" data-i="${i}">${esc(l[1]) || "♪"}</div>`).join("") : `<div class="x-plain">${esc(L.plain)}</div>`;
    extra.line = -1; list.scrollTop = 0; tickLyrics();
  }
}
function tickLyrics() {
  const L = extra.lyr;
  if (extraKind() !== "lyrics" || !L || !L.synced || !media || !media.active) return;
  const pos = media.position + (media.status === "Playing" ? (performance.now() - mediaAt) / 1000 : 0) + 0.25;
  let i = -1;
  for (let j = 0; j < L.synced.length && L.synced[j][0] <= pos; j++) i = j;
  if (i === extra.line) return;
  const list = $("x-list");
  list.querySelector(".x-l.on")?.classList.remove("on");
  const el = i >= 0 ? list.querySelector(`.x-l[data-i="${i}"]`) : null;
  extra.line = i;
  if (!el) return;
  el.classList.add("on");
  if (Date.now() - lastTouch > 4000 && PAGES[sidePage] === "extra")  // don't move it while you scroll
    list.scrollTo({ top: el.offsetTop - list.clientHeight / 2 + el.offsetHeight / 2, behavior: "smooth" });
}
setInterval(tickLyrics, 400);
// Comments and chat only while their site is up on the panel: leaving it takes them away (lyrics come back).
function dropSiteFeed() { if (extra.site) { extra.site = null; syncExtraPage(false); renderExtra(); } }
window.siteFeed = (name, d) => {
  if (!d || typeof d !== "object") return;
  if (siteOpen !== name) return;
  if (d.kind === "none") {
    if (extra.site && extra.site.name === name) { extra.site = null; syncExtraPage(false); renderExtra(); }
    return;
  }
  const fresh = !extra.site || extra.site.name !== name || extra.site.id !== d.id;
  extra.site = { ...d, name };
  if (fresh) syncExtraPage(true);  // a new video or stream: show its page
  renderExtra();
};
async function updateLyrics() {
  if (CFG.side_extra === false || !media || !media.active || !media.title) {
    if (extra.lyr) { extra.lyr = null; extra.lyrKey = ""; syncExtraPage(false); }
    return;
  }
  const key = media.title + "|" + media.artist;
  if (key === extra.lyrKey) return;
  extra.lyrKey = key;
  try {
    const L = await fetch("/api/lyrics", { cache: "no-store" }).then((r) => r.json());
    if (extra.lyrKey !== key) return;
    extra.lyr = L && !L.none && (Array.isArray(L.synced) || typeof L.plain === "string" || L.instrumental) ? L : null;
  } catch { extra.lyr = null; }
  // A new song while Spotify is open on the panel: its lyrics come up by themselves.
  syncExtraPage(!!extra.lyr && !extra.site && openPlugin === "spotify");
  if (!extra.site) renderExtra();
}

/* ───────── popups as banners (see style.css): slide down, swipe up to close ───────── */
function placeBanners() {  // over the top of the big card (the middle one on a strip), whatever the screen's shape
  // A little below the panel's top edge, not on it: a banner lined up with the edge looks stuck to it.
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 10, pad = 1.4 * rem;
  const aside = !!siteOpen && !peek;
  // A website (a video) over that card covers anything drawn there: then over the music and buttons instead.
  document.documentElement.classList.toggle("bn-aside", aside);
  // (on usual monitors the music and the buttons aren't in one column, .side has no box of its own: over the music)
  let r = (aside ? document.querySelector(".side") : $("cpager")).getBoundingClientRect();
  if (!r.width) r = $("pager").getBoundingClientRect();
  const p = aside ? 0.8 * rem : pad;
  let left = r.left + p, width = r.width - 2 * p;
  const top = r.top + (aside ? 1.2 : 2.6) * rem;
  const max = 96 * rem;
  if (width > max) { left += (width - max) / 2; width = max; }
  const st = document.documentElement.style;
  st.setProperty("--bn-left", left + "px"); st.setProperty("--bn-width", width + "px"); st.setProperty("--bn-top", top + "px");
}
addEventListener("resize", placeBanners);
function showBanner(el) {
  if (!el.hidden && !el.classList.contains("leaving")) return;  // already up: no second slide
  placeBanners();
  clearTimeout(el._t); el._hiding = false;
  const box = el.querySelector(".alert-box");
  box.classList.remove("flung"); box.style.transform = ""; box.style.transition = "";
  const fresh = el.hidden;
  el.classList.remove("leaving");
  el.hidden = false;
  if (fresh) post("/api/chime", {}).catch(() => {});  // the service plays it (and skips it if sound is off)
}
// Beside a website it only drops by: gone after a few seconds, back in the middle once you leave the site.
const ASIDE_MS = 8000;
let asideQuiet = "", asideT = 0;
function hideBanner(el) {
  if (el.hidden || el._hiding) return;  // already going: polls asking again mustn't restart it
  const box = el.querySelector(".alert-box");
  if (!box.classList.contains("flung")) el.classList.add("leaving");
  clearTimeout(el._t);
  el._hiding = true;
  el._t = setTimeout(() => { el._hiding = false; el.hidden = true; el.classList.remove("leaving"); box.classList.remove("flung"); box.style.transform = ""; box.style.transition = ""; }, 270);
}
// Swipe up to close, as the ✕ does. A short pull snaps back; pulling down only gives a little.
function swipeToClose(el, close) {
  const box = el.querySelector(".alert-box");
  let y0 = null, t0 = 0, dy = 0;
  box.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button")) return;
    y0 = e.clientY; t0 = performance.now(); dy = 0;
    box.classList.add("dragging"); box.style.transition = "none";
    try { box.setPointerCapture(e.pointerId); } catch {}
    e.stopPropagation();
  });
  box.addEventListener("pointermove", (e) => {
    if (y0 == null) return;
    dy = e.clientY - y0;
    box.style.transform = `translateY(${dy < 0 ? dy : Math.sqrt(dy) * 3}px)`;
  });
  const end = () => {
    if (y0 == null) return;
    const fast = dy < -12 && dy / (performance.now() - t0) < -0.5;
    y0 = null; box.classList.remove("dragging");
    if (dy < -box.offsetHeight * 0.35 || fast) {
      box.classList.add("flung"); box.style.transition = "transform .22s ease-in, opacity .22s";
      box.style.transform = `translateY(${Math.min(dy, 0) - box.getBoundingClientRect().bottom - 20}px)`; box.style.opacity = ".3";
      setTimeout(() => { box.style.opacity = ""; }, 280);
      close();
    } else {
      box.style.transition = "transform .3s cubic-bezier(.2, 1.2, .4, 1)"; box.style.transform = "";
    }
  };
  box.addEventListener("pointerup", end); box.addEventListener("pointercancel", end);
}

// Low battery popup. Closing it hides it for that device until the battery drops 5% more,
// or the device is charged and runs low again.
const dismissed = JSON.parse(localStorage.getItem("edgedeck-low-dismissed") || "{}");
let alertFor = null;
function updateLowBadge() {
  if (lowest && lowest.charging) delete dismissed[lowest.id];
  const d = lowest && dismissed[lowest.id];
  const show = !!lowest && (d == null || lowest.percent <= d - 5);
  if (show) showBanner($("alert")); else hideBanner($("alert"));
  if (!show) { alertFor = null; return; }
  alertFor = lowest;
  $("alert-msg").textContent = `${lowest.name}: ${lowest.percent}%`;
  $("alert-show").hidden = !PAGES.includes("devices");
}
function closeAlert() {
  if (alertFor) { dismissed[alertFor.id] = alertFor.percent; localStorage.setItem("edgedeck-low-dismissed", JSON.stringify(dismissed)); }
  hideBanner($("alert"));
}
swipeToClose($("alert"), closeAlert);
$("alert-close").addEventListener("click", (e) => { e.stopPropagation(); closeAlert(); });
$("alert-show").addEventListener("click", (e) => { e.stopPropagation(); closeAlert(); showSidePage(PAGES.indexOf("devices")); });
$("alert").addEventListener("click", (e) => { if (e.target === $("alert")) closeAlert(); });
$("lowbadge").addEventListener("click", (e) => { e.stopPropagation(); showSidePage(PAGES.indexOf("devices")); });

/* ───────── next reminders beside the clock ───────── */
let clockRem = [], clockRemAt = 0;
$("clock-rem").addEventListener("click", (e) => {  // tap: open Reminders or Calendar
  if (!CPAGES.includes("apps")) return;
  const li = e.target.closest("li");
  showCenterPage(CPAGES.indexOf("apps"));
  openPluginView(li ? li.dataset.plugin : "reminders");
});
async function pollReminders() {  // reminders and calendar events, merged by time
  const [rem, cal] = await Promise.all([
    post("/api/plugin/reminders/list", {}).catch(() => null),
    post("/api/plugin/calendar/upcoming", {}).catch(() => null)]);
  const items = [];
  if (rem && rem.ok) rem.result.filter((x) => !x.snoozed && x.left < 86400).forEach((x) => items.push({ ...x, plugin: "reminders" }));
  if (cal && cal.ok) cal.result.events.forEach((e) => items.push({ text: e.title, left: e.left, kind: "event", plugin: "calendar",
    time: new Date(e.start * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    color: (cal.result.calendars[e.cal] || {}).color, ongoing: e.left <= 0 }));
  clockRem = items.sort((a, b) => a.left - b.left).slice(0, 3); clockRemAt = Date.now();
  renderReminders();
}
function renderReminders() {
  const el = $("clock-rem");
  el.hidden = !clockRem.length;
  if (!clockRem.length) return;
  const since = Math.floor((Date.now() - clockRemAt) / 1000);
  const left = (s) => s <= 0 ? "now" : s < 3600 ? `in ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` : s < 86400 ? `in ${Math.floor(s / 3600)} h ${Math.floor(s % 3600 / 60)} min` : "tomorrow";
  const shown = clockRem.filter((r) => r.kind === "event" ? r.ongoing || r.left - since > -300 : r.left - since > -5);  // due reminders go after 5 s
  el.hidden = !shown.length;
  const html = shown.map((r) => {
    const s = r.left - since;
    const when = r.kind === "event" ? (s <= 0 ? `now · ${r.time}` : s < 3600 ? `${r.time} · ${left(s)}` : r.time)
      : r.kind === "time" ? `${r.time}${s > 0 && s < 3600 ? " · " + left(s) : ""}` : left(s);
    const dot = r.kind === "event" ? `style="border-color:${esc(r.color || "#60a5fa")}55;background:${esc(r.color || "#60a5fa")}14"` : "";
    return `<li class="${s <= 0 ? "due" : ""} ${r.kind === "event" ? "event" : ""}" data-plugin="${r.plugin}" ${dot}><b>${esc(r.text)}</b><span ${r.kind === "event" ? `style="color:${esc(r.color || "#60a5fa")}"` : ""}>${esc(when)}</span></li>`;
  }).join("");
  if (el.innerHTML !== html) el.innerHTML = html;
}

/* ───────── shutting down / restarting ───────── */
// The desktop first asks every app to close; one that wants to save something can hold that up.
// Say what's happening, and after a while offer to skip the wait.
let powerT = null;
function powerBox(op, title, msg, { spin = true, undo = false } = {}) {
  clearTimeout(powerT);
  $("power").dataset.op = op;
  $("power-title").textContent = title;
  $("power-msg").textContent = msg;
  $("power-spin").hidden = !spin;
  $("power-undo").hidden = !undo;
  $("power-force").hidden = true;
  $("power").hidden = false;
}
function showPower(op) {
  powerBox(op, { restart: "Restarting…", windows: "Restarting to Windows…" }[op] || "Shutting down…", "Closing your apps first");
  powerT = setTimeout(() => {
    $("power-msg").textContent = "Still waiting for an app to close. One may be asking to save something on your main screen.";
    $("power-force").hidden = false;
  }, 12000);
}
// Windows, once: the password comes first, and only when the next start is really set does the computer restart.
async function restartToWindows(btn) {
  powerBox("password", "Restart to Windows", "Enter your password on the main screen");
  let r = null;
  try { r = await post(`/api/action/${btn.dataset.index}`); } catch {}
  const out = (r && r.out) || { error: "No answer from the service" };
  if (out.restarting) showPower("windows");
  else if (out.armed) windowsStillSet(out.error);
  else { $("power").hidden = true; flashError(btn, out.error); }
  if (r) applyState(r.state);
}
function windowsStillSet(why, title = "The next start will open Windows") {
  powerBox("armed", title, (why ? why + ". " : "") +
    "Even if the restart is stopped, Windows stays set for the next start. Undo may ask for your password on the main screen.", { spin: false, undo: true });
}
$("power-undo").onclick = async () => {
  powerBox("password", "Undoing…", "If asked, enter your password on the main screen");
  let r = null;
  try { r = await post("/api/windows/undo"); } catch {}
  const out = (r && r.out) || { error: "No answer from the service" };
  if (!out.undone) return windowsStillSet(out.error, "Not undone");
  powerBox("undone", "Undone", "The next start is back to normal", { spin: false });
  powerT = setTimeout(() => { $("power").hidden = true; }, 4000);
};
$("power-close").onclick = () => {
  const op = $("power").dataset.op;
  if (op === "windows") return windowsStillSet();
  if (op === "password") {  // the waiting request answers and changes the screen
    $("power-msg").textContent = "Canceling…";
    post("/api/windows/cancel").catch(() => { $("power").hidden = true; });
    return;
  }
  clearTimeout(powerT); $("power").hidden = true;
};
(() => {  // forcing skips saving in open apps: hold 1.5 s
  const b = $("power-force"); let t = null;
  const cancel = () => { clearTimeout(t); b.classList.remove("holding"); };
  b.addEventListener("pointerdown", (e) => {
    e.preventDefault(); b.classList.add("holding");
    t = setTimeout(() => { cancel(); $("power-msg").textContent = "Forcing it now…"; b.hidden = true; post(`/api/force/${$("power").dataset.op === "windows" ? "restart" : $("power").dataset.op}`).catch(() => {}); }, 1500);
  });
  ["pointerup", "pointerleave", "pointercancel"].forEach((n) => b.addEventListener(n, cancel));
  b.addEventListener("contextmenu", (e) => e.preventDefault());
})();

/* ───────── popups from plugins ───────── */
let notifyNow = null, answeredAt = 0;
// The app that sent it (a desktop notification), else the plugin's own emoji, else the plugin's icon
function drawAlertIcon(box, a) {
  const p = PLUGINS.find((x) => x.id === a.plugin), own = p ? pluginIcon(p) : "";
  if (a.app_icon) {
    const im = document.createElement("img");
    im.alt = ""; im.dataset.miss = "remove";
    if (p && p.icon) im.dataset.else = `/plugins/${encodeURIComponent(p.id)}/${encodeURIComponent(p.icon)}`;
    im.src = iconUrl((/\.desktop$/.test(a.app_icon) ? "desktop:" : "icon:") + a.app_icon);
    box.replaceChildren(im);
  } else if (a.icon) box.textContent = a.icon;
  else box.innerHTML = own;
}
async function pollAlerts() {
  let list = [];
  const asked = Date.now();
  try { list = await fetch("/api/alerts", { cache: "no-store" }).then((r) => r.json()); } catch { return; }
  if (asked <= answeredAt) return;  // asked before the last answer: it may still list the popup just closed
  const box = $("notify");
  if (!$("alert").hidden || !$("power").hidden) { hideBanner(box); return; }  // the low-battery popup goes first
  const a = list[0];
  if (!a) { hideBanner(box); notifyNow = null; return; }
  const key = a.plugin + "|" + a.id;
  if (siteOpen && asideQuiet === key) return;  // already dropped by beside the site
  if (notifyNow && notifyNow.plugin === a.plugin && notifyNow.id === a.id && !box.hidden && !box.classList.contains("leaving")) return;
  notifyNow = a;
  clearTimeout(asideT);
  if (siteOpen) asideT = setTimeout(() => { if (siteOpen) { asideQuiet = key; hideBanner(box); } }, ASIDE_MS);
  box.querySelector(".alert-box").style.setProperty("--accent-n", a.accent || "#60a5fa");
  drawAlertIcon($("notify-icon"), a);
  $("notify-from").textContent = a.plugin_name || "";
  $("notify-title").textContent = a.title || "";
  $("notify-msg").textContent = a.text || "";
  $("notify-actions").innerHTML = (a.actions || []).map((x) => `<button data-act="${esc(x.id)}">${esc(x.label)}</button>`).join("");
  $("notify-actions").querySelectorAll("button").forEach((b) => b.onclick = () => answerAlert(b.dataset.act));
  showBanner(box);
}
async function answerAlert(action) {
  const a = notifyNow;
  answeredAt = Date.now();
  hideBanner($("notify"));
  if (!a) return;
  try { await post(`/api/plugin/${encodeURIComponent(a.plugin)}/alert`, { alert: a.id, action }); } catch {}
  answeredAt = Date.now();  // answers that crossed this one in flight don't count either
  notifyNow = null;
  if (a.plugin === "reminders") pollReminders();  // off the clock list right away
  setTimeout(pollAlerts, 300);
}
$("notify-close").addEventListener("click", (e) => { e.stopPropagation(); answerAlert("close"); });
swipeToClose($("notify"), () => answerAlert("close"));

/* ───────── middle panel: system ⇄ apps, plugins ───────── */
let CPAGES = ["system"], cPage = 0, openPlugin = null, PLUGINS = [];
// The main view (first page): the system monitor, or a plugin the user picked in the settings.
// A picked plugin takes the system monitor's place; the system monitor then opens from the apps page.
let homeId = null;
function homePlugin() {
  const h = CFG.home_screen || "system";
  return h !== "system" && PLUGINS.some((p) => p.id === h) ? h : null;
}
function setupHome() {
  homeId = homePlugin();
  $("home-page").hidden = !homeId;
  if (homeId) {
    $("home-frame").src = `/plugins/${encodeURIComponent(homeId)}/index.html#home`;  // no ‹ Back there: a plugin can use the space
    $("sys-slot").appendChild($("sys-page"));  // parked on the apps page, shown from its tile
  } else {
    $("home-frame").src = "about:blank";
  }
}
function openSystemView() {
  if (!homeId) { showCenterPage(0); return; }
  if (openPlugin) closePluginView();
  $("sys-slot").hidden = false; $("plug-home").hidden = true;
}
function closeSystemView() { setPinned(false); $("sys-slot").hidden = true; if (!openPlugin) $("plug-home").hidden = false; }
$("sys-back").addEventListener("click", closeSystemView);
$("cpager-dots").addEventListener("click", () => { if (CPAGES.length > 1) showCenterPage(cPage === 0 ? 1 : 0); });
// A real website over the middle of the panel, drawn by the app (not in the page): only sites the app
// knows, and only for the plugin they belong to.
const SITE_OF = { claude: "claude", youtube: "youtube", discord: "discord", kick: "kick", gamestats: ["blitz", "tracker"] };
let siteOpen = null;  // while a site is up, the panel doesn't go back home by itself (a video, a chat)
// The app's own ‹ Back closed the site. Plugins that are only a website (YouTube, Discord) go straight home
// instead of showing their "Open" screen again.
const SITE_ONLY = ["youtube", "discord", "kick"];
window.siteClosed = () => { const was = siteOpen; siteOpen = null; siteMoved(); dropSiteFeed(); if (was && SITE_ONLY.includes(openPlugin)) closePluginView(); };
// A quick look: swiping the site up (on its bar or bottom handle, see app.py) slides it away while it keeps
// playing, and the apps page is here to open anything. Nothing else changes: the player card and the chat
// stay. Unless you pin what you opened, the site slides back down after a while untouched, or with ▾ / a
// swipe down.
const PEEK_MS = 20000;
let peek = null;
window.sitePeek = (title) => {
  if (!siteOpen || peek) return;
  peek = { site: siteOpen, plugin: openPlugin, page: cPage };
  if (openPlugin) leavePluginView();
  showCenterPage(CPAGES.length > 1 ? 1 : 0);
  set("peek-name", String(title || SITE_NAMES[siteOpen] || "Back"));
  $("peek-back").hidden = false;
  lastTouch = Date.now();
  placeBanners(); peekTick();
};
function endPeek() {
  if (!peek) return;
  const p = peek;
  peek = null;
  $("peek-back").hidden = true;
  if (gridEditing) setGridEditing(false);
  if (!$("sys-slot").hidden) closeSystemView();
  if (openPlugin !== p.plugin) { if (openPlugin) leavePluginView(); if (p.plugin) openPluginView(p.plugin); }
  setPinned(false);
  showCenterPage(p.page);
  window.webkit?.messageHandlers?.edgedeck?.postMessage(JSON.stringify({ type: "site_peek", away: false }));
  siteMoved();
}
function peekTick() {
  if (!peek) return;
  const left = pinned ? 1 : Math.max(0, 1 - (Date.now() - lastTouch) / PEEK_MS);
  $("peek-back").style.setProperty("--left", left.toFixed(3));
  if (!pinned && left <= 0) endPeek();
}
setInterval(peekTick, 1000);
$("peek-back").addEventListener("click", (e) => { e.stopPropagation(); endPeek(); });
function openSite(pid, site) {
  if (![].concat(SITE_OF[pid] || []).includes(site) || !window.webkit?.messageHandlers?.edgedeck) return;
  if (peek) { peek = null; $("peek-back").hidden = true; }  // another site (or this one) from the quick look: it comes down
  siteOpen = site;
  siteMoved();
  setTimeout(pollMedia, 400);  // its player in the card at once
  const r = $("cpager").getBoundingClientRect(), css = getComputedStyle($("cpager"));
  window.webkit.messageHandlers.edgedeck.postMessage(JSON.stringify({ type: "site", site, pause: CFG.site_leave === "pause", rect: { x: r.left, y: r.top, w: r.width, h: r.height },
    radius: parseFloat(css.borderTopLeftRadius) || 24, card: getComputedStyle(document.documentElement).getPropertyValue("--card-rgb").trim().replace(/\s/g, "") }));
}
// Banners up go where they can be seen; one that dropped by beside a site comes back once it's closed.
function siteMoved() {
  clearTimeout(asideT);
  if (!siteOpen) asideQuiet = "";
  else if (notifyNow && !$("notify").hidden) { const key = notifyNow.plugin + "|" + notifyNow.id; asideT = setTimeout(() => { if (siteOpen) { asideQuiet = key; hideBanner($("notify")); } }, ASIDE_MS); }
  placeBanners(); setTimeout(pollAlerts, 200);
}
function closeSite() { siteOpen = null; siteMoved(); dropSiteFeed(); window.webkit?.messageHandlers?.edgedeck?.postMessage(JSON.stringify({ type: "site_close" })); }
function goHome() {
  if (peek) { endPeek(); return; }  // a quick look ends back at the site, which isn't closed
  closeSite();
  if (gridEditing) setGridEditing(false);
  if (openPlugin) closePluginView();
  if (!$("sys-slot").hidden) closeSystemView();
  showCenterPage(0);
}
/* ── apps page: favourites first, then the user's own order; hold a tile to rearrange (like a phone) ── */
const SYSTEM_TILE = { id: "system", name: "System monitor", description: "CPU, GPU, memory, disks and network" };
let gridEditing = false;
function orderedTiles() {
  const all = [SYSTEM_TILE, ...PLUGINS], favs = CFG.plugin_favs || [], order = CFG.plugin_order || [];
  const pos = (p) => { const i = order.indexOf(p.id); return i < 0 ? 1000 + all.indexOf(p) : i; };
  return all.slice().sort((a, b) => (favs.includes(b.id) - favs.includes(a.id)) || pos(a) - pos(b));
}
const HOME_IC = '<svg viewBox="0 0 24 24"><path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>';
const STAR = '<svg viewBox="0 0 24 24"><path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/></svg>';
function drawPluginGrid() {
  const favs = CFG.plugin_favs || [];
  $("plug-grid").innerHTML = orderedTiles().map((p) => `<div class="plug-tile ${favs.includes(p.id) ? "is-fav" : ""}" data-id="${esc(p.id)}" role="button">` +
    (p.id === "system" ? `<svg class="sys-ico" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4M7 12l3-3 2 2 4-4"/></svg>` : pluginIcon(p)) +
    `<button class="fav" aria-label="Favourite">${STAR}</button><b>${esc(p.name)}</b><span>${esc(p.description)}</span>` +
    (p.id === (homeId || "system") ? `<i class="is-main">${HOME_IC}Main view</i>` : `<button class="set-main">${HOME_IC}Make main view</button>`) + `</div>`).join("");
  $("plug-grid").querySelectorAll(".plug-tile").forEach(wireTile);
  if (window.webkit?.messageHandlers?.edgedeck) {  // in the app (not in a browser): the way to more plugins
    $("plug-grid").insertAdjacentHTML("beforeend", `<button type="button" class="plug-add"><svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg><b>Add plugins</b><span>Opens Settings on your main screen</span></button>`);
    $("plug-grid").lastElementChild.addEventListener("click", () => {
      if (!cSwiped && !gridEditing) window.webkit.messageHandlers.edgedeck.postMessage(JSON.stringify({ type: "settings", at: "plugins" }));
    });
  }
}
function openTile(id) {
  if (id === "system") openSystemView();
  else if (id === homeId) showCenterPage(0);  // already the main view
  else openPluginView(id);
}
async function saveGrid(patch) {
  Object.assign(CFG, patch);
  try { const r = await post("/api/plugin-layout", patch); if (r.rev !== undefined && LAYOUT) LAYOUT.rev = r.rev; } catch {}
}
function toggleFav(id) {
  const favs = CFG.plugin_favs || [];
  saveGrid({ plugin_favs: favs.includes(id) ? favs.filter((x) => x !== id) : [...favs, id] });
  drawPluginGrid();
}
function setGridEditing(on) {
  gridEditing = on;
  $("plug-grid").classList.toggle("editing", on);
  $("grid-done").hidden = !on;
}
$("grid-done").addEventListener("click", () => setGridEditing(false));
function flip(grid, mutate) {  // move tiles in the page, then let the others glide to their new places
  const tiles = [...grid.children], before = new Map(tiles.map((t) => [t, t.getBoundingClientRect()]));
  mutate();
  tiles.forEach((t) => {
    if (t.classList.contains("dragging")) return;
    const a = before.get(t), b = t.getBoundingClientRect();
    if (!a || (a.left === b.left && a.top === b.top)) return;
    t.style.transition = "none"; t.style.translate = `${a.left - b.left}px ${a.top - b.top}px`;
    requestAnimationFrame(() => { t.style.transition = "translate .22s cubic-bezier(.2,.8,.2,1)"; t.style.translate = "0 0"; });
  });
}
function wireTile(t) {
  const grid = $("plug-grid");
  let timer = null, drag = null, x0 = 0, y0 = 0, moved = false;
  t.querySelector(".fav").addEventListener("click", (e) => { e.stopPropagation(); if (!cSwiped) toggleFav(t.dataset.id); });
  const main = t.querySelector(".set-main");
  if (main) {
    main.addEventListener("pointerdown", (e) => e.stopPropagation());
    main.addEventListener("click", async (e) => {  // the panel starts on this one from now on
      e.stopPropagation();
      main.textContent = "Setting…";
      try { await post("/api/plugin-layout", { home_screen: t.dataset.id }); } catch {}
      location.reload();
    });
  }
  t.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".fav, .set-main")) return;
    x0 = e.clientX; y0 = e.clientY; moved = false;
    const start = () => {
      setGridEditing(true);
      const r = t.getBoundingClientRect();
      drag = { dx: e.clientX - r.left, dy: e.clientY - r.top, id: e.pointerId };
      t.classList.add("dragging");
      try { t.setPointerCapture(e.pointerId); } catch {}
    };
    if (gridEditing) start(); else timer = setTimeout(start, 450);
  });
  t.addEventListener("pointermove", (e) => {
    if (Math.abs(e.clientX - x0) > 10 || Math.abs(e.clientY - y0) > 10) { moved = true; if (!drag) { clearTimeout(timer); timer = null; } }
    if (!drag) return;
    const slot = () => { const g = t.getBoundingClientRect(), cur = t.style.translate.split(" ").map(parseFloat); return { left: g.left - (cur[0] || 0), top: g.top - (cur[1] || 0) }; };
    let s0 = slot();
    t.style.transition = "none";
    t.style.translate = `${e.clientX - drag.dx - s0.left}px ${e.clientY - drag.dy - s0.top}px`;
    // which tile is under the finger? take its place
    t.style.pointerEvents = "none";
    const under = document.elementFromPoint(e.clientX, e.clientY)?.closest(".plug-tile");
    t.style.pointerEvents = "";
    if (under && under !== t && under.parentElement === grid) {
      const tiles = [...grid.children], from = tiles.indexOf(t), to = tiles.indexOf(under);
      flip(grid, () => grid.insertBefore(t, to > from ? under.nextSibling : under));
      s0 = slot();
      t.style.translate = `${e.clientX - drag.dx - s0.left}px ${e.clientY - drag.dy - s0.top}px`;
    }
    const g = grid.getBoundingClientRect();  // near the top or bottom edge: scroll
    if (e.clientY > g.bottom - 30) grid.scrollTop += 12; else if (e.clientY < g.top + 30) grid.scrollTop -= 12;
  });
  const end = () => {
    clearTimeout(timer);
    const wasTap = !drag && timer !== null && !moved && !gridEditing;
    timer = null;
    if (drag) {
      drag = null;
      t.classList.remove("dragging");
      t.style.transition = "translate .2s ease"; t.style.translate = "0 0";
      saveGrid({ plugin_order: [...grid.querySelectorAll(".plug-tile")].map((x) => x.dataset.id) });
      setTimeout(drawPluginGrid, 250);  // favourites stay first
    } else if (wasTap && !cSwiped) openTile(t.dataset.id);
  };
  t.addEventListener("pointerup", end);
  t.addEventListener("pointercancel", () => { clearTimeout(timer); timer = null; if (drag) end(); });
  t.addEventListener("contextmenu", (e) => e.preventDefault());
}
// the plugin on the main view: tell it whether it's on screen (its timers wait while it isn't)
let homeShown = null;
function syncHomeVisible() {
  const on = !!homeId && cPage === 0 && !siteOpen;
  if (on === homeShown || !homeId) return;
  homeShown = on;
  $("home-frame").contentWindow?.postMessage({ edgedeck: "visible", on }, "*");
}
setInterval(syncHomeVisible, 1000);
function showCenterPage(i) {
  setTimeout(syncHomeVisible, 0);
  cPage = Math.max(0, Math.min(CPAGES.length - 1, i));
  $("ctrack").style.transform = `translateX(-${cPage * 100}%)`;
  dots($("cpager-dots"), CPAGES.length, cPage);
}
function pluginIcon(p) {  // the real app icon when the plugin names one, else its own
  const own = p.icon ? `/plugins/${encodeURIComponent(p.id)}/${encodeURIComponent(p.icon)}` : "";
  if (p.icon_desktop) return `<img src="${iconUrl("desktop:" + p.icon_desktop)}" alt="" data-miss="remove"${own ? ` data-else="${own}"` : ""}>`;
  return own ? `<img src="${own}" alt="">` : "";
}
async function setupPlugins() {
  let list = [];
  try { list = (await fetch("/api/plugins").then((r) => r.json())).filter((p) => p.enabled); } catch {}
  PLUGINS = list;
  setupHome();
  CPAGES = list.length ? [homeId || "system", "apps"] : ["system"];
  $("apps-page").hidden = !list.length;
  drawPluginGrid();
  goHome();
  const [want, extra] = (new URLSearchParams(location.hash.slice(1)).get("open") || "").split(":");  // developer aid, see app.py
  if (want && list.some((p) => p.id === want)) { showCenterPage(1); openPluginView(want, extra); if (extra === "pin") setPinned(true); }
  if (want === "apps" && list.length) showCenterPage(1);
  if (want === "system" && list.length) { showCenterPage(1); openSystemView(); }
  if (want === "devices") setTimeout(() => showSidePage(PAGES.indexOf("devices")), 300);
  if (want === "site") setTimeout(() => openSite(extra, extra), 1500);  // e.g. site:claude
  if (want === "power") showPower(extra || "shutdown");  // shows the screen only, sends nothing
}
function openPluginView(id, start) {  // start: what the plugin opens with (not `extra`, the page beside the player)
  openPlugin = id;
  setTimeout(() => { syncExtraPage(id === "spotify" && !!extra.lyr); renderExtra(); pollMedia(); }, 0);  // Spotify with a song on: its lyrics
  $("plug-x").hidden = !STOPPABLE.includes(id);
  $("plug-frame").src = `/plugins/${encodeURIComponent(id)}/index.html` + (start ? "#" + encodeURIComponent(start) : "");
  $("plug-home").hidden = true; $("plug-view").hidden = false;
}
// Pin: what's open in the middle stays there (no going back to the main view) until you unpin or close it.
let pinned = false;
function setPinned(on) {
  pinned = on;
  $("cpager").classList.toggle("pinned", on);
}
document.querySelectorAll("[data-pin]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); setPinned(!pinned); }));
function leavePluginView() {  // just the middle: the card beside the player stays as it is
  setPinned(false);
  openPlugin = null;
  $("plug-x").hidden = true;
  $("plug-frame").src = "about:blank";
  $("plug-view").hidden = true; $("plug-home").hidden = false;
  pollReminders();  // a reminder may have been added or removed
}
function closePluginView() {
  // back to the player beside it (not during a quick look: the site's chat stays)
  leavePluginView();  // first: the lyrics page goes only once Spotify is no longer open
  if (!peek) extra.site = null;
  if (peek || PAGES.includes("extra")) syncExtraPage(false);
}
$("plug-back").addEventListener("click", closePluginView);
// ✕: stop it and leave (Spotify pauses; YouTube and Kick have their own ✕ on the site's bar, see app.py)
const STOPPABLE = ["spotify"];
$("plug-x").addEventListener("click", async () => {
  const id = openPlugin;
  closePluginView();
  if (id === "spotify") post("/api/plugin/spotify/control", { cmd: "pause" }).catch(() => {});
});
// Calls from the open plugin's frame. The plugin id comes from which frame is open, not from the message.
window.addEventListener("message", async (e) => {
  if (!e.data) return;
  const isHome = homeId && e.source === $("home-frame").contentWindow;
  const frame = isHome ? $("home-frame") : $("plug-frame");
  if (!isHome && (!openPlugin || e.source !== frame.contentWindow)) return;
  if (e.data.edgedeck === "activity") { lastTouch = Date.now(); return; }
  if (e.data.edgedeck === "hello") { frame.contentWindow.postMessage({ edgedeck: "theme", vars: edgedeckThemeVars(CFG.theme, CFG), icons: PICS.icon }, "*"); if (isHome) { homeShown = null; syncHomeVisible(); } return; }
  if (e.data.edgedeck === "swipe") { if (isHome && cPage === 0 && e.data.dir === "left" && CPAGES.length > 1) showCenterPage(1); return; }
  if (e.data.edgedeck === "close") { if (!isHome) closePluginView(); return; }
  if (e.data.edgedeck === "site") { openSite(isHome ? homeId : openPlugin, e.data.site); return; }
  if (e.data.edgedeck !== "call") return;
  const pid = isHome ? homeId : openPlugin, { seq, action, payload } = e.data;
  let reply;
  try {
    if (!/^[a-z0-9_-]{1,40}$/i.test(String(action))) throw new Error("bad action");
    const r = await post(`/api/plugin/${encodeURIComponent(pid)}/${encodeURIComponent(action)}`, payload || {});
    reply = r.ok ? { ok: true, result: r.result } : { ok: false, error: r.error };
  } catch (err) { reply = { ok: false, error: String(err.message || err) }; }
  if (isHome ? homeId === pid : openPlugin === pid) frame.contentWindow.postMessage({ edgedeck: "reply", seq, ...reply }, "*");
  if ((pid === "reminders" && action !== "list") || (pid === "calendar" && ["add", "remove"].includes(action))) pollReminders();  // added or deleted: update the clock list now
});
let cSwiped = false;
(() => {
  const pager = $("cpager");
  let x0 = null, y0 = null;
  let top = false;
  pager.addEventListener("pointerdown", (e) => { x0 = e.clientX; y0 = e.clientY; cSwiped = false; top = e.clientY - pager.getBoundingClientRect().top < 140; });
  pager.addEventListener("pointerup", (e) => {
    if (x0 == null) return;
    const dx = e.clientX - x0, dy = e.clientY - y0;
    x0 = null;
    if (peek && top && dy > 50 && dy > Math.abs(dx) * 1.5) { cSwiped = true; endPeek(); setTimeout(() => { cSwiped = false; }, 50); return; }
    if (!openPlugin && !gridEditing && $("sys-slot").hidden && CPAGES.length > 1 && Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(dy) * 1.5) {
      cSwiped = true; showCenterPage(cPage + (dx < 0 ? 1 : -1)); setTimeout(() => { cSwiped = false; }, 50);
    }
  });
  pager.addEventListener("click", (e) => { if (cSwiped) { e.stopPropagation(); e.preventDefault(); } }, true);
})();

/* ───────── back to the main view after a while without touches ───────── */
let lastTouch = Date.now();
["pointerdown", "keydown", "wheel"].forEach((n) => document.addEventListener(n, () => { lastTouch = Date.now(); }, { passive: true, capture: true }));
setInterval(() => {
  const secs = CFG.idle_home ?? 60;
  if (!secs || Date.now() - lastTouch < secs * 1000) return;
  if (!$("alert").hidden || !$("notify").hidden || !$("power").hidden) return;  // leave popups alone
  if (sidePage !== 0 && PAGES[sidePage] !== "extra") showSidePage(0);  // lyrics, comments and chat stay
  if (pinned || siteOpen || SITE_ONLY.includes(openPlugin)) return;  // pinned, or a website (YouTube, Kick, Discord): it stays
  if (openPlugin || cPage !== 0 || !$("sys-slot").hidden) goHome();
}, 2000);

/* ───────── hide the cursor (touch screen) ───────── */
let cursorTimer;
document.addEventListener("pointermove", () => {
  document.body.classList.remove("hide-cursor");
  clearTimeout(cursorTimer);
  cursorTimer = setTimeout(() => document.body.classList.add("hide-cursor"), 2500);
});

/* ───────── start ───────── */
(async function init() {
  await loadPics();
  try { CFG = { ...CFG, ...(await fetch("/api/config").then((r) => r.json())) }; } catch {}
  try { LAYOUT = await fetch("/api/layout").then((r) => r.json()); buildButtons(LAYOUT); } catch {}
  const root = document.documentElement.style;
  Object.entries(edgedeckThemeVars(CFG.theme, CFG)).forEach(([k, v]) => root.setProperty(k, v));
  const css = getComputedStyle(document.documentElement);
  cpuSpark = new Spark($("cpu-spark"), css.getPropertyValue("--cpu").trim());
  gpuSpark = new Spark($("gpu-spark"), css.getPropertyValue("--gpu").trim());
  ramSpark = new Spark($("ram-spark"), css.getPropertyValue("--ram").trim());
  document.body.classList.add("hide-cursor");
  if (!CFG.moving_background) document.body.classList.add("calm");
  const alpha = Math.max(0, Math.min(100, CFG.card_opacity ?? 80)) / 100;
  document.documentElement.style.setProperty("--card-a", alpha);
  document.documentElement.style.setProperty("--tint", { none: 0, strong: 1.8 }[CFG.card_tint] ?? 1);
  document.body.classList.toggle("see-through", alpha < 0.45);
  if (CFG.card_blur) document.body.classList.add("blur");
  if (CFG.card_dots === false) document.body.classList.add("no-dots");
  if (CFG.background_wallpaper) showWallpaper(CFG.background_wallpaper);
  else if (CFG.background_image) {
    const im = new Image();
    im.onload = () => { $("bg-img").style.backgroundImage = `url("${im.src}")`; document.querySelector(".bg").classList.add("has-img"); document.body.classList.add("has-img"); };
    im.src = /^https?:/.test(CFG.background_image) ? CFG.background_image : `/api/background?k=${PICS.picture}`;
  }

  setupPager();
  setupPlugins();
  tickClock(); setInterval(tickClock, 1000);
  pollStats(); setInterval(pollStats, 1000);
  pollMedia(); setInterval(pollMedia, 1500);
  setInterval(tickProgress, 500);
  loadWeather(); setInterval(loadWeather, 15 * 60 * 1000);
  pollState(); setInterval(pollState, 3000);
  pollAlerts(); setInterval(pollAlerts, 5000);
  pollReminders(); setInterval(pollReminders, 20000); setInterval(renderReminders, 1000);
  window.addEventListener("resize", () => { cpuSpark.draw(); gpuSpark.draw(); ramSpark.draw(); });
  // reload once a day so a page left open for weeks stays fresh
  setTimeout(() => location.reload(), 24 * 3600 * 1000);
})();

// A Wallpaper Engine wallpaper behind everything: a video loops muted, a web one runs in a locked frame
// (its own origin, no access to EdgeDeck), a scene shows its preview (it needs Wallpaper Engine itself).
async function showWallpaper(id) {
  let w;
  try { w = ((await fetch("/api/wallpapers").then((r) => r.json())).items || []).find((x) => x.id === id); } catch (e) { return; }
  if (!w) return;
  const box = $("bg-img"), url = (rel) => wallpaperUrl(w.id, rel);
  const done = () => { document.querySelector(".bg").classList.add("has-img"); document.body.classList.add("has-img"); };
  if (w.shows === "video") {
    const v = document.createElement("video");
    Object.assign(v, { src: url(w.file), muted: true, loop: true, autoplay: true, playsInline: true });
    v.className = "bg-media"; v.oncanplay = done; box.appendChild(v); v.play().catch(() => {});
    // no need to decode video while the panel is off
    document.addEventListener("visibilitychange", () => document.hidden ? v.pause() : v.play().catch(() => {}));
  } else if (w.shows === "page") {
    const f = document.createElement("iframe");
    f.className = "bg-media"; f.setAttribute("sandbox", "allow-scripts"); f.setAttribute("tabindex", "-1");
    f.src = url(w.file); f.onload = done; box.appendChild(f);
  } else if (w.preview) {
    const im = new Image();
    im.onload = () => { box.style.backgroundImage = `url("${im.src}")`; done(); };
    im.src = url(w.preview);
  }
}
