// Touching the panel moves the cursor there, so KWin opens new windows on the touch screen.
// Some apps also restore a saved position right after opening. For the first few seconds of a
// new window's life, move it fully onto the main screen if it overlaps the touch screen.
// The EdgeDeck panel itself is left alone. The touch screen comes from EdgeDeck's settings.
const PANEL = readConfig("PanelScreen", "");
const WATCH_MS = 4000;

function panelOutput() {
    const s = workspace.screens;
    for (let i = 0; i < s.length; i++) if (s[i].name === PANEL) return s[i];
    return null;
}
function mainOutput() {
    const s = workspace.screens;
    for (let i = 0; i < s.length; i++) if (s[i].name !== PANEL) return s[i];
    return null;
}
function isPanel(w) {
    return w.skipTaskbar || w.fullScreen || (w.caption || "").indexOf("EdgeDeck Panel") >= 0;
}
function overlaps(a, b) {
    return a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y;
}
function fix(w) {
    if (!PANEL || !w || !w.normalWindow || isPanel(w) || w.move || w.resize) return;
    const side = panelOutput(), main = mainOutput();
    if (!side || !main) return;
    const fg = w.frameGeometry, g = main.geometry;
    if (!overlaps(fg, side.geometry)) return;
    const width = Math.min(fg.width, g.width), height = Math.min(fg.height, g.height);
    let x = Math.max(g.x, Math.min(fg.x, g.x + g.width - width));
    let y = Math.max(g.y, Math.min(fg.y, g.y + g.height - height));
    if (!overlaps(fg, g)) { x = g.x + (g.width - width) / 2; y = g.y + (g.height - height) / 2; }
    w.frameGeometry = { x: x, y: y, width: width, height: height };
}
function watch(w) {
    if (!w || !w.normalWindow) return;
    const until = Date.now() + WATCH_MS;
    fix(w);
    const onChange = function () {
        if (Date.now() > until) { w.frameGeometryChanged.disconnect(onChange); return; }
        fix(w);
    };
    w.frameGeometryChanged.connect(onChange);
}
workspace.windowAdded.connect(watch);
const all = workspace.windowList();
for (let i = 0; i < all.length; i++) fix(all[i]);
