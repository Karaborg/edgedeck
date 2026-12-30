// The panel on the page is the real demo in a frame (demo/). The buttons under it open plugins and change its theme.
(() => {
  const TEXT = JSON.parse(document.getElementById("texts").textContent), PLUGINS = TEXT.plugins;  // {id: what it does}, from plugins.json
  const THEMES = [["aurora", "Aurora", "#5eead4", "#a78bfa"], ["midnight", "Midnight", "#60a5fa", "#818cf8"], ["ember", "Ember", "#fb923c", "#f43f5e"],
    ["forest", "Forest", "#4ade80", "#a3e635"], ["sakura", "Sakura", "#f472b6", "#c084fc"], ["neon", "Neon", "#22d3ee", "#e879f9"], ["mono", "Mono", "#e5e7eb", "#a1a1aa"]];
  const $ = (id) => document.getElementById(id), frame = $("panel"), glass = frame.parentElement, caption = $("caption"), intro = caption.innerHTML;
  let open = null, theme = "aurora", ready = false;

  const fit = () => { frame.style.transform = `scale(${glass.clientWidth / frame.offsetWidth})`; };
  new ResizeObserver(fit).observe(glass); fit();

  function sync() {  // bring the panel to what's picked on the page
    if (!ready) return;
    const w = frame.contentWindow;
    w.eval(`CFG.theme = ${JSON.stringify(theme)}; delete CFG.accent_cpu; delete CFG.accent_gpu;
      Object.entries(edgedeckThemeVars(CFG.theme, {})).forEach(([k, v]) => document.documentElement.style.setProperty(k, v));`);
    w.closeSite();
    if (w.eval("openPlugin")) w.closePluginView();
    if (open) { w.showCenterPage(1); w.openPluginView(open, open === "aws" ? "sample" : undefined); } else w.goHome();
  }
  const light = (from) => ["--a", "--b"].forEach((v) => document.documentElement.style.setProperty(v, from.getPropertyValue(v)));  // the wall takes the theme's colours
  const press = (box, id) => box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === id));

  function pick(id) {
    open = id;
    press($("plugins"), open); $("back").hidden = !open;
    if (open) caption.textContent = PLUGINS[open]; else caption.innerHTML = intro;
    sync();
    const r = glass.getBoundingClientRect();
    if (r.top < 0) glass.scrollIntoView({ block: "start" });
  }
  $("plugins").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) pick(open === b.dataset.id ? null : b.dataset.id); });  // a second press goes back too
  $("back").addEventListener("click", () => { const b = $("plugins").querySelector(`[data-id=${open}]`) || $("plugins").querySelector("button"); pick(null); b.focus({ preventScroll: true }); });
  $("themes").innerHTML = THEMES.map(([id, name, a, b]) => `<button data-id="${id}" aria-pressed="${id === theme}"><i style="--a:${a};--b:${b}"></i>${name}</button>`).join("");
  $("themes").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { theme = b.dataset.id; press($("themes"), theme); light(b.firstChild.style); sync(); } });

  if (navigator.clipboard) {
    $("copy").hidden = false;
    $("copy").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText($("flathub").textContent); $("copy").textContent = TEXT.copied; }
      catch { getSelection().selectAllChildren($("flathub")); $("copy").textContent = TEXT.nocopy; }
      setTimeout(() => { $("copy").textContent = TEXT.copy; }, 4000);
    });
  }

  const asked = new URLSearchParams(location.search).get("plugin");  // a link from the plugins page
  if (asked && Object.hasOwn(PLUGINS, asked)) { pick(asked); addEventListener("load", () => glass.scrollIntoView({ block: "center", behavior: "instant" })); }

  frame.addEventListener("load", () => {
    if (!frame.src) return;
    const wait = setInterval(() => {  // the panel has drawn itself: swap the picture for it
      const w = frame.contentWindow;
      try { if (!w.eval("PLUGINS.length && CFG")) return; } catch { return; }
      clearInterval(wait);
      w.eval("window.demoAlertAt = Date.now() + 9e5; for (let i = 0; i < 60; i++) renderStats(DEMO.stats[i % DEMO.stats.length]);");  // graphs start full, no popup by itself
      ready = true; glass.classList.add("live"); $("poster").alt = "";
      if (open || theme !== "aurora") sync();
    }, 150);
  });
  addEventListener("load", () => { frame.src = "/demo/index.html?bare"; });
})();
