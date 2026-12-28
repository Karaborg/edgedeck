"""Spotify: what's playing, your playlists, podcasts, albums and liked songs, search and the queue.

Uses Spotify's official Web API with your own free Spotify developer app (its Client ID) and the PKCE
sign-in: you sign in on Spotify's own page in your browser; EdgeDeck never sees your password and has
no client secret. The tokens stay in this plugin's folder (0600). Playback control needs Spotify Premium
(Spotify's rule) and a Spotify app open somewhere (this computer, phone, speaker)."""
import base64
import hashlib
import html
import http.server
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import store  # the service's own safe file saving (server/store.py)

API = "https://api.spotify.com/v1"
AUTH = "https://accounts.spotify.com/authorize"
TOKEN = "https://accounts.spotify.com/api/token"
PORT = 47823
REDIRECT = f"http://127.0.0.1:{PORT}/callback"
SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing playlist-read-private "
          "playlist-read-collaborative user-library-read user-read-recently-played")
URI = re.compile(r"^spotify:(track|episode|album|playlist|show|artist):[A-Za-z0-9]{1,40}$")
ID = re.compile(r"^[A-Za-z0-9]{1,40}$")

_lock = threading.Lock()
_refreshing = threading.Lock()
_login = {"server": None, "state": None, "verifier": None, "error": "", "ctx": None}
_cache = {}


# ---------- stored account ----------
def _path(ctx):
    return os.path.join(ctx["data_dir"], "account.json")


def _load(ctx):
    return store.read(_path(ctx), {}, dict)


def _save(ctx, d):
    store.write(_path(ctx), d)


def _post_form(url, fields):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


# ---------- sign-in (PKCE, a one-off listener on 127.0.0.1 for Spotify's redirect) ----------
class _Callback(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path != "/callback":
            self.send_error(404)
            return
        q = urllib.parse.parse_qs(u.query)
        ok, msg, done = False, "Something went wrong. Try again from EdgeDeck.", True
        if q.get("state", [""])[0] != _login["state"] or not _login["state"]:
            msg, done = "This sign-in link is old. Start again from EdgeDeck.", False  # keep waiting for the real one
        elif q.get("error"):
            msg = "Spotify said: " + q["error"][0][:80]
        elif q.get("code"):
            try:
                ctx = _login["ctx"]
                acct = _load(ctx)
                tok = _post_form(TOKEN, {"grant_type": "authorization_code", "code": q["code"][0], "redirect_uri": REDIRECT,
                                         "client_id": acct.get("client_id", ""), "code_verifier": _login["verifier"]})
                acct.update(access=tok["access_token"], refresh=tok.get("refresh_token", acct.get("refresh")),
                            expires=time.time() + int(tok.get("expires_in", 3600)) - 60)
                _save(ctx, acct)
                ok, msg = True, "Signed in to Spotify. You can close this tab and go back to EdgeDeck."
            except Exception as ex:
                msg = "Couldn't finish signing in: " + str(ex)[:120]
        if done:
            _login["error"] = "" if ok else msg
            _login["state"] = None
        body = (f"<!doctype html><meta charset=utf-8><title>EdgeDeck</title><body style=\"font:18px system-ui;background:#0b0d14;"
                f"color:#eef1f6;display:grid;place-items:center;height:90vh\"><p>{html.escape(msg)}</p>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        if done:
            threading.Thread(target=_stop_listener, args=(self.server,), daemon=True).start()


class _Server(http.server.HTTPServer):
    allow_reuse_address = True


def _stop_listener(s=None):
    s = s or _login["server"]
    if _login["server"] is s:
        _login["server"] = None
    if s:
        try:
            s.shutdown()
            s.server_close()
        except OSError:
            pass


def start_login(ctx):
    acct = _load(ctx)
    if not acct.get("client_id"):
        raise ValueError("add your Client ID first")
    _stop_listener()
    try:
        srv = _Server(("127.0.0.1", PORT), _Callback)
    except OSError:
        raise ValueError(f"port {PORT} is in use; close what's using it and try again")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    _login.update(server=srv, state=secrets.token_urlsafe(16), verifier=verifier, error="", ctx=ctx)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    t = threading.Timer(600, lambda: _login["server"] is srv and _stop_listener(srv))  # give up after 10 minutes
    t.daemon = True
    t.start()  # give up after 10 minutes
    url = AUTH + "?" + urllib.parse.urlencode({"client_id": acct["client_id"], "response_type": "code", "redirect_uri": REDIRECT,
                                               "code_challenge_method": "S256", "code_challenge": challenge,
                                               "state": _login["state"], "scope": SCOPES})
    try:
        subprocess.Popen(["xdg-open", url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        pass
    return {"url": url}


# ---------- Web API ----------
class NotSignedIn(Exception):
    pass


def _fresh(acct):
    return acct.get("access") and time.time() <= acct.get("expires", 0)


def _token(ctx, force=False):
    before = _load(ctx)
    if not before.get("refresh") and not before.get("access"):
        raise NotSignedIn("not signed in")
    if not force and _fresh(before):
        return before["access"]
    # One refresh at a time: Spotify may take each refresh token only once, so a second one with the same token
    # would be turned down and look like you were signed out.
    with _refreshing:
        acct = _load(ctx)
        if _fresh(acct) and acct["access"] != before.get("access"):
            return acct["access"]  # another request just did it
        if not acct.get("refresh"):
            raise NotSignedIn("signed out")
        used, new = acct["refresh"], None
        try:
            new = _post_form(TOKEN, {"grant_type": "refresh_token", "refresh_token": used, "client_id": acct["client_id"]})
        except urllib.error.HTTPError as ex:
            if ex.code not in (400, 401):
                raise
        with store.lock(_path(ctx)):
            acct = _load(ctx)
            if acct.get("refresh") != used:  # you signed out, or in again, meanwhile: leave that as it is
                if _fresh(acct):
                    return acct["access"]
                raise NotSignedIn("signed out")
            if new is None:
                acct.pop("access", None)
                acct.pop("refresh", None)
            else:
                acct.update(access=new["access_token"], refresh=new.get("refresh_token", used),
                            expires=time.time() + int(new.get("expires_in", 3600)) - 60)
            _save(ctx, acct)
    if new is None:
        raise NotSignedIn("Spotify signed EdgeDeck out; sign in again")
    return acct["access"]


def api(ctx, method, path, body=None, query=None):
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    for attempt in (0, 1):
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else
                                     (b"" if method in ("PUT", "POST") else None),
                                     headers={"Authorization": "Bearer " + _token(ctx, force=attempt == 1),
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=12) as r:
                raw = r.read()
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as ex:
            if ex.code == 401 and attempt == 0:
                continue
            try:
                msg = json.loads(ex.read()).get("error", {})
                msg = msg.get("message") if isinstance(msg, dict) else str(msg)
            except Exception:
                msg = ""
            if ex.code == 404 and path.startswith("/me/player"):
                raise ValueError("open Spotify on a device (this computer, your phone, a speaker) first")
            if ex.code == 403 and path.startswith("/me/player"):
                raise ValueError("Spotify only lets Premium accounts control playback")
            if ex.code == 429:
                raise ValueError("Spotify asked us to slow down; try again in a moment")
            raise ValueError(f"Spotify: {msg or ex.code}")


def _img(images, small=False):
    if not images:
        return None
    imgs = sorted((i for i in images if i and i.get("url")), key=lambda i: i.get("width") or 0)
    if not imgs:
        return None
    if small:
        return next((i["url"] for i in imgs if (i.get("width") or 0) >= 160), imgs[-1]["url"])
    return imgs[-1]["url"]


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


def player(ctx):
    p = api(ctx, "GET", "/me/player", query={"additional_types": "episode"})
    if not p:
        return {"active": False}
    it = p.get("item") or {}
    is_ep = it.get("type") == "episode"
    out = {"active": True, "playing": bool(p.get("is_playing")), "progress": p.get("progress_ms") or 0,
           "duration": it.get("duration_ms") or 0, "shuffle": bool(p.get("shuffle_state")), "repeat": p.get("repeat_state", "off"),
           "device": {"id": (p.get("device") or {}).get("id"), "name": (p.get("device") or {}).get("name"),
                      "volume": (p.get("device") or {}).get("volume_percent"),
                      "can_volume": bool((p.get("device") or {}).get("supports_volume", True))},
           "context": (p.get("context") or {}).get("uri"), "title": it.get("name") or "",
           "uri": it.get("uri"), "kind": "episode" if is_ep else "track"}
    if is_ep:
        show = it.get("show") or {}
        out.update(artist=show.get("name", ""), art=_img(it.get("images") or show.get("images")))
    else:
        out.update(artist=", ".join(a.get("name", "") for a in it.get("artists") or []),
                   album=(it.get("album") or {}).get("name", ""), art=_img((it.get("album") or {}).get("images")))
    return out


def _tile(x, kind):
    if not x:
        return None
    sub = {"playlist": lambda: (x.get("owner") or {}).get("display_name", ""),
           "show": lambda: x.get("publisher", ""),
           "album": lambda: ", ".join(a.get("name", "") for a in x.get("artists") or []),
           "artist": lambda: "Artist"}.get(kind, lambda: "")()
    return {"kind": kind, "id": x.get("id"), "uri": x.get("uri"), "name": x.get("name", ""), "sub": sub, "art": _img(x.get("images"), True)}


def _track(t, n=None):
    if not t or not t.get("uri"):
        return None
    ep = t.get("type") == "episode"
    return {"uri": t["uri"], "name": t.get("name", ""), "ms": t.get("duration_ms") or 0,
            "sub": (t.get("release_date", "") if ep else ", ".join(a.get("name", "") for a in t.get("artists") or [])),
            "art": _img(t.get("images") if ep else (t.get("album") or {}).get("images"), True), "n": n}


def library(ctx, kind, offset=0):
    offset = max(0, int(offset or 0))
    if kind == "playlists":
        d = api(ctx, "GET", "/me/playlists", query={"limit": 50, "offset": offset})
        items = [_tile(x, "playlist") for x in d.get("items") or []]
    elif kind == "shows":
        d = api(ctx, "GET", "/me/shows", query={"limit": 50, "offset": offset})
        items = [_tile(x.get("show"), "show") for x in d.get("items") or []]
    elif kind == "albums":
        d = api(ctx, "GET", "/me/albums", query={"limit": 50, "offset": offset})
        items = [_tile(x.get("album"), "album") for x in d.get("items") or []]
    elif kind == "liked":
        d = api(ctx, "GET", "/me/tracks", query={"limit": 50, "offset": offset})
        return {"tracks": [_track(x.get("track"), offset + i + 1) for i, x in enumerate(d.get("items") or [])],
                "total": d.get("total", 0), "next": offset + 50 if d.get("next") else None}
    elif kind == "recent":
        d = api(ctx, "GET", "/me/player/recently-played", query={"limit": 50})
        seen, tracks = set(), []
        for x in d.get("items") or []:
            t = _track(x.get("track"))
            if t and t["uri"] not in seen:
                seen.add(t["uri"])
                tracks.append(t)
        return {"tracks": tracks, "total": len(tracks), "next": None}
    else:
        raise ValueError("unknown list")
    return {"tiles": [t for t in items if t], "total": d.get("total", 0), "next": offset + 50 if d.get("next") else None}


def items(ctx, kind, sid, offset=0):
    if not ID.match(str(sid or "")):
        raise ValueError("bad id")
    offset = max(0, int(offset or 0))
    if kind == "playlist":
        head = _cached("pl:" + sid, 300, lambda: api(ctx, "GET", f"/playlists/{sid}", query={"fields": "name,uri,images,owner(display_name),tracks(total)"}))
        q = {"limit": 100, "offset": offset, "additional_types": "track,episode"}
        try:
            d = api(ctx, "GET", f"/playlists/{sid}/tracks", query=q)
        except ValueError:
            d = api(ctx, "GET", f"/playlists/{sid}/items", query=q)  # the newer name of the same list
        tracks = [_track(x.get("track") or x.get("item"), offset + i + 1) for i, x in enumerate(d.get("items") or [])]
        title, sub = head.get("name", ""), (head.get("owner") or {}).get("display_name", "")
    elif kind == "album":
        head = _cached("al:" + sid, 3600, lambda: api(ctx, "GET", f"/albums/{sid}"))
        d = api(ctx, "GET", f"/albums/{sid}/tracks", query={"limit": 50, "offset": offset})
        art = _img(head.get("images"), True)
        tracks = [dict(_track(t, offset + i + 1) or {}, art=art) for i, t in enumerate(d.get("items") or []) if t]
        title, sub = head.get("name", ""), ", ".join(a.get("name", "") for a in head.get("artists") or [])
    elif kind == "show":
        head = _cached("sh:" + sid, 3600, lambda: api(ctx, "GET", f"/shows/{sid}", query={"market": "from_token"}))
        d = api(ctx, "GET", f"/shows/{sid}/episodes", query={"limit": 50, "offset": offset, "market": "from_token"})
        tracks = [_track(dict(e, type="episode")) for e in d.get("items") or [] if e]
        title, sub = head.get("name", ""), head.get("publisher", "")
    elif kind == "artist":
        head = _cached("ar:" + sid, 3600, lambda: api(ctx, "GET", f"/artists/{sid}"))
        d = api(ctx, "GET", f"/artists/{sid}/top-tracks", query={"market": "from_token"})
        tracks = [_track(t, i + 1) for i, t in enumerate(d.get("tracks") or [])]
        d = {}
        title, sub = head.get("name", ""), "Popular"
    else:
        raise ValueError("unknown list")
    return {"title": title, "sub": sub, "uri": head.get("uri"), "art": _img(head.get("images")),
            "tracks": [t for t in tracks if t], "next": offset + len(d.get("items") or []) if d.get("next") else None}


def search(ctx, q):
    q = str(q or "").strip()[:100]
    if not q:
        return {"tracks": [], "tiles": []}
    d = api(ctx, "GET", "/search", query={"q": q, "type": "track,artist,album,playlist,show", "limit": 8, "market": "from_token"})
    tiles = []
    for kind in ("artist", "playlist", "album", "show"):
        tiles += [_tile(x, kind) for x in (d.get(kind + "s") or {}).get("items") or [] if x]
    return {"tracks": [t for t in (_track(x) for x in (d.get("tracks") or {}).get("items") or []) if t], "tiles": [t for t in tiles if t]}


def _launch_local():
    """Start the Spotify app on this computer (Flatpak or a system install). True if one was started."""
    import shutil
    for base in ("/var/lib/flatpak", os.path.expanduser("~/.local/share/flatpak")):
        if os.path.isdir(os.path.join(base, "app", "com.spotify.Client")):
            cmd = ["flatpak", "run", "com.spotify.Client"]
            break
    else:
        exe = shutil.which("spotify") or shutil.which("spotify-launcher")
        if not exe:
            return False
        cmd = [exe]
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    threading.Thread(target=_minimize_soon, daemon=True).start()
    return True


MINIMIZE_JS = """for (const w of workspace.windowList()) {
  if (/spotify/i.test(String(w.resourceClass)) || /spotify/i.test(String(w.desktopFileName))) w.minimized = true;
}"""


def _minimize_soon():
    """Spotify for Linux can't start minimized: once its window is up, have KWin (KDE Plasma) minimize it,
    so it waits in the background (on the taskbar). Elsewhere this does nothing and the window stays open."""
    import tempfile
    bus = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
    fd, path = tempfile.mkstemp(prefix="edgedeck-spotify-", suffix=".js")
    with os.fdopen(fd, "w") as f:
        f.write(MINIMIZE_JS)
    try:
        for wait in (1.5, 1.5, 2, 3, 4):  # the window shows up some seconds after the start
            time.sleep(wait)
            name = f"edgedeck-spotify-{secrets.token_hex(4)}"
            try:
                subprocess.run(bus + ["loadScript", "ss", path, name], capture_output=True, timeout=3)
                subprocess.run(bus + ["start"], capture_output=True, timeout=3)
                time.sleep(0.3)
                subprocess.run(bus + ["unloadScript", "s", name], capture_output=True, timeout=3)
            except (OSError, subprocess.SubprocessError):
                return
    finally:
        os.remove(path)


def _devices(ctx):
    return api(ctx, "GET", "/me/player/devices").get("devices") or []


_chosen = {"id": None}  # a device picked by hand on the panel (a phone, a speaker): kept while it plays


def _local(devs):
    """The Spotify app on this computer, as Spotify lists it (it's named after the computer)."""
    name = socket.gethostname().lower()
    return next((d for d in devs if d.get("type") == "Computer" and (d.get("name") or "").lower() == name), None)


def _device(ctx, want=None):
    """The device to play on: the one asked for; one you picked by hand while it still plays; else the Spotify
    app on this computer, started in the background for it (it shows up a few seconds after it opens). Only when
    there's no Spotify app here: the active device, or any one Spotify lists."""
    if want:
        return want
    devs = _devices(ctx)
    picked = next((d for d in devs if d.get("id") == _chosen["id"] and d.get("is_active")), None)
    if picked:
        return None
    here = _local(devs)
    if here:
        return here.get("id")
    if _launch_local():
        for _ in range(30):
            time.sleep(1)
            here = _local(_devices(ctx))
            if here:
                return here.get("id")
        raise ValueError("Spotify is starting on this computer; sign in there if it asks, then try again")
    if any(d.get("is_active") for d in devs):
        return None
    if not devs:
        raise ValueError("open Spotify on a device (this computer, your phone, a speaker) first")
    return ([d for d in devs if d.get("type") == "Computer"] or devs)[0].get("id")


def handle(action, payload, ctx):
    payload = payload if isinstance(payload, dict) else {}
    acct = _load(ctx)
    if action == "status":
        signed = bool(acct.get("refresh") or acct.get("access"))
        out = {"client_id": bool(acct.get("client_id")), "signed_in": signed, "redirect": REDIRECT,
               "waiting": bool(_login["server"]), "error": _login["error"]}
        if signed:
            try:
                out["player"] = player(ctx)
            except NotSignedIn as ex:
                out.update(signed_in=False, error=str(ex))
            except ValueError as ex:
                out["player"], out["player_error"] = {"active": False}, str(ex)
        return out
    if action == "client_id":
        cid = str(payload.get("client_id") or "").strip()
        if not re.fullmatch(r"[0-9a-fA-F]{32}", cid):
            raise ValueError("a Client ID is 32 letters and digits; copy it from your app's page on developer.spotify.com")
        acct = {"client_id": cid.lower()}  # a new ID: sign in again
        _save(ctx, acct)
        return handle("status", {}, ctx)
    if action == "login":
        return start_login(ctx)
    if action == "logout":
        _save(ctx, {"client_id": acct.get("client_id", "")})
        _cache.clear()
        return handle("status", {}, ctx)
    if action == "library":
        return library(ctx, payload.get("kind"), payload.get("offset"))
    if action == "items":
        return items(ctx, payload.get("kind"), payload.get("id"), payload.get("offset"))
    if action == "search":
        return search(ctx, payload.get("q"))
    if action == "queue":
        d = api(ctx, "GET", "/me/player/queue")
        return {"now": _track(d.get("currently_playing")), "tracks": [t for t in (_track(x) for x in (d.get("queue") or [])[:30]) if t]}
    if action == "launch":
        if not _launch_local():
            raise ValueError("the Spotify app isn't installed on this computer (Flathub: com.spotify.Client)")
        for _ in range(25):
            time.sleep(1)
            if _devices(ctx):
                break
        return handle("devices", {}, ctx)
    if action == "devices":
        return {"devices": [{"id": d.get("id"), "name": d.get("name"), "type": d.get("type"), "active": bool(d.get("is_active"))}
                            for d in api(ctx, "GET", "/me/player/devices").get("devices") or []]}
    if action == "play":
        dev = _device(ctx, payload.get("device") if isinstance(payload.get("device"), str) else None)
        body = {}
        ctxu, uri = payload.get("context"), payload.get("uri")
        if ctxu is not None:
            if not URI.match(str(ctxu)) or str(ctxu).split(":")[1] in ("track", "episode"):
                raise ValueError("bad list")
            body["context_uri"] = ctxu
            if uri:
                if not URI.match(str(uri)):
                    raise ValueError("bad song")
                body["offset"] = {"uri": uri}
        elif uri:
            if not URI.match(str(uri)) or str(uri).split(":")[1] not in ("track", "episode"):
                raise ValueError("bad song")
            body["uris"] = [uri]
        api(ctx, "PUT", "/me/player/play", body or None, {"device_id": dev} if dev else None)
        time.sleep(0.35)
        return {"player": player(ctx)}
    if action == "enqueue":
        uri = str(payload.get("uri") or "")
        if not URI.match(uri) or uri.split(":")[1] not in ("track", "episode"):
            raise ValueError("bad song")
        api(ctx, "POST", "/me/player/queue", None, {"uri": uri})
        return {"ok": True}
    if action == "control":
        cmd, v = payload.get("cmd"), payload.get("value")
        if cmd == "toggle":
            p = player(ctx)
            dev = None if p.get("active") else _device(ctx)
            api(ctx, "PUT", "/me/player/pause" if p.get("playing") else "/me/player/play", None, {"device_id": dev} if dev else None)
        elif cmd == "pause":  # the panel's ✕: stop, wherever it plays
            try:
                api(ctx, "PUT", "/me/player/pause")
            except ValueError:
                pass
            return {"ok": True}
        elif cmd in ("next", "previous"):
            api(ctx, "POST", f"/me/player/{cmd}")
        elif cmd == "seek" and isinstance(v, (int, float)) and v >= 0:
            api(ctx, "PUT", "/me/player/seek", None, {"position_ms": int(v)})
        elif cmd == "volume" and isinstance(v, (int, float)) and 0 <= v <= 100:
            api(ctx, "PUT", "/me/player/volume", None, {"volume_percent": int(v)})
        elif cmd == "shuffle":
            api(ctx, "PUT", "/me/player/shuffle", None, {"state": "true" if v else "false"})
        elif cmd == "repeat" and v in ("off", "context", "track"):
            api(ctx, "PUT", "/me/player/repeat", None, {"state": v})
        elif cmd == "transfer" and isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", v):
            api(ctx, "PUT", "/me/player", {"device_ids": [v], "play": True})
            _chosen["id"] = v
        else:
            raise ValueError("unknown control")
        time.sleep(0.3)
        return {"player": player(ctx)}
    raise ValueError("unknown action")
