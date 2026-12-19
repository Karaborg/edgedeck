"""Steam: installed games with covers and play history, read from Steam's own files (no login).
Launches games with steam://rungameid/<appid>."""
import base64
import glob
import os
import shutil
import subprocess
import time
import urllib.request

HOME = os.path.expanduser("~")
ROOTS = [f"{HOME}/.local/share/Steam", f"{HOME}/.steam/steam",
         f"{HOME}/.var/app/com.valvesoftware.Steam/.local/share/Steam"]
TOOLS = ("Proton", "Steam Linux Runtime", "Steamworks Common", "SteamVR")
_cache = {"t": 0, "data": None}


def vdf(text):
    """Valve's KeyValues text format -> nested dicts."""
    toks, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j, buf = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    j += 1
                buf.append(text[j]); j += 1
            toks.append("".join(buf)); i = j + 1
        elif c in "{}":
            toks.append(c); i += 1
        elif c == "/" and text[i:i + 2] == "//":
            while i < n and text[i] != "\n":
                i += 1
        else:
            i += 1
    stack, cur, key = [], {}, None
    for t in toks:
        if t == "{":
            new = {}
            cur[key] = new
            stack.append(cur); cur, key = new, None
        elif t == "}":
            cur, key = stack.pop() if stack else cur, None
        elif key is None:
            key = t
        else:
            cur[key] = t; key = None
    return cur


def _read(path):
    try:
        return vdf(open(path, encoding="utf-8", errors="replace").read())
    except OSError:
        return {}


def steam_root():
    return next((r for r in ROOTS if os.path.isdir(os.path.join(r, "steamapps"))), None)


def libraries(root):
    lf = _read(os.path.join(root, "steamapps", "libraryfolders.vdf")).get("libraryfolders", {})
    paths = [v.get("path") for v in lf.values() if isinstance(v, dict) and v.get("path")]
    return list(dict.fromkeys(paths or [root]))


def play_history(root):
    """{appid: (last_played, minutes)} from the most recently used Steam account on this computer."""
    configs = glob.glob(os.path.join(root, "userdata", "*", "config", "localconfig.vdf"))
    if not configs:
        return {}
    newest = max(configs, key=os.path.getmtime)
    d = _read(newest)
    apps = d.get("UserLocalConfigStore", {}).get("Software", {}).get("Valve", {}).get("Steam", {}).get("apps", {})
    out = {}
    for appid, v in apps.items():
        if isinstance(v, dict) and ("LastPlayed" in v or "Playtime" in v):
            out[appid] = (int(v.get("LastPlayed", 0) or 0), int(v.get("Playtime", 0) or 0))
    return out


def running_app(root):
    for p in (f"{HOME}/.steam/registry.vdf", os.path.join(os.path.dirname(root), "registry.vdf")):
        d = _read(p)
        try:
            rid = d["Registry"]["HKCU"]["Software"]["Valve"]["Steam"].get("RunningAppID", "0")
            return rid if rid and rid != "0" else None
        except (KeyError, AttributeError):
            continue
    return None


def art_path(root, appid):
    base = os.path.join(root, "appcache", "librarycache")
    for name in (f"{appid}/library_600x900.jpg", f"{appid}_library_600x900.jpg"):
        p = os.path.join(base, name)
        if os.path.isfile(p):
            return p
    # newer caches store localised covers under hashed names: take the biggest picture
    pics = [p for p in glob.glob(os.path.join(base, appid, "*")) if os.path.isfile(p) and not p.endswith((".png", "blur.jpg"))
            and "hero" not in p and "logo" not in p]
    pics = [p for p in pics if p.endswith(".jpg") or "." not in os.path.basename(p)]
    return max(pics, key=os.path.getsize) if pics else None


def games():
    if time.time() - _cache["t"] < 10 and _cache["data"]:
        return _cache["data"]
    root = steam_root()
    if not root:
        return {"installed": False, "games": []}
    hist, running, out = play_history(root), running_app(root), []
    for lib in libraries(root):
        for mf in glob.glob(os.path.join(lib, "steamapps", "appmanifest_*.acf")):
            st = _read(mf).get("AppState", {})
            appid, name = st.get("appid"), st.get("name", "")
            if not appid or name.startswith(TOOLS):
                continue
            flags = int(st.get("StateFlags", "0") or 0)
            todo, done = int(st.get("BytesToDownload", "0") or 0), int(st.get("BytesDownloaded", "0") or 0)
            last, mins = hist.get(appid, (0, 0))
            out.append({"appid": appid, "name": name, "last_played": last, "minutes": mins,
                        "size": int(st.get("SizeOnDisk", "0") or 0), "playing": appid == running,
                        "updating": bool(flags & 0x400 or flags & 0x2) and todo > done,
                        "progress": round(100 * done / todo) if todo else None, "has_art": bool(art_path(root, appid))})
    out.sort(key=lambda g: (-g["last_played"], g["name"].lower()))
    data = {"installed": True, "games": out, "playing": running}
    _cache.update(t=time.time(), data=data)
    return data


def cdn_cover(appid, data_dir):
    """The 600x900 cover from Steam's public image server, kept in the plugin's folder."""
    path = os.path.join(data_dir, "covers", f"{appid}.jpg")
    for p in (path, os.path.join(data_dir, "covers", f"{appid}.wide.jpg")):
        if os.path.isfile(p):
            return p
    os.makedirs(os.path.dirname(path), exist_ok=True)
    hosts = ("https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps", "https://cdn.cloudflare.steamstatic.com/steam/apps")
    names = ("library_600x900_2x.jpg", "library_600x900.jpg", "header.jpg")  # header: wide, but sharp; last resort
    for url in (f"{h}/{appid}/{n}" for n in names for h in hosts):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "EdgeDeck-steam"}), timeout=8).read()
        except Exception:
            continue
        if len(data) > 20_000:
            with open(path, "wb") as f:
                f.write(data)
            return path
    # Newer games keep their pictures under hashed addresses: ask the store for the header's exact URL.
    try:
        import json as _json
        info = _json.loads(urllib.request.urlopen(urllib.request.Request(
            f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic", headers={"User-Agent": "EdgeDeck-steam"}), timeout=8).read())
        url = ((info.get(appid) or {}).get("data") or {}).get("header_image")
        if url:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "EdgeDeck-steam"}), timeout=8).read()
            if len(data) > 10_000:
                wide = os.path.join(data_dir, "covers", f"{appid}.wide.jpg")
                with open(wide, "wb") as f:
                    f.write(data)
                return wide
    except Exception:
        pass
    return None


def launch(appid):
    url = f"steam://rungameid/{appid}"
    if shutil.which("steam"):
        cmd = ["steam", url]
    else:
        fl = subprocess.run(["flatpak", "list", "--app", "--columns=application"], capture_output=True, text=True).stdout.split()
        if "com.valvesoftware.Steam" not in fl:
            raise LookupError("Steam isn't installed")
        cmd = ["flatpak", "run", "com.valvesoftware.Steam", url]
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def handle(action, payload, ctx):
    if action == "games":
        return games()
    if action == "art":
        appid = str(payload.get("appid", ""))
        if not appid.isdigit():
            return {"data": None}
        root = steam_root()
        p = art_path(root, appid) if root else None
        if not p or os.path.getsize(p) < 40_000:  # missing, or only a small capsule: get the full cover
            p = cdn_cover(appid, ctx["data_dir"]) or p
        if not p or os.path.getsize(p) > 2_000_000:
            return {"data": None}
        return {"data": "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode(), "wide": p.endswith(".wide.jpg")}
    if action == "launch":
        appid = str(payload.get("appid", ""))
        if not appid.isdigit():
            raise ValueError("bad game")
        launch(appid)
        _cache["t"] = 0
        return {"ok": True}
    raise ValueError("unknown action")
