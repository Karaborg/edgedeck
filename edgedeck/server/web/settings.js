"use strict";
const $ = (id) => document.getElementById(id);
const TOKEN = new URLSearchParams(location.hash.slice(1)).get("token") || "";
// Reads that return your own data (config, notifications, media…) need the token too: add it to every
// request to the service, so other programs and other accounts on this computer can't read them.
{ const f = window.fetch.bind(window);
  window.fetch = (url, opt = {}) => typeof url === "string" && url.startsWith("/api/")
    ? f(url, { ...opt, headers: { "X-EdgeDeck-Token": TOKEN, ...(opt.headers || {}) } }) : f(url, opt); }

const HOST = window.EDGEDECK || {};        // injected by the EdgeDeck app: { monitors, firstRun }
const tell = (msg) => window.webkit?.messageHandlers?.edgedeck?.postMessage(JSON.stringify(msg));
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
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const GB = 1024 ** 3;

let cfg = {}, catalog = {}, installed = [], macros = [], dirty = false;
const markDirty = () => { dirty = true; status("Unsaved changes"); };
function status(t, cls = "") { const s = $("status"); s.textContent = t; s.className = "status " + cls; }

/* ---------- touch screen ---------- */
function renderScreens() {
  const mons = HOST.monitors || [];
  const opts = mons.map((m) => ({ id: m.connector, title: m.model || m.connector, sub: `${m.connector} · ${m.width}×${m.height}` }));
  if (cfg.screen && !opts.some((o) => o.id === cfg.screen)) opts.push({ id: cfg.screen, title: cfg.screen, sub: "not connected" });
  opts.push({ id: "", title: "Don't show the panel", sub: "Pick a screen later" });
  $("screens").innerHTML = opts.map((o) => `<button class="choice${o.id === (cfg.screen || "") ? " on" : ""}" data-id="${esc(o.id)}"><b>${esc(o.title)}</b><small>${esc(o.sub)}</small></button>`).join("");
  $("screens").querySelectorAll(".choice").forEach((b) => b.onclick = () => { cfg.screen = b.dataset.id; renderScreens(); setRatio(); markDirty(); });
  // warn when the panel would cover the monitor people work on
  const area = (m) => m.width * m.height, chosen = mons.find((m) => m.connector === cfg.screen);
  const biggest = mons.length > 1 && chosen && mons.every((m) => area(chosen) >= area(m));
  $("screen-warn").hidden = !biggest;
  if (biggest) $("screen-warn").textContent = `${chosen.model || chosen.connector} is your biggest screen. The panel will cover all of it, and your other windows ` +
    `can't be used there while EdgeDeck runs. If you have a small touch screen, pick that one instead.`;
}

/* ---------- app buttons ---------- */
const appName = (a) => a.name || installed.find((x) => x.desktop === a.desktop)?.name || a.desktop;
const MAX_APPS = 8;
function renderApps() {
  const el = $("apps");
  $("app-search").disabled = cfg.apps.length >= MAX_APPS;
  $("app-search").placeholder = cfg.apps.length >= MAX_APPS ? `All ${MAX_APPS} app buttons are used. Remove one to add another.`
    : `Add an app (${cfg.apps.length}/${MAX_APPS}): type to search your installed apps…`;
  if (!cfg.apps.length) { el.innerHTML = `<li class="empty">No app buttons yet. Search below to add some.</li>`; return; }
  el.innerHTML = cfg.apps.map((a, i) => `<li><img src="${iconUrl("desktop:" + a.desktop)}" alt="" data-miss="hide">` +
    `<span class="name">${esc(appName(a))}</span><span class="tag">${esc(a.desktop)}</span>` +
    `<button class="icon" data-mv="${i},-1" title="Move up">↑</button><button class="icon" data-mv="${i},1" title="Move down">↓</button>` +
    `<button class="icon" data-rm="${i}" title="Remove">✕</button></li>`).join("");
  el.querySelectorAll("[data-mv]").forEach((b) => b.onclick = () => { const [i, d] = b.dataset.mv.split(",").map(Number); move(cfg.apps, i, d); renderApps(); markDirty(); });
  el.querySelectorAll("[data-rm]").forEach((b) => b.onclick = () => { cfg.apps.splice(+b.dataset.rm, 1); renderApps(); markDirty(); });
}
function move(arr, i, d) { const j = i + d; if (j < 0 || j >= arr.length) return; [arr[i], arr[j]] = [arr[j], arr[i]]; }

function searchApps() {
  const q = $("app-search").value.trim().toLowerCase(), box = $("app-results");
  if (!q) { box.classList.remove("show"); return; }
  const hits = installed.filter((a) => (a.name + " " + a.desktop + " " + a.comment).toLowerCase().includes(q)).slice(0, 40);
  box.innerHTML = hits.length ? hits.map((a) => `<button data-d="${esc(a.desktop)}"><img src="${iconUrl("desktop:" + a.desktop)}" alt="" data-miss="hide">` +
    `<span>${esc(a.name)}</span><small>${esc(a.comment).slice(0, 60)}</small></button>`).join("") : `<div class="empty" style="padding:10px 12px">No matching apps</div>`;
  box.classList.add("show");
  box.querySelectorAll("button").forEach((b) => b.onclick = () => {
    if (cfg.apps.length >= MAX_APPS) { status(`The panel fits ${MAX_APPS} app buttons. Remove one first.`, "err"); return; }
    if (!cfg.apps.some((a) => a.desktop === b.dataset.d)) cfg.apps.push({ desktop: b.dataset.d });
    $("app-search").value = ""; box.classList.remove("show"); renderApps(); markDirty();
  });
}

/* ---------- quick actions ---------- */
const isHold = (a) => typeof a === "string" ? (cfg.action_hold && a in cfg.action_hold ? !!cfg.action_hold[a] : !!catalog[a]?.hold) : !!a.hold;
const actLabel = (a) => typeof a === "string" ? (catalog[a]?.label || a)
  : a.macro ? "Macro: " + (macros.find((m) => m.id === a.macro)?.label || a.label || "deleted button") : (a.label || "Custom");
function renderActions() {
  const el = $("actions");
  el.innerHTML = cfg.actions.length ? cfg.actions.map((a, i) => `<li><span class="name">${esc(actLabel(a))}</span>` +
    (typeof a === "string" || a.macro ? "" : `<span class="tag">${esc(a.command)}</span>`) +
    `<select data-hold="${i}" title="Tap: works at a touch. Hold: needs a 1-second press, so a stray touch does nothing.">` +
    `<option value="tap"${isHold(a) ? "" : " selected"}>Tap</option><option value="hold"${isHold(a) ? " selected" : ""}>Hold 1 s</option></select>` +
    `<button class="icon" data-mv="${i},-1">↑</button><button class="icon" data-mv="${i},1">↓</button><button class="icon" data-rm="${i}">✕</button></li>`).join("")
    : `<li class="empty">No quick actions.</li>`;
  el.querySelectorAll("[data-mv]").forEach((b) => b.onclick = () => { const [i, d] = b.dataset.mv.split(",").map(Number); move(cfg.actions, i, d); renderActions(); markDirty(); });
  el.querySelectorAll("[data-rm]").forEach((b) => b.onclick = () => { cfg.actions.splice(+b.dataset.rm, 1); renderActions(); markDirty(); });
  el.querySelectorAll("[data-hold]").forEach((s) => s.onchange = () => {
    const a = cfg.actions[+s.dataset.hold], hold = s.value === "hold";
    if (typeof a !== "string") a.hold = hold;
    else {
      cfg.action_hold = cfg.action_hold || {};
      if (hold === !!catalog[a]?.hold) delete cfg.action_hold[a]; else cfg.action_hold[a] = hold;  // only store changes
    }
    markDirty();
  });
  const missing = Object.keys(catalog).filter((k) => !cfg.actions.includes(k) && catalog[k].available !== false);
  const mine = macros.filter((m) => !cfg.actions.some((a) => a && a.macro === m.id));
  $("action-add").innerHTML = missing.map((k) => `<button data-add="${k}">+ ${esc(catalog[k].label)}</button>`).join("") +
    mine.map((m) => `<button data-macro="${esc(m.id)}" class="macro-add"><i style="background:${esc(m.color)}"></i>+ ${esc(m.label)}</button>`).join("");
  $("action-add").querySelectorAll("[data-add]").forEach((b) => b.onclick = () => { cfg.actions.push(b.dataset.add); renderActions(); markDirty(); });
  $("action-add").querySelectorAll("[data-macro]").forEach((b) => b.onclick = () => {
    const m = macros.find((x) => x.id === b.dataset.macro);
    cfg.actions.push({ id: "macro", macro: m.id, label: m.label, hold: false }); renderActions(); markDirty();
  });
}
$("c-add").onclick = () => {
  const label = $("c-label").value.trim(), command = $("c-cmd").value.trim();
  if (!label || !command) return;
  cfg.actions.push({ id: "custom", label, command, icon: "terminal", hold: $("c-hold").checked });
  $("c-label").value = $("c-cmd").value = ""; $("c-hold").checked = false; renderActions(); markDirty();
};

/* ---------- weather ---------- */
let cityTimer;
function renderCity() {
  const w = cfg.weather || {};
  $("city-current").textContent = w.lat != null ? `Showing weather for ${w.name || `${w.lat}, ${w.lon}`}` : "No location set yet.";
}
$("city").addEventListener("input", () => {
  clearTimeout(cityTimer);
  const q = $("city").value.trim(), box = $("city-results");
  if (q.length < 2) { box.classList.remove("show"); return; }
  cityTimer = setTimeout(async () => {
    try {
      const r = await fetch(`https://geocoding-api.open-meteo.com/v1/search?count=8&language=en&name=${encodeURIComponent(q)}`).then((r) => r.json());
      const res = r.results || [];
      box.innerHTML = res.length ? res.map((c, i) => `<button data-i="${i}"><span>${esc(c.name)}</span><small>${esc([c.admin1, c.country].filter(Boolean).join(", "))}</small></button>`).join("")
        : `<div class="empty" style="padding:10px 12px">No places found</div>`;
      box.classList.add("show");
      box.querySelectorAll("button").forEach((b) => b.onclick = () => {
        const c = res[+b.dataset.i];
        cfg.weather = { name: c.name, lat: c.latitude, lon: c.longitude };
        $("city").value = ""; box.classList.remove("show"); renderCity(); markDirty();
      });
    } catch { box.innerHTML = `<div class="empty" style="padding:10px 12px">Can't reach the weather service</div>`; box.classList.add("show"); }
  }, 300);
});

/* ---------- disks ---------- */
async function renderDisks() {
  const mounts = await fetch("/api/mounts").then((r) => r.json()).catch(() => []);
  const chosen = new Map((cfg.disks || []).map((d) => [d.path, d.label]));
  const useDefault = !(cfg.disks || []).length;
  $("disks").innerHTML = mounts.map((m, i) => `<div class="item"><input type="checkbox" data-i="${i}" ${useDefault || chosen.has(m.path) ? "checked" : ""}>` +
    `<span class="sub">${esc(m.path)} · ${Math.round(m.total / GB)} GB</span><input type="text" maxlength="12" data-l="${i}" value="${esc((chosen.get(m.path) || "").slice(0, 12))}" placeholder="Name"></div>`).join("")
    || `<div class="empty">No disks found.</div>`;
  const defName = (p) => p === "/" ? "System" : /^\/(var\/)?home\/[^/]+$/.test(p) ? "Home" : p.split("/").filter(Boolean).pop() || p;
  mounts.forEach((m, i) => { document.querySelector(`[data-l="${i}"]`).placeholder = defName(m.path); });
  const update = (dirty = true) => {
    cfg.disks = mounts.map((m, i) => ({ path: m.path, label: document.querySelector(`[data-l="${i}"]`).value.trim() || defName(m.path),
      on: document.querySelector(`[data-i="${i}"]`).checked })).filter((d) => d.on).map(({ path, label }) => ({ path, label }));
    if (dirty) markDirty();
  };
  if (useDefault && mounts.length) update(false);  // save exactly what's ticked, not "default"
  $("disks").querySelectorAll("input").forEach((e) => e.addEventListener("input", () => update()));
}

/* ---------- devices ---------- */
const KIND_NAMES = { mouse: "Mouse", keyboard: "Keyboard", headset: "Headset", headphones: "Headphones", gamepad: "Gamepad",
  phone: "Phone", tablet: "Tablet", speaker: "Speaker", watch: "Watch", laptop: "Laptop", pen: "Pen", touchpad: "Touchpad",
  remote: "Remote", media: "Media player", bluetooth: "Other" };
async function renderDevicesList() {
  const devs = await fetch("/api/devices").then((r) => r.json()).catch(() => []);
  cfg.device_names = cfg.device_names || {}; cfg.device_kinds = cfg.device_kinds || {}; cfg.hidden_devices = cfg.hidden_devices || [];
  $("devices").innerHTML = devs.map((d, i) => `<div class="item"><input type="checkbox" data-show="${i}" ${cfg.hidden_devices.includes(d.id) ? "" : "checked"} title="Show on the panel">` +
    `<span class="sub">${esc(d.name)} · ${d.percent ?? "?"}%</span>` +
    `<input type="text" maxlength="16" data-name="${i}" value="${esc(cfg.device_names[d.id] || "")}" placeholder="${esc(d.name.slice(0, 16))}">` +
    `<select data-kind="${i}">${Object.entries(KIND_NAMES).map(([k, n]) => `<option value="${k}"${(cfg.device_kinds[d.id] || d.kind) === k ? " selected" : ""}>${n}</option>`).join("")}</select></div>`).join("")
    || `<div class="empty">No devices with a battery are connected right now. They appear here when they connect.</div>`;
  devs.forEach((d, i) => {
    document.querySelector(`[data-show="${i}"]`).onchange = (e) => {
      cfg.hidden_devices = cfg.hidden_devices.filter((x) => x !== d.id);
      if (!e.target.checked) cfg.hidden_devices.push(d.id);
      markDirty();
    };
    document.querySelector(`[data-name="${i}"]`).oninput = (e) => {
      if (e.target.value.trim()) cfg.device_names[d.id] = e.target.value.trim(); else delete cfg.device_names[d.id];
      markDirty();
    };
    document.querySelector(`[data-kind="${i}"]`).onchange = (e) => {
      if (e.target.value !== d.kind) cfg.device_kinds[d.id] = e.target.value; else delete cfg.device_kinds[d.id];
      markDirty();
    };
  });
}
function bindPages() {
  const pages = cfg.side_pages || ["media", "devices"];
  $("page-media").checked = pages.includes("media"); $("page-devices").checked = pages.includes("devices");
  const upd = (e) => {
    if (!$("page-media").checked && !$("page-devices").checked) e.target.checked = true;  // keep at least one
    cfg.side_pages = ["media", "devices"].filter((p) => $("page-" + p).checked); markDirty();
  };
  $("page-media").onchange = upd; $("page-devices").onchange = upd;
  const lb = $("low_battery");
  lb.value = cfg.low_battery ?? 20; $("low-v").textContent = lb.value + "%";
  lb.oninput = () => { cfg.low_battery = +lb.value; $("low-v").textContent = lb.value + "%"; markDirty(); };
  $("disk_order").value = cfg.disk_order || "config";
  $("disk_order").onchange = () => { cfg.disk_order = $("disk_order").value; markDirty(); };
}

/* ---------- plugins ---------- */
let plugs = [], plugCat = "";
const plugBars = {};  // the ones being added right now: their bar stays when the list is drawn again
const plugIcon = (p) => {
  const own = p.icon ? `/plugins/${encodeURIComponent(p.id)}/${encodeURIComponent(p.icon)}` : "";
  return p.icon_desktop ? `<img src="${iconUrl("desktop:" + p.icon_desktop)}" alt="" data-miss="hide" data-else="${own}">` : own ? `<img src="${own}" alt="">` : "";
};
const plugPerms = (p) => p.permissions.length ? `<details class="needs"><summary>What it needs</summary><ul>${p.permissions.map((x) => `<li>${esc(x.text)}</li>`).join("")}</ul></details>` : "";
async function renderPlugins() {
  plugs = await fetch("/api/plugins?all").then((r) => r.json()).catch(() => []);
  $("plug-search").oninput = drawMorePlugins;
  drawPlugins();
}
function drawPlugins() {
  const mine = plugs.filter((p) => p.enabled), favs = cfg.plugin_favs || [];
  $("plug-count").textContent = mine.length || "";
  $("plugins").innerHTML = mine.map((p) => `<div class="item plugin">${plugIcon(p)}<div class="grow"><b>${esc(p.name)}</b><div class="sub">${esc(p.description)}</div></div>` +
    `<button type="button" class="star ${favs.includes(p.id) ? "on" : ""}" data-star="${esc(p.id)}" aria-pressed="${favs.includes(p.id)}" aria-label="Favourite: ${esc(p.name)}" title="Favourite: shown first on the panel">★</button>` +
    `<button type="button" class="ghost" data-unplug="${esc(p.id)}" aria-label="Remove ${esc(p.name)}">Remove</button></div>`).join("")
    || `<div class="empty">No plugins on your panel. Add some below.</div>`;
  $("plugins").querySelectorAll("[data-star]").forEach((b) => b.onclick = () => {
    const id = b.dataset.star, now = cfg.plugin_favs || [];
    cfg.plugin_favs = now.includes(id) ? now.filter((x) => x !== id) : [...now, id];
    b.classList.toggle("on", cfg.plugin_favs.includes(id)); b.setAttribute("aria-pressed", cfg.plugin_favs.includes(id)); markDirty();
  });
  $("plugins").querySelectorAll("[data-unplug]").forEach((b) => b.onclick = () => askRemove(plugs.find((p) => p.id === b.dataset.unplug)));
  drawMorePlugins();
  drawHomeChoices();
}
function drawMorePlugins() {
  const rest = plugs.filter((p) => !p.enabled), cats = [...new Set(rest.map((p) => p.category))].sort();
  if (plugCat && !cats.includes(plugCat)) plugCat = "";
  $("plug-cats").hidden = cats.length < 2;
  $("plug-cats").innerHTML = ["", ...cats].map((c) => `<button type="button" class="chip ${c === plugCat ? "on" : ""}" data-cat="${esc(c)}">${esc(c || "All")}</button>`).join("");
  $("plug-cats").querySelectorAll("button").forEach((b) => b.onclick = () => { plugCat = b.dataset.cat; drawMorePlugins(); });
  const q = $("plug-search").value.trim().toLowerCase();
  const found = rest.filter((p) => (!plugCat || p.category === plugCat) && (!q || `${p.name} ${p.description} ${p.category}`.toLowerCase().includes(q)))
    .sort((a, b) => b.suggested - a.suggested || a.name.localeCompare(b.name));
  $("plug-more").innerHTML = found.map((p) => `<div class="plug-card">${plugIcon(p)}<div class="grow"><b>${esc(p.name)}</b>` +
    `${p.suggested ? `<span class="fits">For an app you have</span>` : ""}<div class="sub">${esc(p.description)}</div>${plugPerms(p)}` +
    `${p.has_data ? `<button type="button" class="link" data-forget="${esc(p.id)}">Delete what it saved before</button>` : ""}</div>` +
    `<button type="button" class="primary" data-add="${esc(p.id)}" aria-label="Add ${esc(p.name)}">Add</button></div>`).join("")
    || `<div class="empty">${rest.length ? "No plugin matches your search." : "You've added every plugin."}</div>`;
  $("plug-more").querySelectorAll("[data-add]").forEach((b) => b.onclick = () => setPlugin(plugs.find((p) => p.id === b.dataset.add), true, false, b));
  $("plug-more").querySelectorAll("[data-add]").forEach((b) => plugBars[b.dataset.add] && b.replaceWith(plugBars[b.dataset.add]));
  $("plug-more").querySelectorAll("[data-forget]").forEach((b) => b.onclick = () => askRemove(plugs.find((p) => p.id === b.dataset.forget)));
}
/* The bar in place of "Add": each part fills when that step is really done (nothing is downloaded, so it's quick) */
function plugBar(id, button) {
  const bar = plugBars[id] = document.createElement("div");
  bar.className = "plug-bar"; bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-valuemin", 0); bar.setAttribute("aria-valuemax", 100);
  bar.innerHTML = "<div><span></span><b></b></div><i></i>";
  button.replaceWith(bar);
  let now = 0;
  return (to, text) => new Promise((done) => {
    bar.querySelector("span").textContent = text;
    const from = now, began = performance.now(), ms = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 280;
    const step = () => {
      const k = ms ? Math.min(1, (performance.now() - began) / ms) : 1;
      now = Math.round(from + (to - from) * k);
      bar.style.setProperty("--at", now / 100); bar.setAttribute("aria-valuenow", now); bar.querySelector("b").textContent = `${now}%`;
      if (k < 1) setTimeout(step, 16); else done();
    };
    step();
  });
}
async function setPlugin(p, on, forget, button) {
  const bar = on && button ? plugBar(p.id, button) : null;
  status(on ? `Adding ${p.name}…` : forget ? `Deleting what ${p.name} saved…` : `Removing ${p.name}…`);
  try {
    await bar?.(10, "Adding…");
    const r = await postJSON("/api/plugin-set", { id: p.id, on, forget });
    if (!r.ok) throw new Error(r.error);
    // this is saved already; other changes on this page still wait for Save
    cfg.plugins = { ...(cfg.plugins || {}), [p.id]: r.plugins[p.id] };
    if (!on) {
      cfg.plugin_favs = (cfg.plugin_favs || []).filter((x) => x !== p.id);
      if (cfg.home_screen === p.id) cfg.home_screen = "system";
    }
    if (bar) {
      await bar(40, "Starting…");
      const up = await postJSON("/api/plugin-ready", { id: p.id });
      if (!up.ok) throw new Error(up.error);
      await bar(75, "Loading…");
      if (!(await fetch(`/plugins/${encodeURIComponent(p.id)}/index.html`)).ok) throw new Error("its page is missing");
      await bar(100, "Ready");
      await new Promise((done) => setTimeout(done, 350));
    }
    const was = p.enabled;
    delete plugBars[p.id];
    p.enabled = on;
    if (r.forgotten) p.has_data = false; else if (was && !on) plugs = await fetch("/api/plugins?all").then((r) => r.json()).catch(() => plugs);
    if (p.id === "macros") macros = await fetch("/api/macros").then((r) => r.json()).catch(() => []);
    drawPlugins();
    if (p.id === "macros") renderActions();
    if (forget && !r.forgotten) status(`${p.name} is off your panel, but what it saved couldn't be deleted`, "err");
    else status((on ? `${p.name} is on your panel ✓` : was ? `${p.name} is off your panel ✓` : `Deleted what ${p.name} saved ✓`) + (dirty ? " (other changes aren't saved yet)" : ""), "ok");
  } catch (e) {
    delete plugBars[p.id];
    plugs = await fetch("/api/plugins?all").then((r) => r.json()).catch(() => plugs);  // it may be added all the same
    drawPlugins();
    status(`${on ? "Problem adding" : "Couldn't change"} ${p.name}: ${e.message}`, "err");
  }
}
function askRemove(p) {
  const d = $("plug-ask"), only = !p.enabled;  // only: it's off the panel, just what it saved is left
  d.querySelector("h2").textContent = only ? `Delete what ${p.name} saved?` : `Remove ${p.name} from your panel?`;
  $("plug-ask-text").textContent = only ? "Its settings, sign-ins and history on this computer. This can't be undone."
    : ["You can add it again any time.", p.on_remove].filter(Boolean).join(" ");
  $("plug-ask-row").hidden = only || !p.has_data;
  $("plug-ask-data").checked = false;
  $("plug-ask-yes").textContent = only ? "Delete" : "Remove";
  $("plug-ask-no").onclick = () => d.close();
  $("plug-ask-yes").onclick = () => { const forget = only || (p.has_data && $("plug-ask-data").checked); d.close(); setPlugin(p, false, forget); };
  d.showModal();
}
function drawHomeChoices() {
  const sel = $("home_screen");
  sel.innerHTML = `<option value="system">System monitor</option>` +
    plugs.filter((p) => p.enabled).map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("");
  sel.value = cfg.home_screen && [...sel.options].some((o) => o.value === cfg.home_screen) ? cfg.home_screen : "system";
  sel.onchange = () => { cfg.home_screen = sel.value; markDirty(); };
}
window.goTo = (id) => $("sec-" + id)?.scrollIntoView({ block: "start" });  // the panel's "Add plugins" opens this page here

/* ---------- audio outputs ---------- */
async function renderOutputs() {
  const outs = await fetch("/api/outputs").then((r) => r.json()).catch(() => []);
  const names = cfg.output_names || {};
  $("outputs").innerHTML = outs.map((o) => `<div class="item"><span class="sub">${esc(o.description)}</span><input type="text" data-sink="${esc(o.name)}" value="${esc(names[o.name] || "")}" placeholder="Short name"></div>`).join("")
    || `<div class="empty">No audio outputs found.</div>`;
  $("outputs").querySelectorAll("input").forEach((e) => e.addEventListener("input", () => {
    cfg.output_names = cfg.output_names || {};
    if (e.value.trim()) cfg.output_names[e.dataset.sink] = e.value.trim(); else delete cfg.output_names[e.dataset.sink];
    markDirty();
  }));
}

/* ---------- screenshot tool ---------- */
const TOOL_NAMES = { flameshot: "Flameshot", spectacle: "Spectacle", "gnome-screenshot": "GNOME Screenshot", ksnip: "ksnip" };
async function renderShotTool() {
  const have = await fetch("/api/screenshot-tools").then((r) => r.json()).catch(() => []);
  const cur = (cfg.screenshot_command || "").trim(), key = cur.toLowerCase().replace(/ /g, "-");
  const sel = $("shot-tool");
  sel.innerHTML = `<option value="">Automatic${have.length ? ` (${TOOL_NAMES[have[0]]})` : ""}</option>` +
    Object.keys(TOOL_NAMES).map((k) => `<option value="${k}"${have.includes(k) ? "" : " disabled"}>${TOOL_NAMES[k]}${have.includes(k) ? "" : " (not installed)"}</option>`).join("") +
    `<option value="__custom">Custom command…</option>`;
  const custom = cur && !(key in TOOL_NAMES);
  sel.value = custom ? "__custom" : key in TOOL_NAMES ? key : "";
  $("shot-cmd").hidden = !custom; $("shot-cmd").value = custom ? cur : "";
  sel.onchange = () => {
    $("shot-cmd").hidden = sel.value !== "__custom";
    cfg.screenshot_command = sel.value === "__custom" ? $("shot-cmd").value.trim() : sel.value;
    markDirty();
  };
  $("shot-cmd").oninput = () => { cfg.screenshot_command = $("shot-cmd").value.trim(); markDirty(); };
}

/* ---------- popup sound ---------- */
function bindSound() {
  const vol = $("alert_volume"), show = () => {
    if (cfg.alert_sound === undefined) cfg.alert_sound = true;
    $("alert_sound").checked = !!cfg.alert_sound;
    $("sound-row").classList.toggle("off", !cfg.alert_sound);
    vol.value = cfg.alert_volume ?? 60; $("alert-vol-v").textContent = vol.value + "%";
    const own = (cfg.alert_sound_file || "").split("/").pop();
    $("sound-name").textContent = own ? "Your sound (" + own.replace(/^custom-\d+/, "file") + ")" : "Built-in chime";
    $("sound-default").hidden = !own;
  };
  show();
  $("alert_sound").addEventListener("change", show);
  vol.oninput = () => { cfg.alert_volume = +vol.value; $("alert-vol-v").textContent = vol.value + "%"; markDirty(); };
  $("sound-test").onclick = () => postJSON("/api/chime", { test: true, alert_volume: cfg.alert_volume ?? 60, alert_sound_file: cfg.alert_sound_file || "" }).catch(() => {});
  $("sound-choose").onclick = () => $("sound-file").click();
  $("sound-default").onclick = () => { cfg.alert_sound_file = ""; show(); markDirty(); };
  $("sound-file").onchange = async () => {
    const file = $("sound-file").files[0];
    $("sound-file").value = "";
    if (!file) return;
    $("sound-msg").textContent = "";
    if (file.size > 3 << 20) { $("sound-msg").textContent = "Pick a sound file under 3 MB."; return; }
    try {
      const r = await fetch("/api/alert-sound", { method: "POST", headers: { "X-EdgeDeck-Token": TOKEN, "Content-Type": "application/octet-stream" }, body: file }).then((r) => r.json());
      if (!r.ok) throw new Error(r.error || "couldn't use that file");
      cfg.alert_sound_file = r.path; show(); markDirty();
      postJSON("/api/chime", { test: true, alert_volume: cfg.alert_volume ?? 60, alert_sound_file: r.path }).catch(() => {});
    } catch (e) { $("sound-msg").textContent = e.message; }
  };
}

/* ---------- simple fields ---------- */
const FIELDS = ["locale", "accent_cpu", "accent_gpu"];
const CHECKS = ["keep_windows_off_panel", "autostart", "moving_background", "card_dots", "card_blur", "alert_sound", "side_extra"];
function bindFields() {
  FIELDS.forEach((k) => { $(k).value = cfg[k] || ""; $(k).addEventListener("input", () => { cfg[k] = $(k).value.trim(); markDirty(); }); });
  CHECKS.forEach((k) => { $(k).checked = !!cfg[k]; $(k).addEventListener("change", () => { cfg[k] = $(k).checked; markDirty(); }); });
  $("card_tint").value = cfg.card_tint || "subtle";
  $("card_tint").addEventListener("change", () => { cfg.card_tint = $("card_tint").value; markDirty(); });
  const op = $("card_opacity");
  op.value = cfg.card_opacity ?? 80; $("card-op-v").textContent = op.value + "%";
  op.addEventListener("input", () => { cfg.card_opacity = +op.value; $("card-op-v").textContent = op.value + "%"; markDirty(); });
  const drawThemes = () => {
    $("themes").innerHTML = Object.entries(EDGEDECK_THEMES).map(([id, t]) =>
      `<button type="button" class="theme ${(cfg.theme || "aurora") === id ? "on" : ""}" data-id="${id}" style="--c1:${t.cpu};--c2:${t.gpu};--c3:${t.ram};--bgc:rgb(${t.card})">` +
      `<i></i><span>${esc(t.name)}</span></button>`).join("");
    $("themes").querySelectorAll(".theme").forEach((b) => b.onclick = () => {
      const t = EDGEDECK_THEMES[b.dataset.id];
      cfg.theme = b.dataset.id; cfg.accent_cpu = t.cpu; cfg.accent_gpu = t.gpu;
      $("accent_cpu").value = t.cpu; $("accent_gpu").value = t.gpu;
      drawThemes(); markDirty();
    });
  };
  drawThemes();
  bindSound();
  $("site_leave").value = cfg.site_leave === "pause" ? "pause" : "keep";
  $("site_leave").onchange = () => { cfg.site_leave = $("site_leave").value; markDirty(); };
  $("quiet_start").value = String(cfg.quiet_start ?? 3);
  $("quiet_start").onchange = () => { cfg.quiet_start = +$("quiet_start").value; markDirty(); };
  $("idle_home").value = String(cfg.idle_home ?? 60);
  $("idle_home").onchange = () => { cfg.idle_home = +$("idle_home").value; markDirty(); };
  $("orientation").value = cfg.orientation || "auto";
  $("orientation").onchange = () => { cfg.orientation = $("orientation").value; markDirty(); };
  $("units").value = cfg.units || "metric"; $("units").onchange = () => { cfg.units = $("units").value; markDirty(); };
  $("hour12").value = String(!!cfg.hour12); $("hour12").onchange = () => { cfg.hour12 = $("hour12").value === "true"; markDirty(); };
}

/* ---------- background picture + crop ---------- */
function screenSize() {
  const m = (HOST.monitors || []).find((x) => x.connector === cfg.screen);
  return m ? { w: m.width, h: m.height } : { w: 2133, h: 600 };
}
function setRatio() {
  const { w, h } = screenSize();
  document.documentElement.style.setProperty("--ratio", (w / h).toFixed(4));
}
function renderBackground() {
  const has = !!cfg.background_image, p = $("bg-preview");
  p.classList.toggle("has", has);
  p.style.backgroundImage = has ? `url("/api/background?k=${PICS.picture}&path=${encodeURIComponent(cfg.background_image)}")` : "";
  $("bg-remove").hidden = !has;
  $("bg-recrop").hidden = !crop.src;
}
const crop = { src: null, nw: 0, nh: 0, zoom: 1, x: 0, y: 0 };  // x, y: image offset in frame pixels
function layoutCrop() {
  const f = $("crop-frame"), fw = f.clientWidth, fh = f.clientHeight;
  const base = Math.max(fw / crop.nw, fh / crop.nh), s = base * crop.zoom;   // zoom 1 = picture just covers the frame
  const w = crop.nw * s, h = crop.nh * s;
  crop.x = Math.min(0, Math.max(fw - w, crop.x)); crop.y = Math.min(0, Math.max(fh - h, crop.y));
  $("crop-img").style.transform = `translate(${crop.x}px, ${crop.y}px) scale(${s})`;
  return { fw, fh, s };
}
function openCropper(src) {
  const img = $("crop-img");
  img.onload = () => {
    crop.src = src; crop.nw = img.naturalWidth; crop.nh = img.naturalHeight; crop.zoom = 1; $("crop-zoom").value = 1;
    $("cropper").hidden = false;
    const { fw, fh, s } = layoutCrop();
    crop.x = (fw - crop.nw * s) / 2; crop.y = (fh - crop.nh * s) / 2; layoutCrop();   // start centred
    $("cropper").scrollIntoView({ behavior: "smooth", block: "center" });
  };
  img.src = src;
}
function zoomTo(z, cx, cy) {
  const before = layoutCrop();
  const f = $("crop-frame"), px = cx ?? f.clientWidth / 2, py = cy ?? f.clientHeight / 2;
  const ix = (px - crop.x) / before.s, iy = (py - crop.y) / before.s;   // keep the point under the cursor still
  crop.zoom = Math.max(1, Math.min(4, z)); $("crop-zoom").value = crop.zoom;
  const s = Math.max(f.clientWidth / crop.nw, f.clientHeight / crop.nh) * crop.zoom;
  crop.x = px - ix * s; crop.y = py - iy * s; layoutCrop();
}
$("bg-choose").onclick = () => $("bg-file").click();
$("bg-recrop").onclick = () => openCropper(crop.src);
$("bg-file").onchange = () => {
  const file = $("bg-file").files[0];
  if (file) { const r = new FileReader(); r.onload = () => openCropper(r.result); r.readAsDataURL(file); }
  $("bg-file").value = "";
};
$("bg-remove").onclick = () => { cfg.background_image = ""; renderBackground(); markDirty(); };

/* ---------- Wallpaper Engine ---------- */
let weItems = [];
async function loadWallpapers() {
  try { weItems = (await fetch("/api/wallpapers?fresh=1").then((r) => r.json())).items || []; } catch (e) { weItems = []; }
  renderWallpapers();
}
function renderWallpapers() {
  const g = $("we-grid"), cur = cfg.background_wallpaper || "";
  if (!weItems.length) {
    g.innerHTML = "";
    $("we-hint").textContent = "No Wallpaper Engine wallpapers found. Install Wallpaper Engine on Steam and subscribe to wallpapers in its Workshop; they show up here.";
    return;
  }
  const u = (w) => wallpaperUrl(w.id, w.preview).replace(/['()]/g, (c) => "%" + c.charCodeAt(0).toString(16));
  const tag = { video: "Video", page: "Web", preview: "Still" };
  g.innerHTML = `<button class="we none ${cur ? "" : "on"}" data-id="">None</button>` + weItems.map((w) =>
    `<button class="we ${w.id === cur ? "on" : ""}" data-id="${esc(w.id)}" style="${w.preview ? `background-image:url('${u(w)}')` : ""}">` +
    `<i>${tag[w.shows] || ""}</i><span>${esc(w.title)}</span></button>`).join("");
  g.querySelectorAll(".we").forEach((b) => b.onclick = () => { cfg.background_wallpaper = b.dataset.id; renderWallpapers(); markDirty(); });
}
$("crop-zoom").oninput = () => zoomTo(+$("crop-zoom").value);
$("crop-frame").addEventListener("wheel", (e) => {
  e.preventDefault();
  const r = $("crop-frame").getBoundingClientRect();
  zoomTo(crop.zoom * (e.deltaY < 0 ? 1.08 : 1 / 1.08), e.clientX - r.left, e.clientY - r.top);
}, { passive: false });
(() => {
  let drag = null;
  const f = $("crop-frame");
  f.addEventListener("pointerdown", (e) => { drag = { x: e.clientX - crop.x, y: e.clientY - crop.y }; f.setPointerCapture(e.pointerId); });
  f.addEventListener("pointermove", (e) => { if (drag) { crop.x = e.clientX - drag.x; crop.y = e.clientY - drag.y; layoutCrop(); } });
  ["pointerup", "pointercancel"].forEach((ev) => f.addEventListener(ev, () => { drag = null; }));
})();
$("crop-cancel").onclick = () => { $("cropper").hidden = true; };
$("crop-use").onclick = async () => {
  const { s } = layoutCrop(), f = $("crop-frame");
  // output at the screen's size (sharp on HiDPI), at most 3840 px on the long side
  const { w, h } = screenSize(), k = Math.min(2, 3840 / Math.max(w, h));
  const cw = Math.round(w * k), ch = Math.round(h * k);
  const c = document.createElement("canvas"); c.width = cw; c.height = ch;
  const ctx = c.getContext("2d"); ctx.imageSmoothingQuality = "high";
  ctx.drawImage($("crop-img"), -crop.x / s, -crop.y / s, f.clientWidth / s, f.clientHeight / s, 0, 0, cw, ch);
  status("Saving picture…");
  try {
    const blob = await new Promise((res) => c.toBlob(res, "image/jpeg", 0.9));
    const r = await fetch("/api/background", { method: "POST", headers: { "X-EdgeDeck-Token": TOKEN, "Content-Type": "image/jpeg" }, body: blob }).then((r) => r.json());
    if (!r.ok) throw new Error(r.error);
    cfg.background_image = r.path; $("cropper").hidden = true; renderBackground(); markDirty();
  } catch (e) { status("Couldn't save the picture: " + e.message, "err"); }
};

/* ---------- save / quit ---------- */
$("save").onclick = async () => {
  try {
    const r = await fetch("/api/config", { method: "POST", headers: { "X-EdgeDeck-Token": TOKEN, "Content-Type": "application/json" }, body: JSON.stringify(cfg) }).then((r) => r.json());
    if (!r.ok) throw new Error(r.error);
    dirty = false; status("Saved ✓", "ok");
    tell({ type: "saved", config: cfg });
    renderPlugins();  // a settings file you loaded may have brought others
  } catch (e) { status("Couldn't save: " + e.message, "err"); }
};
$("quit").onclick = () => tell({ type: "quit" });

/* ---------- profile ---------- */
const postJSON = (url, body) => fetch(url, { method: "POST", headers: { "X-EdgeDeck-Token": TOKEN, "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body) }).then((r) => r.json());
$("export").onclick = async () => {
  if (dirty) { status("Save your changes first, then export", "err"); return; }
  try {
    const r = await postJSON("/api/export");
    if (!r.ok) throw new Error(r.error);
    status("Saved to " + r.path, "ok");
  } catch (e) { status("Couldn't export: " + e.message, "err"); }
};
function askCommands(list) {
  const d = $("import-ask");
  $("import-commands").innerHTML = list.map((c) => `<li><b>${esc(c.where)}</b><pre>${esc(c.command)}</pre></li>`).join("");
  d.returnValue = "";
  d.showModal();
  $("import-commands").scrollTop = 0;
  return new Promise((done) => { d.onclose = () => done(d.returnValue === "keep"); });
}
$("import-drop").onclick = () => $("import-ask").close("");
$("import-keep").onclick = () => $("import-ask").close("keep");
$("import").onclick = () => $("import-file").click();
$("import-file").onchange = async () => {
  const file = $("import-file").files[0];
  $("import-file").value = "";
  if (!file) return;
  try {
    const r = await postJSON("/api/import", JSON.parse(await file.text()));
    if (!r.ok) throw new Error(r.error);
    // r.config has no commands in it; the one with them is only used after you've seen them all
    const keep = r.commands.length > 0 && await askCommands(r.commands);
    cfg = { ...cfg, ...(keep ? r.config_with_commands : r.config) };
    await init(true);
    dirty = true;
    status("Settings loaded from the file. Press Save to use them.", "ok");
  } catch (e) { status("Couldn't import: " + e.message, "err"); }
};

/* ---------- remove ---------- */
$("uninstall").onclick = async () => {
  if (!confirm("Remove EdgeDeck from this computer?\n\nThis uninstalls the app and deletes all its settings and pictures. It can't be undone.")) return;
  $("uninstall").disabled = true; $("uninstall").textContent = "Removing…";
  try {
    const r = await postJSON("/api/uninstall");
    if (!r.ok) throw new Error(r.error);
    status(r.removed === "everything" ? "EdgeDeck is being removed. This window will close." : "Removed the desktop integration (this copy runs from source).", "ok");
  } catch (e) { status("Couldn't remove: " + e.message, "err"); $("uninstall").disabled = false; $("uninstall").textContent = "Remove EdgeDeck…"; }
};

/* ---------- updates ---------- */
async function checkUpdate(force = false) {
  const u = await fetch("/api/update" + (force ? "?force" : "")).then((r) => r.json()).catch(() => null);
  const b = $("update");
  if (!u) return null;
  b.hidden = false;
  if (u.busy) { b.disabled = true; b.textContent = u.step || "Updating…"; return u; }
  b.disabled = false;
  b.dataset.mode = u.available && u.installable ? "install" : "check";
  b.textContent = b.dataset.mode === "install" ? `Update to ${u.latest}` : "Check for updates";
  b.classList.toggle("update", b.dataset.mode === "install");
  b.classList.toggle("ghost", b.dataset.mode !== "install");
  b.title = u.available && !u.installable ? "This copy runs from source: update it with git." : `You have ${u.current}.`;
  if (u.update_error) status("Update failed: " + u.update_error, "err");
  else if (u.error && force) status("Couldn't check for updates: " + u.error, "err");
  return u;
}
$("update").onclick = async () => {
  const b = $("update");
  if (b.dataset.mode !== "install") {
    b.disabled = true; b.textContent = "Checking…";
    const u = await checkUpdate(true);
    if (u && !u.error && !u.available) status(`EdgeDeck is up to date (${u.current})`, "ok");
    return;
  }
  if (dirty && !confirm("You have unsaved changes. Update anyway? They will be lost.")) return;
  b.disabled = true; b.textContent = "Starting update…";
  await fetch("/api/update", { method: "POST", headers: { "X-EdgeDeck-Token": TOKEN } }).catch(() => {});
  const poll = setInterval(async () => {
    const u = await checkUpdate();
    if (!u) { b.textContent = "Restarting…"; return; }  // the service went away: EdgeDeck is restarting
    if (!u.busy) clearInterval(poll);
  }, 1000);
};

document.addEventListener("click", (e) => { if (!e.target.closest(".picker")) document.querySelectorAll(".results").forEach((r) => r.classList.remove("show")); });
$("app-search").addEventListener("input", searchApps);
window.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); $("save").click(); } });

async function init(imported = false) {
  const [c, cat, inst, layout] = await Promise.all([
    fetch("/api/config").then((r) => r.json()), fetch("/api/catalog").then((r) => r.json()),
    fetch("/api/installed-apps").then((r) => r.json()), fetch("/api/layout").then((r) => r.json()).catch(() => ({})), loadPics(),
  ]);
  macros = await fetch("/api/macros").then((r) => r.json()).catch(() => []);
  if (!imported) cfg = c;
  catalog = cat; installed = inst;
  cfg.apps = cfg.apps || []; cfg.actions = cfg.actions || [];
  $("version").textContent = layout.version ? `version ${layout.version}` : "";
  $("welcome").hidden = !HOST.firstRun;
  if (HOST.firstRun && !cfg.screen) {  // guess: a touch-panel-shaped screen (much wider than tall)
    const wide = (HOST.monitors || []).find((m) => Math.max(m.width / m.height, m.height / m.width) > 2.5);  // also when turned upright
    if (wide) { cfg.screen = wide.connector; dirty = true; }
  }
  renderScreens(); setRatio(); renderBackground(); loadWallpapers(); bindPages(); renderApps(); renderActions(); renderCity(); bindFields();
  await Promise.all([renderDisks(), renderOutputs(), renderShotTool(), renderDevicesList(), renderPlugins()]);
  status(dirty ? "Unsaved changes" : "");
  checkUpdate();
  const to = new URLSearchParams(location.hash.slice(1)).get("goto");
  if (to && !imported) goTo(to);
}
init();

// developer aid (documentation screenshots): #…&scroll=<px>
(() => { const y = +new URLSearchParams(location.hash.slice(1)).get("scroll"); if (y) setTimeout(() => window.scrollTo(0, y), 2500); })();
