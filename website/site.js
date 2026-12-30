// The panel on the page is the real demo in a frame (demo/). The buttons under it open plugins and change its theme.
(() => {
  const PLUGINS = [
    ["spotify", "Spotify", "Playlists, podcasts, search and the queue, with the lyrics running beside the player."],
    ["steam", "Steam", "Your games as big covers, most recent first. Tap one to play."],
    ["obs", "OBS", "Scenes, sources, mixer and a live preview, laid out like OBS Studio."],
    ["macros", "Macros", "Your own buttons for shortcuts, text, apps, links and commands."],
    ["lighting", "Lighting", "Colours, effects and profiles for your RGB devices, through OpenRGB."],
    ["cooling", "Cooling", "Temperatures, pump and fan speeds, and a dial or GIF on an AIO cooler's screen."],
    ["youtube", "YouTube", "YouTube itself on the panel, with the video's comments beside it."],
    ["audio", "Audio", "A volume for every output, microphone and app. Tap a device to switch to it."],
    ["claude", "Claude Code", "Your sessions and usage limits. Answer its permission requests with a tap."],
    ["calendar", "Calendar", "Google, Outlook, iCloud or any iCal link, with a popup before each event."],
    ["finance", "Finance", "Currencies, gold, crypto and Borsa Istanbul, and how they moved."],
    ["leagues", "Leagues", "Football, NBA, NFL and NHL tables, live scores and your teams' next games."],
    ["kick", "Kick", "Live streams and the channels you follow, with the chat beside the player."],
    ["discord", "Discord", "Discord's own web app over the middle of the panel. The demo only shows where it opens."],
    ["gamestats", "Game stats", "Match history and ranks from Blitz or Tracker.gg."],
    ["notifications", "Notifications", "Desktop notifications slide down on the panel, and recent ones stay in a list."],
    ["reminders", "Reminders", "A popup after a countdown or at a set time, once or repeating."],
    ["servers", "Servers", "CPU, memory, temperature and disk of your Raspberry Pi or home server."],
    ["pihole", "Pi-hole", "Today's queries, what was blocked and which devices ask the most."],
    ["aws", "AWS", "A live diagram of your VPCs, subnets and instances, and who can reach whom."],
    ["speedtest", "Speed test", "Ping, download and upload, with a history."],
    ["dnsleak", "DNS leak test", "Which DNS servers really answer you, to check a VPN or Pi-hole."],
    ["water", "Water reminder", "A nudge every couple of hours, and a count of today's glasses."],
  ];
  const GROUPS = [["Music and video", "spotify youtube kick audio"], ["Games and sport", "steam discord gamestats leagues"], ["Your setup", "obs macros lighting cooling servers"],
    ["Your day", "calendar reminders notifications finance water"], ["Code and network", "claude aws pihole speedtest dnsleak"]];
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

  const names = Object.fromEntries(PLUGINS);
  $("plugins").innerHTML = GROUPS.map(([title, ids]) => `<div><span aria-hidden="true">${title}</span><ul aria-label="${title}">${ids.split(" ").map((id) => `<li><button data-id="${id}" aria-pressed="false">${names[id]}</button></li>`).join("")}</ul></div>`).join("");
  function pick(id) {
    open = id;
    press($("plugins"), open); $("back").hidden = !open;
    if (open) caption.textContent = PLUGINS.find((p) => p[0] === open)[2]; else caption.innerHTML = intro;
    sync();
    const r = glass.getBoundingClientRect();
    if (r.top < 0) glass.scrollIntoView({ block: "start" });
  }
  $("plugins").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) pick(open === b.dataset.id ? null : b.dataset.id); });  // a second press goes back too
  $("back").addEventListener("click", () => { const b = $("plugins").querySelector(`[data-id=${open}]`); pick(null); b.focus({ preventScroll: true }); });
  $("themes").innerHTML = THEMES.map(([id, name, a, b]) => `<button data-id="${id}" aria-pressed="${id === theme}"><i style="--a:${a};--b:${b}"></i>${name}</button>`).join("");
  $("themes").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { theme = b.dataset.id; press($("themes"), theme); light(b.firstChild.style); sync(); } });

  if (navigator.clipboard) {
    $("copy").hidden = false;
    $("copy").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText($("flathub").textContent); $("copy").textContent = "Copied"; }
      catch { getSelection().selectAllChildren($("flathub")); $("copy").textContent = "Couldn't copy. The commands are selected, press Ctrl+C"; }
      setTimeout(() => { $("copy").textContent = "Copy these commands"; }, 4000);
    });
  }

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
  addEventListener("load", () => { frame.src = "demo/index.html?bare"; });
})();
