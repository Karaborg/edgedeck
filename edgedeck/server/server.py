#!/usr/bin/env python3
"""EdgeDeck host service: serves the touch panel and settings pages and runs their buttons.

Runs on the host (the Flatpak app starts it with flatpak-spawn --host) because it needs to read
/proc and /sys, talk to the desktop over D-Bus and launch apps. Python standard library only.
Listens on 127.0.0.1 only. Everything under /api/ needs the per-launch token the app
passes through standard input (--token-stdin; tests may use EDGEDECK_TOKEN). Never on the command line: other accounts can read that.
"""
import argparse
import hmac
import secrets
import json
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse, unquote

import actions
import apps as appmod
import updater
import plugins as plugmod
import devices as devmod
import sound
import store
import wallpapers
from stats import Sampler

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")
VERSION = (open(os.path.join(ROOT, "VERSION")).read().strip() if os.path.exists(os.path.join(ROOT, "VERSION")) else "dev")

MAX_APPS = 8  # more don't fit readably on the panel

DEFAULT_CONFIG = {
    "screen": "",                 # connector name of the touch screen, e.g. "DP-3"
    "locale": "",                 # "" = system language
    "hour12": False,
    "units": "metric",            # or "imperial"
    "weather": {"name": "", "lat": None, "lon": None},
    "disks": [],                  # [{"path": "/", "label": "System"}]; empty = system + home
    "apps": [],                   # [{"desktop": "org.mozilla.firefox.desktop"}]
    "actions": actions.DEFAULT_ACTIONS,
    "output_names": {},
    "action_hold": {},            # {"lock": true}: tap or hold, overriding the built-in choice           # {"<pactl sink name>": "Headphones"}
    "screenshot_command": "",
    "background_image": "",
    "background_wallpaper": "",   # a Wallpaper Engine wallpaper (its Workshop id) instead of a picture
    "theme": "aurora",            # colours: see web/themes.js
    "accent_cpu": "#5eead4",
    "accent_gpu": "#a78bfa",
    "plugin_order": [],           # the apps page's order (the user drags tiles); "system" is the system monitor tile
    "plugin_favs": [],            # starred tiles, shown first
    "home_screen": "system",      # what the middle of the panel shows by default: "system" or a plugin id
    "quiet_start": 3,             # minutes after the computer (or EdgeDeck) starts with no popups; 0 = none
    "idle_home": 60,              # seconds without a touch before the panel goes back to its main view; 0 = never
    "moving_background": False,
    "side_pages": ["media", "devices"],  # pages of the swipeable card above the quick actions
    "low_battery": 20,            # % at which a device is shown in red
    "device_names": {},           # {"<device id>": "Mouse"}
    "device_kinds": {},           # {"<device id>": "mouse"}: icon override
    "hidden_devices": [],
    "disk_order": "config",       # or "fullest"
    "plugins": {},                # {"speedtest": {"enabled": true, ...its own settings}}; enabled: it's on the panel
    "plugins_added": True,        # missing in settings from before 0.25, when most plugins were on by default
    "card_opacity": 80,           # 0 = see-through cards, 100 = solid
    "card_dots": True,            # a faint dot grid on the cards
    "card_tint": "subtle",        # the theme's colour on the cards' edges and glow: "none", "subtle" or "strong"
    "card_blur": False,           # frosted glass behind the cards (costs CPU)   # the animated background costs ~10% of a CPU core
    "orientation": "auto",        # auto (leave it to the system) | landscape | portrait-left | portrait-right
    "keep_windows_off_panel": True,
    "autostart": True,
    "alert_sound": True,          # a short chime when a popup comes down
    "alert_volume": 60,           # 0-100
    "alert_sound_file": "",
    "side_extra": True,           # lyrics, video comments and stream chat as an extra page beside the player
    "site_leave": "keep",         # a video or song on a website over the panel (YouTube) when you go back: "keep" playing or "pause"       # the user's own sound (in the config folder's sounds/); "" = the built-in chime
}

STATE = {"config_path": None, "token": "", "port": 0, "config": dict(DEFAULT_CONFIG), "mtime": 0, "apps": [],
         "lock": threading.Lock()}


# ---------- config ----------
def load_config():
    path = STATE["config_path"]
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return STATE["config"]
    if mtime != STATE["mtime"]:
        try:
            with open(path) as f:
                user = json.load(f)
            user = user if isinstance(user, dict) else {}
            if user and "plugins_added" not in user:
                user = plugmod.carry_over(user)  # (written down at the next save)
            cfg = {**DEFAULT_CONFIG, **user}
            index = appmod.desktop_files()
            STATE["apps"] = [appmod.App(e, index) for e in cfg.get("apps", []) if isinstance(e, dict)]
            STATE["config"], STATE["mtime"] = cfg, mtime
        except Exception as ex:
            if STATE.get("bad_mtime") != mtime:  # once per version of the file, not at every request
                print("config error:", ex, flush=True)
            STATE["bad_mtime"] = mtime
    return STATE["config"]


def save_config(change):
    """change(current settings) gives the new ones. Read and written under one lock, so two saves can't undo each other."""
    path = STATE["config_path"]
    with store.lock(path):
        before = {m["id"] for m in plugmod.enabled(load_config())}
        cfg = {**change(load_config()), "plugins_added": True}
        store.read(path, None, dict)  # a damaged file (or a typo in one edited by hand) is put aside, not overwritten
        store.write(path, {k: cfg[k] for k in DEFAULT_CONFIG if k in cfg}, indent=2, ensure_ascii=False)
        now = load_config()
        plugmod.changed(before, {m["id"] for m in plugmod.enabled(now)}, os.path.dirname(path))
    apply_orientation()
    apply_integration()


# ---------- KDE integration: keep new windows off the touch screen ----------
KWIN_SCRIPT = "edgedeck-mainscreen"


ROTATIONS = {"landscape": "none", "portrait-left": "left", "portrait-right": "right", "landscape-flipped": "inverted"}


def apply_orientation():
    """Turn the panel screen when the setting asks for it (KDE Plasma via kscreen-doctor).
    'auto' leaves the system's rotation alone. Only applied when the setting changes, so a
    rotation the user makes in System Settings isn't undone on every start."""
    cfg = load_config()
    rot = ROTATIONS.get(cfg.get("orientation", "auto"))
    screen = cfg.get("screen")
    if not rot or not screen or not shutil.which("kscreen-doctor"):
        return
    want = f"{screen}:{rot}"
    marker = os.path.join(os.path.dirname(STATE["config_path"]), ".orientation-applied")
    try:
        if open(marker).read() == want:
            return
    except OSError:
        pass
    r = subprocess.run(["kscreen-doctor", f"output.{screen}.rotation.{rot}"], capture_output=True, text=True, timeout=10)
    if r.returncode == 0:
        with open(marker, "w") as f:
            f.write(want)


def apply_integration():
    """KDE Plasma: install and (re)load EdgeDeck's KWin script. It always hides the panel window
    from the taskbar, and optionally keeps new windows off the touch screen."""
    cfg = load_config()
    if not shutil.which("kwriteconfig6") or not shutil.which("busctl"):
        return
    dest = os.path.expanduser(f"~/.local/share/kwin/scripts/{KWIN_SCRIPT}")
    try:
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        shutil.copytree(os.path.join(ROOT, "kwin", KWIN_SCRIPT), dest)
        kw = ["kwriteconfig6", "--file", "kwinrc"]
        grp = ["--group", f"Script-{KWIN_SCRIPT}"]
        subprocess.run(kw + grp + ["--key", "PanelScreen", cfg.get("screen", "")], timeout=3)
        subprocess.run(kw + grp + ["--key", "KeepWindowsOff", "true" if cfg.get("keep_windows_off_panel") else "false"], timeout=3)
        subprocess.run(kw + ["--group", "Plugins", "--key", f"{KWIN_SCRIPT}Enabled", "true"], timeout=3)  # loads at login
        bus = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
        subprocess.run(bus + ["unloadScript", "s", KWIN_SCRIPT], capture_output=True, timeout=3)
        subprocess.run(bus + ["loadScript", "ss", os.path.join(dest, "contents", "code", "main.js"), KWIN_SCRIPT],
                       capture_output=True, timeout=3)
        subprocess.run(bus + ["start"], capture_output=True, timeout=3)
    except Exception as ex:
        print("kwin integration:", ex, flush=True)


# ---------- profile export / import, uninstall ----------
def user_dir(kind, fallback="~"):
    try:
        p = subprocess.run(["xdg-user-dir", kind], capture_output=True, text=True, timeout=2).stdout.strip()
        if p and os.path.isdir(p):
            return p
    except Exception:
        pass
    return os.path.expanduser(fallback)


def export_profile():
    """Settings (and the background picture) in one JSON file in Downloads."""
    import base64
    cfg = dict(load_config())
    prof = {"edgedeck_profile": 1, "version": VERSION, "exported": time.strftime("%Y-%m-%d %H:%M"), "config": cfg}
    bg = os.path.expanduser(str(cfg.get("background_image") or ""))
    if bg and os.path.isfile(bg) and os.path.getsize(bg) < 30 << 20:
        mime = mimetypes.guess_type(bg)[0] or "image/jpeg"
        prof["background"] = f"data:{mime};base64," + base64.b64encode(open(bg, "rb").read()).decode()
    prof["config"].pop("background_image", None)
    prof["config"].pop("alert_sound_file", None)  # a file on this computer
    path = os.path.join(user_dir("DOWNLOAD"), f"EdgeDeck-settings-{time.strftime('%Y-%m-%d')}.json")
    with open(path, "w") as f:
        json.dump(prof, f, indent=2, ensure_ascii=False)
    return {"ok": True, "path": path}


def without_commands(cfg):
    """The settings without anything that runs a command, and the list of what was left out. A settings file from
    someone else could carry anything, so the page shows that list, whole, and asks before keeping it."""
    out, found = dict(cfg), []

    def note(where, command):
        s = " ".join(shlex.quote(str(x)) for x in command) if isinstance(command, list) else str(command)
        # invisible and text-direction characters could make a command look like another one
        found.append({"where": where, "command": "".join(c if c.isprintable() or c == "\n" else f"\\u{ord(c):04x}" for c in s)})

    if "apps" in cfg:
        out["apps"] = []
        for a in cfg["apps"]:
            name = str(a.get("name") or a.get("desktop") or "app")[:60]
            if a.get("command"):
                note(f"App button \u201c{name}\u201d, when opened", a["command"])
            if a.get("close_command"):
                note(f"App button \u201c{name}\u201d, when closed", a["close_command"])
            a = {k: v for k, v in a.items() if k not in ("command", "close_command")}
            if a.get("desktop"):
                out["apps"].append(a)  # without a command and an installed app there's nothing left to open
    if "actions" in cfg:
        out["actions"] = []
        for a in cfg["actions"]:
            if isinstance(a, dict) and a.get("command"):
                note(f"Quick action \u201c{str(a.get('label') or 'Custom')[:60]}\u201d", a["command"])
            else:
                out["actions"].append(a)
    if cfg.get("screenshot_command"):
        note("Screenshot button", cfg["screenshot_command"])
        out.pop("screenshot_command")
    return out, found


def import_profile(prof):
    """Check a profile and return its settings for the settings page to show (saved with Save)."""
    import base64
    if not isinstance(prof, dict) or prof.get("edgedeck_profile") != 1 or not isinstance(prof.get("config"), dict):
        raise ValueError("this isn't an EdgeDeck settings file")
    # (the background and the sound are files on the computer it came from; the picture itself is in the profile)
    cfg = {k: v for k, v in prof["config"].items() if k in DEFAULT_CONFIG and k not in ("background_image", "alert_sound_file")}
    if "plugins" in cfg and "plugins_added" not in cfg:
        cfg = plugmod.carry_over(cfg)
    for k in ("apps", "actions"):
        if k in cfg:
            cfg[k] = [x for x in cfg[k] if isinstance(x, (dict, str) if k == "actions" else dict)] if isinstance(cfg[k], list) else []
    safe, commands = without_commands(cfg)
    data = prof.get("background") or ""
    m = re.match(r"^data:(image/(?:jpeg|png|webp));base64,(.+)$", data, re.S)
    if m:
        folder = os.path.join(os.path.dirname(STATE["config_path"]), "backgrounds")
        os.makedirs(folder, exist_ok=True)
        ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[m.group(1)]
        dest = os.path.join(folder, f"background-{int(time.time())}{ext}")
        with open(dest, "wb") as f:
            f.write(base64.b64decode(m.group(2)))
        cfg["background_image"] = safe["background_image"] = dest
    return {"ok": True, "config": safe, "commands": commands, "config_with_commands": cfg}


def remove_integration():
    """Undo everything EdgeDeck set up outside its own Flatpak folder."""
    dest = os.path.expanduser(f"~/.local/share/kwin/scripts/{KWIN_SCRIPT}")
    shutil.rmtree(dest, ignore_errors=True)
    if shutil.which("kwriteconfig6"):
        kw = ["kwriteconfig6", "--file", "kwinrc"]
        for args in (["--group", "Plugins", "--key", f"{KWIN_SCRIPT}Enabled"],
                     ["--group", f"Script-{KWIN_SCRIPT}", "--key", "PanelScreen"],
                     ["--group", f"Script-{KWIN_SCRIPT}", "--key", "KeepWindowsOff"]):
            subprocess.run(kw + args + ["--delete"], capture_output=True, timeout=3)
        bus = ["busctl", "--user", "call", "org.kde.KWin"]
        subprocess.run(bus + ["/Scripting", "org.kde.kwin.Scripting", "unloadScript", "s", KWIN_SCRIPT], capture_output=True, timeout=3)
        subprocess.run(bus + ["/KWin", "org.kde.KWin", "reconfigure"], capture_output=True, timeout=3)
    for p in (f"~/.config/autostart/{updater.APP_ID}.desktop", "~/.cache/edgedeck-update"):
        p = os.path.expanduser(p)
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else (os.path.exists(p) and os.remove(p))


def uninstall():
    remove_integration()
    scope = updater.install_scope()
    if not scope:
        return {"ok": True, "removed": "integration only (this copy isn't an installed Flatpak)"}
    # Runs outside our process tree: stopping the app stops this service too. --delete-data
    # removes the settings, background pictures and this service's copy in ~/.var/app.
    subprocess.Popen(["sh", "-c", f"sleep 1; flatpak kill {updater.APP_ID}; sleep 1; "
                      f"flatpak uninstall {scope} -y --noninteractive --delete-data {updater.APP_ID}"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True, "removed": "everything"}


# ---------- a quiet start: no popups for a few minutes after the computer or EdgeDeck starts ----------
SERVICE_START = time.monotonic()


def quiet_start(cfg):
    """You just switched the computer on: the first thing to see isn't a popup. Counted from whichever came
    later, the computer starting or this service starting (e.g. after an update)."""
    try:
        mins = max(0, min(30, int(cfg.get("quiet_start", 3) or 0)))
    except (TypeError, ValueError):
        mins = 3
    if not mins:
        return False
    try:
        with open("/proc/uptime") as f:
            up = float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        up = 1e9
    return min(up, time.monotonic() - SERVICE_START) < mins * 60


# ---------- media (MPRIS over busctl) ----------
MPRIS_PATH, MPRIS_IFACE = "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player"
_media = {"art": None, "player": None, "players": [], "players_t": 0}
PLAYERS_EVERY = 5  # seconds between looking for other players; the one we show is read every time


def busctl(*args, timeout=2):
    r = subprocess.run(["busctl", "--user", *args], capture_output=True, text=True, timeout=timeout)
    return r.stdout if r.returncode == 0 else None


def mpris_prop(player, prop):
    out = busctl("get-property", player, MPRIS_PATH, MPRIS_IFACE, prop, "--json=short")
    try:
        return json.loads(out)["data"] if out else None
    except Exception:
        return None


def mpris_props(player, *props):
    """Several properties in one busctl call (it prints one JSON line each); None for any it couldn't read."""
    out = busctl("get-property", player, MPRIS_PATH, MPRIS_IFACE, *props, "--json=short")
    vals = []
    for line in (out or "").splitlines()[:len(props)]:
        try:
            vals.append(json.loads(line)["data"])
        except Exception:
            vals.append(None)
    return vals + [None] * (len(props) - len(vals))


def _is_panel(name):
    """A video playing in a website on the panel (YouTube, Kick): the panel's own WebKit, named after this app."""
    n = name.lower()
    return "karaborg.edgedeck" in n or n.startswith("org.mpris.mediaplayer2.webkit.instance")


def _wanted(name, prefer):
    return _is_panel(name) if prefer in PANEL_SITES else bool(prefer) and name.lower().startswith(f"org.mpris.mediaplayer2.{prefer}")


PANEL_SITES = ("youtube", "kick")


def _pick_player(prefer=""):
    """The player to show: one that's playing, else paused, else any; the current one wins a tie. While a site
    or Spotify is open on the panel, its player comes first, whatever your browser is doing."""
    out = busctl("list", "--json=short")
    try:
        players = [x["name"] for x in json.loads(out or "[]") if x.get("name", "").startswith("org.mpris.MediaPlayer2.")]
    except Exception:
        players = []
    _media["players"], _media["players_t"] = players, time.time()
    best = None
    for p in players:
        status = mpris_prop(p, "PlaybackStatus")
        if status is None:
            continue
        rank = {"Playing": 0, "Paused": 1}.get(status, 2) - (0.5 if p == _media["player"] else 0) - (10 if _wanted(p, prefer) else 0)
        if best is None or rank < best[0]:
            best = (rank, p)
    _media["player"] = best[1] if best else None
    _media["prefer"] = prefer


def media_state(prefer=None):
    # Looking through every player costs a few programs per poll, so do it every few seconds, or when the
    # one we show stops answering, or when the panel opened or left a site (so it switches at once).
    if prefer is None:  # not from the panel's poll: keep what the panel last asked for
        prefer = _media.get("prefer", "")
    prefer = prefer if prefer in PANEL_SITES + ("spotify",) else ""
    if ((not _media["player"] and time.time() - _media["players_t"] >= 3) or time.time() - _media["players_t"] >= PLAYERS_EVERY
            or prefer != _media.get("prefer", "")
            or (prefer and not _wanted(_media["player"], prefer) and time.time() - _media["players_t"] >= 1.5)):
        _pick_player(prefer)
    if not _media["player"]:
        return {"active": False}
    status, meta, pos = mpris_props(_media["player"], "PlaybackStatus", "Metadata", "Position")
    if status is None:  # it went away
        _pick_player(prefer)
        if not _media["player"]:
            return {"active": False}
        status, meta, pos = mpris_props(_media["player"], "PlaybackStatus", "Metadata", "Position")
        if status is None:
            return {"active": False}
    player = _media["player"]
    meta = meta or {}

    def g(k, default=None):
        v = meta.get(k)
        return v["data"] if isinstance(v, dict) and "data" in v else default
    artist = g("xesam:artist", [])
    if isinstance(artist, list):
        artist = ", ".join(a for a in artist if a)
    art = g("mpris:artUrl")
    _media["art"] = art
    art_out = (f"/api/art?v={abs(hash(art))}&k={picture_key('picture')}" if art.startswith("file://") else art) if art else None
    # a live stream: browsers report "endless" (the largest number there is) or nothing as its length
    length = (g("mpris:length", 0) or 0) / 1e6
    live = length > 7 * 86400
    if live:
        length = 0
    app = "edgedeck" if _is_panel(player) else player.replace("org.mpris.MediaPlayer2.", "").split(".")[0]
    return {"active": True, "app": app, "status": status,
            "title": g("xesam:title", ""), "artist": artist or "", "album": g("xesam:album", ""), "art": art_out,
            "length": length, "position": (pos or 0) / 1e6, "live": live}


# ---------- lyrics for what's playing (LRCLIB: free, open, no key) ----------
_lyrics = {}  # (title, artist) -> (time, answer)
LYRICS_TTL, LYRICS_MISS_TTL = 6 * 3600, 600


def _lrc(text):
    """"[01:02.34] line" -> [[62.34, "line"], ...]"""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"^\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)$", line.strip())
        if m:
            out.append([int(m.group(1)) * 60 + float(m.group(2)), m.group(3)])
    return out


def lyrics_now():
    """Lyrics of the song playing now: {"title", "artist", "synced": [[s, line]] or None, "plain"} or {"none": True}."""
    if not load_config().get("side_extra", True):
        return {"none": True}
    st = media_state()
    title, artist = (st.get("title") or "").strip(), (st.get("artist") or "").strip()
    if not st.get("active") or not title or not artist or st.get("app") in ("firefox", "chromium", "chrome", "brave", "edgedeck"):
        return {"none": True}
    key = (title.lower(), artist.lower())
    hit = _lyrics.get(key)
    if hit and time.time() - hit[0] < (LYRICS_TTL if not hit[1].get("none") else LYRICS_MISS_TTL):
        return hit[1]
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen
    ua = {"User-Agent": f"EdgeDeck/{VERSION} (https://github.com/Karaborg/edgedeck)"}
    ans = {"none": True}
    try:
        q = {"track_name": title, "artist_name": artist.split(",")[0].strip()}
        if st.get("album"):
            q["album_name"] = st["album"]
        if st.get("length"):
            q["duration"] = int(round(st["length"]))
        try:
            d = json.loads(urlopen(Request("https://lrclib.net/api/get?" + urlencode(q), headers=ua), timeout=6).read())
        except Exception:  # no exact match: search, and take the closest length
            res = json.loads(urlopen(Request("https://lrclib.net/api/search?" + urlencode({"q": f"{title} {q['artist_name']}"}),
                                             headers=ua), timeout=6).read()) or []
            res = [r for r in res if r.get("plainLyrics") or r.get("syncedLyrics")]
            ln = st.get("length") or 0
            d = min(res, key=lambda r: abs((r.get("duration") or 0) - ln)) if res else None
        if d and (d.get("syncedLyrics") or d.get("plainLyrics")) and not d.get("instrumental"):
            ans = {"title": title, "artist": artist, "synced": _lrc(d.get("syncedLyrics")) or None,
                   "plain": (d.get("plainLyrics") or "")[:20000]}
        elif d and d.get("instrumental"):
            ans = {"title": title, "artist": artist, "instrumental": True}
    except Exception:
        pass
    if len(_lyrics) > 300:
        _lyrics.clear()
    _lyrics[key] = (time.time(), ans)
    return ans


def media_command(cmd):
    m = {"playpause": "PlayPause", "next": "Next", "previous": "Previous", "pause": "Pause"}.get(cmd)
    if not m or not _media["player"]:
        return False
    return busctl("call", _media["player"], MPRIS_PATH, MPRIS_IFACE, m) is not None


def pause_media():
    try:
        if media_state().get("status") == "Playing":
            media_command("pause")
    except Exception:
        pass


# ---------- buttons ----------
def refresh_session_env():
    """Pick up the current desktop session variables (DISPLAY, WAYLAND_DISPLAY, XDG_SESSION_ID, ...)
    so launched apps and session commands work even if we started before the session was ready."""
    try:
        out = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True, timeout=2).stdout
    except Exception:
        return
    for line in out.splitlines():
        k, sep, v = line.partition("=")
        if sep and k and k not in ("PATH", "EDGEDECK_TOKEN") and not v.startswith("$"):
            os.environ[k] = v


def macro_list(cfg):
    """The Macros plugin's buttons (empty when it's off)."""
    try:
        return plugmod.call("macros", "list", {}, cfg, os.path.dirname(STATE["config_path"]))
    except Exception:
        return []


def describe_action(a, cfg, macros):
    if isinstance(a, dict) and a.get("macro"):
        m = next((x for x in macros if x["id"] == a["macro"]), None)
        return m and {"id": "macro", "macro": m["id"], "label": m["label"], "icon": "macro", "macro_icon": m["icon"],
                      "color": m["color"], "hold": bool(a.get("hold"))}
    return actions.describe(a, cfg.get("action_hold"))


def layout():
    cfg = load_config()
    lst = cfg.get("actions", [])
    macros = macro_list(cfg) if any(isinstance(a, dict) and a.get("macro") for a in lst) else []
    acts = [describe_action(a, cfg, macros) for a in lst]
    return {"version": VERSION, "rev": STATE["mtime"], "apps": [a.public() for a in STATE["apps"][:MAX_APPS]],
            "actions": [dict(a, index=i) for i, a in enumerate(acts) if a]}


def button_state():
    cfg = load_config()
    inst = appmod.flatpak_instances()
    table = appmod.proc_table()
    out = {"rev": STATE["mtime"], "apps": {a.id: a.running(inst, table) for a in STATE["apps"]},
           "volume": actions.volume_state()}
    ids = {a if isinstance(a, str) else "" for a in cfg.get("actions", [])}
    if "mic" in ids:
        out["mic"] = actions.mic_state()
    if "output" in ids:
        out["output"] = actions.output_state(cfg.get("output_names") or {})
    return out


def run_app(index, op):
    load_config()
    if not (0 <= index < len(STATE["apps"])) or op not in ("open", "focus", "close"):
        return None
    a = STATE["apps"][index]
    inst = appmod.flatpak_instances()
    return a.open(inst) if op == "open" else a.toggle() if op == "focus" else a.close(inst)


def run_action(index):
    cfg = load_config()
    lst = cfg.get("actions", [])
    if not (0 <= index < len(lst)):
        return None
    entry = lst[index]
    if isinstance(entry, dict) and entry.get("macro"):
        try:
            plugmod.call("macros", "run", {"id": entry["macro"]}, cfg, os.path.dirname(STATE["config_path"]))
            return ""
        except Exception as ex:
            return {"error": str(ex)}
    if isinstance(entry, dict) and entry.get("command"):
        c = entry["command"]
        actions.spawn(c if isinstance(c, list) else ["sh", "-c", c])
        return ""
    names = cfg.get("output_names") or {}
    return {
        "mic": actions.mic_toggle,
        "output": lambda: actions.output_cycle(names),
        "screenshot": lambda: actions.screenshot(cfg.get("screenshot_command")),
        "night": lambda: actions.screens_off(pause_media),
        "playpause": lambda: str(media_command("playpause")),
        "lock": lambda: actions.session("lock"),
        "sleep": lambda: actions.session("sleep"),
        "restart": lambda: actions.session("restart"),
        "shutdown": lambda: actions.session("shutdown"),
        "windows": actions.restart_to_windows,
    }.get(entry, lambda: None)()


REAL_FS = {"ext4", "ext3", "btrfs", "xfs", "f2fs", "ntfs", "ntfs3", "fuseblk", "vfat", "exfat", "bcachefs", "zfs"}


def mounts():
    """Real disks for the settings page: one entry per device (btrfs subvolumes and bind mounts
    of the same device count once), larger than 2 GB."""
    by_dev, dev_of = {}, {}
    try:
        lines = open("/proc/mounts").read().splitlines()
    except OSError:
        return []
    for line in lines:
        dev, mnt, fs = line.split()[:3]
        mnt = mnt.replace("\\040", " ")
        if fs not in REAL_FS or mnt.startswith(("/boot", "/efi", "/snap", "/run/", "/sysroot", "/usr")):
            continue
        try:
            st, sv = os.stat(mnt), os.statvfs(mnt)
        except OSError:
            continue
        dev_of[st.st_dev] = dev
        total = sv.f_blocks * sv.f_frsize
        if total >= 2 * 1024 ** 3:
            by_dev.setdefault(dev, {"device": dev, "total": total, "paths": []})["paths"].append(mnt)

    def device(path):
        try:
            return dev_of.get(os.stat(os.path.expanduser(path)).st_dev)
        except OSError:
            return None
    # name each disk the way the user knows it: as configured, else home, else /, else its mount point
    preferred = [d.get("path") for d in (load_config().get("disks") or []) if isinstance(d, dict)]
    preferred += [os.path.expanduser("~"), "/"]
    out = []
    for dev, m in by_dev.items():
        path = next((p for p in preferred if p and device(p) == dev), None)
        path = path or sorted(m["paths"], key=lambda p: (p.startswith(("/etc", "/var")) and p.count("/") < 3, len(p)))[0]
        out.append({"path": path, "device": dev, "total": m["total"]})
    return sorted(out, key=lambda m: m["path"])


# ---------- HTTP ----------
def same(given, secret):
    return bool(secret) and hmac.compare_digest(str(given or "").encode("utf-8", "replace"), secret.encode())


def picture_key(kind):
    """<img> and backgrounds can't send the token, so pictures open with a key in their address. It's made from the
    token, one for each kind, and opens nothing else."""
    return hmac.new(STATE["token"].encode(), b"pictures:" + kind.encode(), "sha256").hexdigest()[:32]


# The panel and the settings page: only their own scripts, never inside another page. (Pictures: album art can come from anywhere.)
PAGE_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: http: https:; "
            "media-src 'self' blob:; connect-src 'self' https://api.open-meteo.com https://geocoding-api.open-meteo.com; "
            "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# Plugin screens and web wallpapers: always cut off from the panel (like their frame), even when opened by themselves.
FRAME_CSP = "sandbox allow-scripts; object-src 'none'; base-uri 'none'; frame-ancestors 'self'"
PICTURE_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def version_string(self):
        return "EdgeDeck"

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def has_token(self):
        return same(self.headers.get("X-EdgeDeck-Token"), STATE["token"])

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, csp=PICTURE_CSP):
        try:
            with open(path, "rb") as f:
                body = f.read()
        except Exception:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Security-Policy", csp)
        if csp == PAGE_CSP:
            self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_stream(self, path):
        """A big file (a video wallpaper) in pieces, with byte ranges so the video can loop and seek."""
        try:
            size = os.path.getsize(path)
            f = open(path, "rb")
        except OSError:
            return self.send_error(404)
        with f:
            start, end = 0, size - 1
            m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "") or "")
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path)[0] or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Security-Policy", FRAME_CSP)
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Cache-Control", "max-age=3600")
            self.end_headers()
            f.seek(start)
            left = end - start + 1
            try:
                while left > 0:
                    chunk = f.read(min(left, 1 << 20))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def host_ok(self):
        # Blocks DNS-rebinding: a web page that points its own domain at 127.0.0.1 sends its own Host header.
        return self.headers.get("Host") in (f"127.0.0.1:{STATE['port']}", f"localhost:{STATE['port']}")

    def may_read(self, path):
        """Everything under /api/ needs the token, except the app's own "are you there?" and pictures with their key.
        The pages, scripts and plugin screens themselves are open: they're the same for everyone."""
        if not path.startswith("/api/") or path == "/api/ping" or self.has_token():
            return True
        if path.startswith("/api/wallpaper/"):  # in the path, so that what a web wallpaper loads has it too
            return same(path.split("/")[3], picture_key("wallpaper"))
        kind = "icon" if path.startswith("/api/icon/") else "picture" if path in ("/api/background", "/api/art") else None
        return bool(kind) and same((parse_qs(urlparse(self.path).query).get("k") or [""])[0], picture_key(kind))

    def do_GET(self):
        if not self.host_ok():
            return self.send_error(403)
        path = urlparse(self.path).path
        if not self.may_read(path):
            return self.send_error(403)
        if path == "/api/pictures":
            return self.send_json({k: picture_key(k) for k in ("icon", "picture", "wallpaper")})
        if path == "/api/ping":
            STATE["ping"] = time.monotonic()
            return self.send_json({"ok": True})
        if path == "/api/stats":
            if "lite" not in parse_qs(urlparse(self.path).query, keep_blank_values=True):
                SAMPLER.full_until = time.time() + 5  # the system monitor is on screen
            with SAMPLER.lock:
                return self.send_json(SAMPLER.data)
        if path == "/api/media":
            try:
                return self.send_json(media_state((parse_qs(urlparse(self.path).query).get("prefer") or [""])[0]))
            except Exception:
                return self.send_json({"active": False})
        if path == "/api/lyrics":
            try:
                return self.send_json(lyrics_now())
            except Exception:
                return self.send_json({"none": True})
        if path == "/api/config":
            return self.send_json(load_config())
        if path == "/api/layout":
            return self.send_json(layout())
        if path == "/api/state":
            return self.send_json(button_state())
        if path == "/api/installed-apps":
            return self.send_json(appmod.installed_apps())
        if path == "/api/outputs":
            return self.send_json(actions.sinks())
        if path == "/api/update":
            # "?force" has no value, and parse_qs drops blank values unless asked to keep them
            force = "force" in parse_qs(urlparse(self.path).query, keep_blank_values=True)
            return self.send_json({**updater.check(VERSION, force), **updater.status()})
        if path == "/api/screenshot-tools":
            return self.send_json(actions.screenshot_tools())
        if path == "/api/devices":
            return self.send_json(devmod.all_devices())
        if path == "/api/alerts":
            cfg = load_config()
            if quiet_start(cfg):  # just started: no popups yet (a water reminder counts from after this)
                return self.send_json([])
            return self.send_json(plugmod.alerts(cfg, os.path.dirname(STATE["config_path"])))
        if path == "/api/plugins":
            cfg = load_config()
            on = {m["id"] for m in plugmod.enabled(cfg)}
            out = [dict(m, enabled=m["id"] in on) for m in plugmod.manifests()]
            if "all" in parse_qs(urlparse(self.path).query, keep_blank_values=True):  # for Settings
                root, fits = os.path.dirname(STATE["config_path"]), plugmod.suggested()
                out = [dict(m, has_data=plugmod.has_data(m["id"], root), suggested=m["id"] in fits) for m in out]
            return self.send_json(out)
        if path.startswith("/plugins/"):
            _, _, pid, *rest = path.split("/")
            fp = plugmod.file_path(pid, "/".join(rest))
            if not fp or fp.endswith(".py"):
                return self.send_error(404)
            return self.send_file(fp, FRAME_CSP)
        if path == "/api/macros":
            return self.send_json(macro_list(load_config()))
        if path == "/api/catalog":
            return self.send_json(actions.catalog())
        if path == "/api/mounts":
            return self.send_json(mounts())
        if path.startswith("/api/icon/"):
            key = unquote(path.rsplit("/", 1)[1])
            if key.startswith("desktop:"):  # icon for the settings picker
                p = appmod.desktop_files().get(key[8:])
                e = appmod.parse_desktop(p) if p else None
                icon = appmod.find_icon(e.get("Icon")) if e else None
            elif key.startswith("icon:"):  # a themed icon by name (notifications); never a path
                icon = appmod.find_icon(key[5:]) if re.fullmatch(r"[A-Za-z0-9._-]{1,100}", key[5:]) else None
            else:
                load_config()
                icon = next((a.icon for a in STATE["apps"] if a.id == key), None)
            return self.send_file(icon) if icon else self.send_error(404)
        if path == "/api/wallpapers":
            return self.send_json({"items": wallpapers.items(force=bool(parse_qs(urlparse(self.path).query).get("fresh")))})
        if path.startswith("/api/wallpaper/"):
            wid, _, rel = path[len("/api/wallpaper/"):].partition("/")[2].partition("/")  # (the key comes first)
            fp = wallpapers.file_path(unquote(wid), unquote(rel))
            return self.send_stream(fp) if fp else self.send_error(404)
        if path == "/api/background":
            bgp = os.path.expanduser(str(load_config().get("background_image") or ""))
            want = parse_qs(urlparse(self.path).query).get("path", [""])[0]
            folder = os.path.realpath(os.path.join(os.path.dirname(STATE["config_path"]), "backgrounds")) + os.sep
            if want and (os.path.realpath(want).startswith(folder) or want == bgp):
                bgp = want  # preview of a picture uploaded in settings but not saved yet
            if bgp and (mimetypes.guess_type(bgp)[0] or "").startswith("image/"):
                return self.send_file(bgp)
            return self.send_error(404)
        if path == "/api/art":
            url = _media["art"] or ""
            fp = unquote(urlparse(url).path) if url.startswith("file://") else ""
            if fp and (mimetypes.guess_type(fp)[0] or "").startswith("image/"):
                return self.send_file(fp)
            return self.send_error(404)
        if path == "/":
            path = "/index.html"
        fp = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
        if not fp.startswith(WEB + os.sep):
            return self.send_error(403)
        return self.send_file(fp, PAGE_CSP)

    def do_POST(self):
        path = urlparse(self.path).path
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[:2] == ["api", "hook"]:  # events from other programs, with the hook key
            if not self.host_ok() or not same(self.headers.get("X-EdgeDeck-Hook-Key"), STATE.get("hook_key")):
                return self.send_error(403)
            if not plugmod.allows(parts[2], "hooks"):
                return self.send_error(404)
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                payload = json.loads(self.rfile.read(min(n, 1 << 20)) or b"{}") if n else {}
                return self.send_json({"ok": True, "result": plugmod.call(parts[2], "hook", payload, load_config(),
                                                                          os.path.dirname(STATE["config_path"]))})
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if not self.host_ok() or not self.has_token():
            return self.send_error(403)
        refresh_session_env()
        if path == "/api/update":
            return self.send_json({"ok": updater.start_update(VERSION)})
        if path == "/api/uninstall":
            return self.send_json(uninstall())
        if path == "/api/export":
            return self.send_json(export_profile())
        if path == "/api/import":
            try:
                n = int(self.headers.get("Content-Length", "0"))
                return self.send_json(import_profile(json.loads(self.rfile.read(min(n, 60 << 20)))))
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if path == "/api/chime":  # the panel shows a popup (or settings' Test button)
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(min(n, 4096)) or b"{}") if n else {}
            except ValueError:
                body = {}
            cfg = dict(load_config())
            if isinstance(body, dict) and body.get("test"):  # settings may test values not saved yet
                for k in ("alert_volume", "alert_sound_file"):
                    if k in body:
                        cfg[k] = body[k]
            return self.send_json({"ok": True, "played": sound.play(cfg, os.path.dirname(STATE["config_path"]),
                                                                    test=bool(isinstance(body, dict) and body.get("test")))})
        if path == "/api/alert-sound":  # an uploaded sound; the settings page saves its path with Save
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                if not 0 < n <= sound.MAX_BYTES:
                    raise ValueError("pick a sound file under 3 MB")
                dest = sound.save_upload(os.path.dirname(STATE["config_path"]), self.rfile.read(n))
                return self.send_json({"ok": True, "path": dest, "name": os.path.basename(dest)})
            except ValueError as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if path == "/api/background":
            # the settings page sends the image already cropped to the panel's shape
            n = int(self.headers.get("Content-Length", "0"))
            ctype = self.headers.get("Content-Type", "")
            ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}.get(ctype)
            if not ext or not 0 < n <= 40 << 20:
                return self.send_json({"ok": False, "error": "send a JPEG, PNG or WebP image under 40 MB"}, 400)
            folder = os.path.join(os.path.dirname(STATE["config_path"]), "backgrounds")
            os.makedirs(folder, exist_ok=True)
            # keep a few recent ones (the saved config may still point to the previous image)
            for old in sorted(os.listdir(folder))[:-3]:
                if os.path.join(folder, old) != os.path.expanduser(str(load_config().get("background_image") or "")):
                    os.remove(os.path.join(folder, old))
            dest = os.path.join(folder, f"background-{int(time.time())}{ext}")
            with open(dest, "wb") as f:
                f.write(self.rfile.read(n))
            return self.send_json({"ok": True, "path": dest})
        if path == "/api/plugin-layout":  # the apps page: order and favourites, set on the panel itself
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(min(n, 1 << 16)) or b"{}")
                ok = lambda l: isinstance(l, list) and len(l) <= 200 and all(isinstance(x, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", x) for x in l)

                def change(cfg):
                    cfg = dict(cfg)
                    for k in ("plugin_order", "plugin_favs"):
                        if k in body:
                            if not ok(body[k]):
                                raise ValueError("bad list")
                            cfg[k] = list(dict.fromkeys(body[k]))
                    if "home_screen" in body:  # "Main view" on a tile in the apps page's edit mode
                        h = body["home_screen"]
                        if h != "system" and h not in {m["id"] for m in plugmod.enabled(cfg)}:
                            raise ValueError("not a plugin that's on")
                        cfg["home_screen"] = h
                    return cfg
                save_config(change)
                return self.send_json({"ok": True, "rev": STATE["mtime"]})
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if path == "/api/plugin-ready":  # Settings' progress bar: answers once an added plugin has started
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                pid = json.loads(self.rfile.read(min(n, 1 << 16)) or b"{}").get("id")
                if pid not in {m["id"] for m in plugmod.enabled(load_config())}:
                    raise ValueError("no such plugin")
                plugmod.ready(pid)
                return self.send_json({"ok": True})
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if path == "/api/plugin-set":  # Settings: add a plugin, or remove it (with "forget": and what it saved)
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                body = json.loads(self.rfile.read(min(n, 1 << 16)) or b"{}")
                pid, on = body.get("id"), body.get("on")
                if not isinstance(on, bool) or pid not in {m["id"] for m in plugmod.manifests()}:
                    raise ValueError("no such plugin")

                def change(cfg):
                    plugs = {k: v for k, v in (cfg.get("plugins") or {}).items() if isinstance(v, dict)}
                    plugs[pid] = {"enabled": on} if body.get("forget") else {**plugs.get(pid, {}), "enabled": on}
                    cfg = {**cfg, "plugins": plugs}
                    if not on:
                        cfg["plugin_favs"] = [x for x in cfg.get("plugin_favs") or [] if x != pid]
                        if cfg.get("home_screen") == pid:
                            cfg["home_screen"] = "system"
                    return cfg
                save_config(change)
                res = {"ok": True, "rev": STATE["mtime"], **{k: load_config()[k] for k in ("plugins", "plugin_favs", "home_screen")}}
                if body.get("forget") and not on:
                    root = os.path.dirname(STATE["config_path"])
                    res["forgotten"] = plugmod.forget(pid, root).wait(15) and not plugmod.has_data(pid, root)
                return self.send_json(res)
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if path == "/api/config":
            try:
                n = int(self.headers.get("Content-Length", "0"))
                cfg = json.loads(self.rfile.read(min(n, 1 << 20)))
                if not isinstance(cfg, dict):
                    raise ValueError("config must be an object")
                save_config(lambda now: {**cfg, "plugin_order": now.get("plugin_order", [])})  # the panel owns the order
                return self.send_json({"ok": True, "rev": STATE["mtime"]})
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if len(parts) == 4 and parts[:2] == ["api", "plugin"]:
            try:
                n = int(self.headers.get("Content-Length", "0") or 0)
                payload = json.loads(self.rfile.read(min(n, 8 << 20)) or b"{}") if n else {}
                res = plugmod.call(parts[2], parts[3], payload, load_config(), os.path.dirname(STATE["config_path"]))
                return self.send_json({"ok": True, "result": res})
            except Exception as ex:
                return self.send_json({"ok": False, "error": str(ex)}, 400)
        if len(parts) == 4 and parts[:2] == ["api", "app"] and parts[2].isdigit():
            res = run_app(int(parts[2]), parts[3])
        elif len(parts) == 3 and parts[:2] == ["api", "action"] and parts[2].isdigit():
            res = run_action(int(parts[2]))
        elif len(parts) == 3 and parts[:2] == ["api", "force"] and parts[2] in ("restart", "shutdown"):
            res = actions.force(parts[2])
        elif len(parts) == 3 and parts[:2] == ["api", "windows"] and parts[2] in ("cancel", "undo"):
            res = actions.cancel_password() if parts[2] == "cancel" else actions.undo_windows()
        elif len(parts) == 3 and parts[:2] == ["api", "volume"]:
            return self.send_json({"ok": True, "volume": actions.set_volume(parts[2])})
        elif len(parts) == 3 and parts[:2] == ["api", "media"]:
            return self.send_json({"ok": media_command(parts[2])})
        else:
            return self.send_error(404)
        if res is None:
            return self.send_error(404)
        return self.send_json({"ok": True, "out": res, "state": button_state()})


def default_disks():
    out = []
    for m in mounts():
        p = m["path"]
        label = "System" if p == "/" else "Home" if p == os.path.expanduser("~") else os.path.basename(p.rstrip("/")) or p
        out.append({"path": p, "label": label})
    return out


SAMPLER = Sampler(load_config, default_disks)


def write_hook_file():
    """Other programs on this computer (e.g. Claude Code hooks) send plugin events to
    POST /api/hook/<plugin> with this key. It stays the same across restarts; the port is refreshed."""
    path = os.path.join(os.path.dirname(STATE["config_path"]), "hook.json")
    key = (store.read(path, None, dict) or {}).get("key")
    STATE["hook_key"] = key if isinstance(key, str) and len(key) >= 32 else secrets.token_urlsafe(32)
    store.write(path, {"port": STATE["port"], "key": STATE["hook_key"]})  # readable by you only


def slept():
    """Seconds this computer has spent asleep since it started (Linux: one clock counts sleep, the other doesn't)."""
    try:
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)
    except (AttributeError, OSError):
        return 0


def watch(limit):
    """Leave when the app died without stopping us (crash, kill), and tell the plugins when the computer woke up.
    Sleep isn't silence from the app: the clock here stands still meanwhile, and if we were stopped ourselves
    (systemd freezes programs around a sleep) the app gets its full time again."""
    STATE["ping"] = tick = time.monotonic()
    asleep = slept()
    while True:
        time.sleep(2)
        now = time.monotonic()
        if now - tick > 5:
            STATE["ping"] = now
        tick = now
        if limit and now - STATE["ping"] >= limit:
            print("app is gone, exiting", flush=True)
            os._exit(0)
        s = slept()
        if s - asleep > 5:
            print(f"the computer slept for {int(s - asleep)} s", flush=True)
            threading.Thread(target=lambda: plugmod.resume_all(load_config(), os.path.dirname(STATE["config_path"])),
                             daemon=True).start()
        asleep = s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=os.path.expanduser("~/.config/edgedeck/config.json"))
    ap.add_argument("--port", type=int, default=47815)
    ap.add_argument("--watchdog", type=int, default=0, help="exit if the app hasn't pinged for this many seconds")
    ap.add_argument("--token-stdin", action="store_true", help="read the token from the first line of standard input")
    args = ap.parse_args()
    STATE["config_path"], STATE["port"] = args.config, args.port
    STATE["token"] = os.environ.pop("EDGEDECK_TOKEN", "")
    if args.token_stdin:
        STATE["token"] = sys.stdin.readline().strip()
        null = os.open(os.devnull, os.O_RDONLY)  # nothing started from here should wait on that pipe
        os.dup2(null, 0)
        os.close(null)
    if not STATE["token"]:
        raise SystemExit("no token: use --token-stdin or set EDGEDECK_TOKEN")
    load_config()
    threading.Thread(target=apply_integration, daemon=True).start()
    threading.Thread(target=SAMPLER.loop, daemon=True).start()
    threading.Thread(target=watch, args=(args.watchdog,), daemon=True).start()
    write_hook_file()
    threading.Thread(target=lambda: plugmod.start_all(load_config(), os.path.dirname(STATE["config_path"])), daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"EdgeDeck {VERSION}: http://127.0.0.1:{args.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
