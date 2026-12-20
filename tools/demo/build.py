#!/usr/bin/env python3
"""Build the browser demo (a static site) from the real panel and the recorded sample answers.

  python3 tools/demo/build.py site
Then serve the folder (python3 -m http.server -d site) or publish it (GitHub Pages)."""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
WEB = os.path.join(ROOT, "edgedeck", "server", "web")
PLUGINS = os.path.join(ROOT, "edgedeck", "server", "plugins")
SKIP_PLUGINS = {"steam"}  # reads a real game library


def main(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    for name in ("index.html", "app.js", "style.css", "themes.js", "plugin-sdk.js", "plugin-sdk.css", "icon.svg"):
        shutil.copy(os.path.join(WEB, name), out)
    for pid in sorted(os.listdir(PLUGINS)):
        if pid in SKIP_PLUGINS or not os.path.isfile(os.path.join(PLUGINS, pid, "plugin.json")):
            continue
        dest = os.path.join(out, "plugins", pid)
        os.makedirs(dest)
        for f in os.listdir(os.path.join(PLUGINS, pid)):
            if f.endswith((".html", ".svg", ".png", ".css", ".js", ".json")) and f != "backend.py":
                shutil.copy(os.path.join(PLUGINS, pid, f), dest)
        page = os.path.join(dest, "index.html")
        s = open(page).read().replace('"/plugin-sdk.css"', '"../../plugin-sdk.css"').replace('"/plugin-sdk.js"', '"../../plugin-sdk.js"')
        open(page, "w").write(s)
    shutil.copytree(os.path.join(HERE, "icons"), os.path.join(out, "icons"))
    fixtures = json.load(open(os.path.join(HERE, "fixtures.json")))
    fixtures["icons"] = {f.rsplit(".", 1)[0]: "icons/" + f for f in os.listdir(os.path.join(HERE, "icons"))}

    def edit(name, pairs):
        p = os.path.join(out, name)
        s = open(p).read()
        for a, b in pairs:
            if a not in s:
                raise SystemExit(f"build: {name} no longer contains {a!r}; update tools/demo/build.py")
            s = s.replace(a, b)
        open(p, "w").write(s)
    edit("app.js", [('src="/api/icon/${encodeURIComponent(a.id)}"', 'src="${demoIcon(a.id)}"'),
                    ("`/plugins/${encodeURIComponent(homeId)}", "`plugins/${encodeURIComponent(homeId)}"),
                    ("`/plugins/${encodeURIComponent(p.id)}", "`plugins/${encodeURIComponent(p.id)}"),
                    ("`/plugins/${encodeURIComponent(id)}", "`plugins/${encodeURIComponent(id)}")])
    edit("index.html", [('<script src="themes.js"></script>', '<script src="themes.js"></script>\n<script src="demo-data.js"></script>\n<script src="demo.js"></script>'),
                        ("<title>", "<meta name=\"description\" content=\"EdgeDeck: turn a touch screen into a control panel for your Linux desktop. Live demo with sample data.\">\n<title>")])
    with open(os.path.join(out, "demo-data.js"), "w") as f:
        f.write("window.DEMO = " + json.dumps(fixtures, separators=(",", ":")) + ";\n")
    shutil.copy(os.path.join(HERE, "demo.js"), out)
    shutil.copy(os.path.join(HERE, "edge.html"), out)
    open(os.path.join(out, ".nojekyll"), "w").close()
    print("demo site in", out)


main(sys.argv[1] if len(sys.argv) > 1 else "site")
