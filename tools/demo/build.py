#!/usr/bin/env python3
"""Build the browser demo (a static site) from the real panel and the recorded sample answers.

  python3 tools/demo/build.py site
Then serve the folder (python3 -m http.server -d site). website/build.py publishes it as demo/ of the website."""
import hashlib
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
WEB = os.path.join(ROOT, "edgedeck", "server", "web")
PLUGINS = os.path.join(ROOT, "edgedeck", "server", "plugins")
SKIP_PLUGINS = set()  # (Steam, OBS and the others answer with samples, see demo-more.js)
HOME = "https://edgedeck.karaborg.com/"  # the website (website/); the demo is one of its pages
SITE = HOME + "demo/"
REPO = "https://github.com/Karaborg/edgedeck"
# Google Search Console's "HTML tag" verification code (the content="..." value), empty when not used.
GOOGLE_VERIFY = ""
TITLE = "EdgeDeck: touch-screen control panel for Linux (Corsair Xeneon Edge) · Live demo"
DESC = ("Free, open source control panel for a touch screen or second monitor on Linux, made for the Corsair "
        "Xeneon Edge: system stats, media, app buttons, Steam, OBS, audio mixer and more plugins. "
        "Try the live demo with sample data.")
HEAD = f"""<meta name="description" content="{DESC}">
<link rel="canonical" href="{SITE}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="EdgeDeck">
<meta property="og:title" content="{TITLE}">
<meta property="og:description" content="{DESC}">
<meta property="og:url" content="{SITE}">
<meta property="og:image" content="{SITE}social-preview.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{{"@context":"https://schema.org","@type":"SoftwareApplication","name":"EdgeDeck",
"applicationCategory":"UtilitiesApplication","operatingSystem":"Linux","description":"{DESC}",
"offers":{{"@type":"Offer","price":"0","priceCurrency":"USD"}},"license":"https://opensource.org/licenses/MIT",
"url":"{HOME}","downloadUrl":"{REPO}/releases/latest","codeRepository":"{REPO}","image":"{SITE}social-preview.png"}}</script>
""" + (f'<meta name="google-site-verification" content="{GOOGLE_VERIFY}">\n' if GOOGLE_VERIFY else "")
# For people and crawlers without JavaScript: what this is, and where to get it.
NOSCRIPT = f"""<noscript><div style="max-width:40rem;margin:4rem auto;font:16px/1.5 sans-serif;color:#dde">
<h1>EdgeDeck</h1><p>{DESC}</p><p>This live demo needs JavaScript.
Code, downloads and screenshots: <a href="{REPO}" style="color:#8af">{REPO}</a></p></div></noscript>
"""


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
        s = s.replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1)  # only meant inside the panel
        open(page, "w").write(s)
    shutil.copytree(os.path.join(HERE, "icons"), os.path.join(out, "icons"))
    shutil.copytree(os.path.join(WEB, "sounds"), os.path.join(out, "sounds"))  # the popup chime
    fixtures = json.load(open(os.path.join(HERE, "fixtures.json")))
    # every built-in plugin, on, as the Apps page lists them
    sys.path.insert(0, os.path.join(ROOT, "edgedeck", "server"))
    import plugins as plugmod
    fixtures["get"]["/api/plugins"] = [dict(m, enabled=True, icon_desktop=None) for m in plugmod.manifests() if m["id"] not in SKIP_PLUGINS]
    fixtures["icons"] = {f.rsplit(".", 1)[0]: "icons/" + f for f in os.listdir(os.path.join(HERE, "icons"))}

    def edit(name, pairs):
        p = os.path.join(out, name)
        s = open(p).read()
        for a, b in pairs:
            if a not in s:
                raise SystemExit(f"build: {name} no longer contains {a!r}; update tools/demo/build.py")
            s = s.replace(a, b)
        open(p, "w").write(s)
    edit("app.js", [('src="${iconUrl(a.id)}"', 'src="${demoIcon(a.id)}"'),
                    ("`/plugins/${encodeURIComponent(homeId)}", "`plugins/${encodeURIComponent(homeId)}"),
                    ("`/plugins/${encodeURIComponent(p.id)}", "`plugins/${encodeURIComponent(p.id)}"),
                    ("`/plugins/${encodeURIComponent(id)}", "`plugins/${encodeURIComponent(id)}"),
                    ('s.src = "/plugins/macros/icons.js"', 's.src = "plugins/macros/icons.js"')])
    edit("app.js", [("`/api/icon/${encodeURIComponent(id)}?k=${PICS.icon}`", r'demoIcon(id.replace(/^\w+:/, "").replace(/\.desktop$/, ""))')])
    edit("plugin-sdk.js", [('`/api/icon/${encodeURIComponent((/\\.desktop$/.test(name) ? "desktop:" : "icon:") + name)}?k=${iconKey}`',
                           "'../../' + (" + json.dumps(fixtures["icons"]) + r'[name.replace(/\.desktop$/, "")] || "none")')])
    edit("index.html", [('<script src="themes.js"></script>', '<script src="themes.js"></script>\n<script src="demo-data.js"></script>\n<script src="demo-extra.js"></script>\n<script src="demo-more.js"></script>\n<script src="demo.js"></script>'),
                        ("<title>EdgeDeck Panel</title>", HEAD + f"<title>{TITLE}</title>"),
                        ("<body>", "<body>\n" + NOSCRIPT)])
    with open(os.path.join(out, "demo-data.js"), "w") as f:
        f.write("window.DEMO = " + json.dumps(fixtures, separators=(",", ":")) + ";\n")
    shutil.copy(os.path.join(HERE, "demo.js"), out)
    shutil.copy(os.path.join(HERE, "demo-extra.js"), out)
    shutil.copy(os.path.join(HERE, "demo-more.js"), out)
    shutil.copy(os.path.join(HERE, "edge.html"), out)
    edit("edge.html", [("<title>", f'<meta name="description" content="{DESC}">\n<link rel="canonical" href="{SITE}">\n<title>')])
    shutil.copy(os.path.join(ROOT, "docs", "images", "social-preview.png"), out)
    def versioned(m):  # a new address for each new version: a reload of the website doesn't refresh what's in its frame
        with open(os.path.join(out, m[2]), "rb") as f:
            return f'{m[1]}="{m[2]}?v={hashlib.sha256(f.read()).hexdigest()[:10]}"'
    page = os.path.join(out, "index.html")
    s = re.sub(r'(src|href)="([\w-]+\.(?:js|css))"', versioned, open(page).read())
    open(page, "w").write(s)
    print("demo site in", out)


main(sys.argv[1] if len(sys.argv) > 1 else "site")
