// EdgeDeck's KWin helper (KDE Plasma).
// 1. The panel window never shows in the taskbar, task switcher or pager.
// 2. Optional: touching the panel moves the cursor there, so KWin opens new windows on the touch
//    screen, and some apps restore a saved position right after opening. For the first few
//    seconds of a new window's life, move it fully onto the main screen if it overlaps the panel.
const PANEL = readConfig("PanelScreen", "");
const KEEP_OFF = String(readConfig("KeepWindowsOff", "true")) === "true";
const WATCH_MS = 4000;

function isPanelWindow(w) {
    return (w.caption || "").indexOf("EdgeDeck Panel") >= 0;
}
function hidePanel(w) {
    if (w && isPanelWindow(w)) {
        w.skipTaskbar = true;
        w.skipPager = true;
        w.skipSwitcher = true;
    }
}
function output(match) {
    const s = workspace.screens;
    for (let i = 0; i < s.length; i++) if (match(s[i])) return s[i];
    return null;
}
function overlaps(a, b) {
    return a.x < b.x + b.width && a.x + a.width > b.x && a.y < b.y + b.height && a.y + a.height > b.y;
}
function area(o) { return o.geometry.width * o.geometry.height; }
function mainOutput() {  // the biggest screen that isn't the panel
    let best = null;
    const s = workspace.screens;
    for (let i = 0; i < s.length; i++) if (s[i].name !== PANEL && (!best || area(s[i]) > area(best))) best = s[i];
    return best;
}
function fix(w) {
    if (!KEEP_OFF || !PANEL || !w || !w.normalWindow || isPanelWindow(w) || w.skipTaskbar || w.fullScreen || w.move || w.resize) return;
    const side = output(function (o) { return o.name === PANEL; });
    const main = mainOutput();
    // Only when the panel is on a smaller extra screen. If someone puts the panel on their biggest
    // screen, moving every window away from it would be the opposite of helpful.
    if (!side || !main || area(side) >= area(main)) return;
    const fg = w.frameGeometry, g = main.geometry;
    if (!overlaps(fg, side.geometry)) return;
    const width = Math.min(fg.width, g.width), height = Math.min(fg.height, g.height);
    let x = Math.max(g.x, Math.min(fg.x, g.x + g.width - width));
    let y = Math.max(g.y, Math.min(fg.y, g.y + g.height - height));
    if (!overlaps(fg, g)) { x = g.x + (g.width - width) / 2; y = g.y + (g.height - height) / 2; }
    w.frameGeometry = { x: x, y: y, width: width, height: height };
}
function watch(w) {
    if (!w) return;
    hidePanel(w);
    w.captionChanged.connect(function () { hidePanel(w); });
    if (!w.normalWindow) return;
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
for (let i = 0; i < all.length; i++) { hidePanel(all[i]); fix(all[i]); }
