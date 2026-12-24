#!/usr/bin/env python3
"""The list of screenshots in the docs, for shoot.py. Every one comes from the browser demo (sample data only).

  python3 tools/demo/build.py /tmp/site && python3 -m http.server 8765 -d /tmp/site &
  python3 tools/demo/docshots.py http://127.0.0.1:8765 /tmp/shots > /tmp/shots.json
  (run shoot.py with /tmp/shots.json, see its header), then convert the PNGs to WebP into docs/images/.

The demo video: docshots.py <base> <fifo> --video > video.json, then, with ffmpeg reading the FIFO:
  ffmpeg -use_wallclock_as_timestamps 1 -f rawvideo -pix_fmt rgba -s 1920x540 -i <fifo> -vf fps=30 \
    -c:v libx264 -crf 16 -pix_fmt yuv420p promo/edgedeck-demo.mp4 &   (and shoot.py video.json)
  ffmpeg -i promo/edgedeck-demo.mp4 -vf fps=10,scale=1600:-1 -c:v libwebp_anim -q:v 90 -loop 0 docs/images/demo.webp"""
import json
import sys

base, out = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765").rstrip("/"), sys.argv[2] if len(sys.argv) > 2 else "shots"
# the graphs start full, as after a minute on the panel
FILL = "for (let i = 0; i < 60; i++) renderStats(DEMO.stats[i % DEMO.stats.length]);"
PLUGIN = "showCenterPage(1); openPluginView('%s');"


def shot(name, steps=(), theme=None, wait=4, settle=2.5, **kw):
    url = f"{base}/?bare" + (f"&theme={theme}" if theme else "")
    return {"url": url, "out": f"{out}/{name}.png", "w": 2560, "h": 720, "wait": wait, "settle": settle,
            "steps": [[0.3, FILL]] + [list(s) for s in steps], **kw}


NOTIFY = {"id": "n1", "plugin": "notifications", "plugin_name": "Notifications", "icon": "🔔", "accent": "#a5b4fc",
          "title": "Update complete", "text": "Steam · Your library is up to date", "actions": [{"id": "ok", "label": "OK"}]}
CLAUDE = {"id": "perm:p1", "plugin": "claude", "plugin_name": "Claude Code", "icon": "✳️", "accent": "#f0886a",
          "title": "Claude wants to use Bash in weather-app", "text": "npm install chart.js",
          "actions": [{"id": "deny", "label": "Deny"}, {"id": "allow", "label": "Allow"}]}
WATER = {"id": "water", "plugin": "water", "plugin_name": "Water reminder", "icon": "💧", "accent": "#60a5fa", "title": "Time for some water",
         "text": "It's been 2 hours. Glasses today: 5 of 8.", "actions": [{"id": "drank", "label": "I drank"}, {"id": "snooze", "label": "In 15 min"}]}
popup = lambda a: f"window.DEMO_ALERTS = [{json.dumps(a)}]; pollAlerts();"

shots = [
    shot("panel"),
    shot("apps", [(0.5, "showCenterPage(1)")]),
    shot("devices", [(0.5, "showSidePage(PAGES.indexOf('devices'))")]),
    shot("popup", [(0.5, popup(WATER))]),
]
for t in ("aurora", "midnight", "ember", "forest", "sakura", "neon", "mono"):
    shots.append(shot(f"themes/{t}", theme=t))
PLUGINS = ["audio", "aws", "calendar", "claude", "cooling", "dnsleak", "finance", "gamestats", "kick", "leagues", "lighting",
           "macros", "notifications", "obs", "pihole", "reminders", "servers", "speedtest", "spotify", "steam", "water", "youtube"]
OPEN = {"aws": "showCenterPage(1); openPluginView('aws', 'sample');"}  # AWS: its sample diagram, as "Show a sample first"
for p in PLUGINS:
    shots.append(shot(f"plugins/{p}", [(0.5, OPEN.get(p, PLUGIN % p))], settle=6 if p in ("youtube", "kick", "obs", "steam", "spotify") else 3))
shots += [
    shot("plugins/claude-permission", [(0.2, "window.DEMO_CLAUDE_ASK = true;"), (0.3, PLUGIN % "claude"), (2.5, popup(CLAUDE))]),
    shot("plugins/notifications-popup", [(0.5, PLUGIN % "notifications"), (2.5, popup(NOTIFY))]),
    shot("plugins/pinned", [(0.5, PLUGIN % "finance"), (1.5, "setPinned(true)")]),
    shot("plugins/macros-home", [(0.5, "CFG.home_screen = 'macros'; setupPlugins();")], settle=4),
]

if "--video" in sys.argv:  # one walk through the panel (about a minute), as frames into a FIFO
    theme = lambda t: f"Object.entries(edgedeckThemeVars('{t}', {{}})).forEach(([k, v]) => document.documentElement.style.setProperty(k, v));"
    sw = lambda p: f"closeSite(); closePluginView(); openPluginView('{p}');"
    at = [(4.2, "window.demoAlertAt = Date.now() + 1e9; window.DEMO_ALERTS = [];"), (4.3, FILL),
          (9, "showCenterPage(1)"), (12, "openPluginView('finance')"), (16, sw("leagues")), (20, sw("macros")), (24, sw("obs")),
          (29, sw("spotify")), (34, sw("cooling")), (38, sw("lighting")), (42, sw("youtube")),
          (51, "closeSite(); closePluginView(); showCenterPage(0);"), (53, popup(dict(WATER, id="water2"))),
          (57, "window.DEMO_ALERTS = []; pollAlerts(); " + theme("ember")), (60, theme("neon")), (63, theme("aurora"))]
    steps = [[round(t - (at[i - 1][0] if i else 4), 2), js] for i, (t, js) in enumerate(at)]
    shots = [{"url": f"{base}/?bare", "out": "frame-%04d.png", "w": 960, "h": 270, "wait": 4, "steps": steps, "start": 5,
              "frames": 590, "every": 0.001, "pipe": out}]
json.dump(shots, sys.stdout, indent=1)
