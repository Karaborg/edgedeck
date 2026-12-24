"""Wallpaper Engine (Steam) wallpapers as the panel's background.

Read straight from Steam's folders: what you subscribed to in the Workshop (steamapps/workshop/content/431960)
and your own projects (steamapps/common/wallpaper_engine/projects). Each has a project.json with its title,
type, main file and preview picture. The panel can show:
  - video wallpapers: the video itself, looping and muted;
  - web wallpapers: the page, in a locked-down frame (no access to EdgeDeck);
  - scene and app wallpapers: these need Wallpaper Engine's own renderer (Windows), so their preview is shown.
Nothing is copied or changed; EdgeDeck only reads the files."""
import json
import os
import re
import time

WE_APP = "431960"
HOME = os.path.expanduser("~")
STEAM_ROOTS = [f"{HOME}/.local/share/Steam", f"{HOME}/.steam/steam",
               f"{HOME}/.var/app/com.valvesoftware.Steam/.local/share/Steam"]
ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_cache = {"t": 0, "items": None}


def _libraries():
    """Steam's own folder plus every library listed in its libraryfolders.vdf (other drives)."""
    libs = []
    for r in STEAM_ROOTS:
        if not os.path.isdir(os.path.join(r, "steamapps")):
            continue
        libs.append(r)
        try:
            with open(os.path.join(r, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
                libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', f.read())]
        except OSError:
            pass
    return [p for p in dict.fromkeys(os.path.realpath(x) for x in libs) if os.path.isdir(p)]


def _folders():
    """(id, folder) for every wallpaper found. The id is the Workshop number, or "my-<folder>" for your own."""
    out = []
    for lib in _libraries():
        ws = os.path.join(lib, "steamapps", "workshop", "content", WE_APP)
        we = os.path.join(lib, "steamapps", "common", "wallpaper_engine", "projects")
        for base, prefix in ((ws, ""), (os.path.join(we, "myprojects"), "my-"), (os.path.join(we, "defaultprojects"), "we-")):
            try:
                names = sorted(os.listdir(base))
            except OSError:
                continue
            for n in names:
                if ID.match(prefix + n) and os.path.isfile(os.path.join(base, n, "project.json")):
                    out.append((prefix + n, os.path.join(base, n)))
    return out


def _item(wid, folder):
    try:
        with open(os.path.join(folder, "project.json"), encoding="utf-8-sig") as f:
            p = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(p, dict):
        return None
    kind = str(p.get("type") or "").lower()
    main = str(p.get("file") or "")
    preview = str(p.get("preview") or "")
    ok = lambda rel: rel and _inside(folder, rel)
    if kind == "video" and not (ok(main) and main.lower().endswith((".mp4", ".webm", ".m4v", ".mkv", ".mov"))):
        kind = "scene"  # can't play it: its preview
    if kind == "web" and not (ok(main) and main.lower().endswith((".html", ".htm"))):
        kind = "scene"
    return {"id": wid, "title": str(p.get("title") or wid)[:120], "type": kind or "scene",
            "file": main if kind in ("video", "web") else "", "preview": preview if ok(preview) else "",
            "shows": "video" if kind == "video" else "page" if kind == "web" else "preview"}


def _inside(folder, rel):
    p = os.path.realpath(os.path.join(folder, rel))
    return p.startswith(os.path.realpath(folder) + os.sep) and os.path.isfile(p)


def items(force=False):
    if not force and _cache["items"] is not None and time.time() - _cache["t"] < 30:
        return _cache["items"]
    out = [x for x in (_item(w, f) for w, f in _folders()) if x and (x["shows"] != "preview" or x["preview"])]  # nothing to show: left out
    _cache["items"], _cache["t"] = out, time.time()
    return out


def file_path(wid, rel):
    """The file a wallpaper asks for (its video, page, pictures, scripts), only from inside its own folder."""
    if not ID.match(wid or ""):
        return None
    folder = next((f for w, f in _folders() if w == wid), None)
    if not folder or not rel:
        return None
    p = os.path.realpath(os.path.join(folder, rel))
    return p if p.startswith(os.path.realpath(folder) + os.sep) and os.path.isfile(p) else None
