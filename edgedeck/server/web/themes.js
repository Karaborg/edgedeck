// EdgeDeck themes: colours for the panel, its plugins and the moving background.
// Used by the panel (app.js), the settings page and, through the panel, plugin screens.
const EDGEDECK_THEMES = {
  aurora:   { name: "Aurora",   cpu: "#5eead4", gpu: "#a78bfa", ram: "#fdba74", disk: "#fbbf24", card: "10,12,18", bg: "#05060a",
              glow: ["20,184,166", "59,130,246", "139,92,246", "236,72,153", "14,165,233"] },
  midnight: { name: "Midnight", cpu: "#60a5fa", gpu: "#818cf8", ram: "#38bdf8", disk: "#a5b4fc", card: "8,12,28", bg: "#03050d",
              glow: ["37,99,235", "30,64,175", "79,70,229", "14,116,144", "56,189,248"] },
  ember:    { name: "Ember",    cpu: "#fb923c", gpu: "#f43f5e", ram: "#facc15", disk: "#fde047", card: "20,11,9", bg: "#0a0504",
              glow: ["234,88,12", "220,38,38", "190,18,60", "202,138,4", "249,115,22"] },
  forest:   { name: "Forest",   cpu: "#4ade80", gpu: "#a3e635", ram: "#2dd4bf", disk: "#bef264", card: "8,16,12", bg: "#030806",
              glow: ["22,163,74", "21,128,61", "101,163,13", "13,148,136", "52,211,153"] },
  sakura:   { name: "Sakura",   cpu: "#f472b6", gpu: "#c084fc", ram: "#fda4af", disk: "#f9a8d4", card: "22,11,20", bg: "#0a0408",
              glow: ["219,39,119", "192,132,252", "244,114,182", "167,139,250", "251,113,133"] },
  neon:     { name: "Neon",     cpu: "#22d3ee", gpu: "#e879f9", ram: "#facc15", disk: "#a3e635", card: "7,6,18", bg: "#040310",
              glow: ["6,182,212", "217,70,239", "124,58,237", "236,72,153", "34,211,238"] },
  mono:     { name: "Mono",     cpu: "#e5e7eb", gpu: "#a1a1aa", ram: "#d4d4d8", disk: "#f4f4f5", card: "12,12,13", bg: "#050505",
              glow: ["120,120,130", "80,80,90", "150,150,160", "60,60,70", "110,110,120"] },
};
// The CSS variables for a theme, with the user's own CPU/GPU colours on top.
function edgedeckThemeVars(id, cfg = {}) {
  const t = EDGEDECK_THEMES[id] || EDGEDECK_THEMES.aurora;
  const v = { "--cpu": cfg.accent_cpu || t.cpu, "--gpu": cfg.accent_gpu || t.gpu, "--ram": t.ram, "--disk": t.disk || "#fbbf24", "--card-rgb": t.card, "--bg": t.bg };
  t.glow.forEach((g, i) => { v[`--glow${i + 1}`] = g; });
  return v;
}
