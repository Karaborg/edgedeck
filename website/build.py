#!/usr/bin/env python3
"""Build the website: this folder at the top, the browser demo in demo/.

  python3 website/build.py site
  python3 -m http.server 8790 -d site"""
import hashlib
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "site")
if os.path.isdir(out):
    shutil.rmtree(out)
shutil.copytree(HERE, out, ignore=shutil.ignore_patterns("build.py", "__pycache__"))
shutil.copy(os.path.join(ROOT, "edgedeck", "server", "web", "icon.svg"), out)
shutil.copy(os.path.join(ROOT, "docs", "images", "social-preview.png"), out)
subprocess.run([sys.executable, os.path.join(ROOT, "tools", "demo", "build.py"), os.path.join(out, "demo")], check=True)
page = open(os.path.join(HERE, "index.html")).read()
for name in ("style.css", "site.js"):  # a new address for each new version, so a browser never pairs this page with an old copy
    with open(os.path.join(HERE, name), "rb") as f:
        new = f'"{name}?v={hashlib.sha256(f.read()).hexdigest()[:10]}"'
    if f'"{name}"' not in page:
        raise SystemExit(f"build: website/index.html no longer loads {name}")
    page = page.replace(f'"{name}"', new)
with open(os.path.join(out, "index.html"), "w") as f:
    f.write(page)
with open(os.path.join(out, "edge.html"), "w") as f:  # its address from before the website; old links still arrive here
    f.write('<!doctype html><meta charset="utf-8"><title>EdgeDeck</title><meta http-equiv="refresh" content="0; url=demo/edge.html"><a href="demo/edge.html">EdgeDeck on the Xeneon Edge</a>\n')
for f in os.listdir(os.path.join(ROOT, "tools", "demo")):  # Google Search Console ownership file(s); must stay published
    if f.startswith("google") and f.endswith(".html"):
        shutil.copy(os.path.join(ROOT, "tools", "demo", f), out)
day = time.strftime("%Y-%m-%d", time.gmtime())
with open(os.path.join(out, "sitemap.xml"), "w") as f:
    f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>https://edgedeck.karaborg.com/{p}</loc><lastmod>{day}</lastmod></url>\n" for p in ("", "demo/")) + "</urlset>\n")
open(os.path.join(out, ".nojekyll"), "w").close()
print("website in", out)
