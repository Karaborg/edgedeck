"""Self-update for the Flatpak build: find the newest GitHub release, download its Linux bundle,
check its SHA-256, install it over the current one and restart EdgeDeck."""
import hashlib
import hmac
import json
import os
import re
import subprocess
import threading
import time
import urllib.request

REPO = "Karaborg/edgedeck"
APP_ID = "io.github.karaborg.EdgeDeck"
ASSET = re.compile(r"^EdgeDeck-[\d.]+-linux-x86_64\.flatpak$")
CACHE = os.path.expanduser("~/.cache/edgedeck-update")

_state = {"checked": 0, "info": None, "busy": False, "step": "", "error": ""}
_lock = threading.Lock()


def parse(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def install_scope():
    """'--user' or '--system', or None when EdgeDeck isn't installed as a Flatpak (running from source)."""
    try:
        loc = subprocess.run(["flatpak", "info", "--show-location", APP_ID], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    if not loc.strip():
        return None
    return "--user" if loc.startswith(os.path.expanduser("~")) else "--system"


def check(current, force=False):
    """Latest release info, cached for 10 minutes (GitHub allows 60 unauthenticated requests an hour)."""
    with _lock:
        if not force and _state["info"] and time.time() - _state["checked"] < 600:
            return _state["info"]
    info = {"current": current, "latest": None, "available": False, "installable": False, "error": ""}
    try:
        # The whole release list, not ".../releases/latest": GitHub caches that answer for a while
        # after a new release, which once made the button install the previous version. The
        # changing query string also gets past caches in between. Then take the highest version.
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases?per_page=30&t={int(time.time())}",
                                     headers={"Accept": "application/vnd.github+json", "User-Agent": "EdgeDeck-updater",
                                              "Cache-Control": "no-cache"})
        rels = json.load(urllib.request.urlopen(req, timeout=8))
        best = None
        for r in rels if isinstance(rels, list) else []:
            if r.get("draft") or r.get("prerelease"):
                continue
            a = next((a for a in r.get("assets", []) if ASSET.match(a.get("name", ""))), None)
            if a and (best is None or parse(r.get("tag_name")) > parse(best[0].get("tag_name"))):
                best = (r, a)
        if not best:
            raise urllib.error.HTTPError(req.full_url, 404, "no release", None, None)
        rel, asset = best
        latest = rel.get("tag_name", "").lstrip("v")
        info.update(latest=latest, notes_url=rel.get("html_url"), available=parse(latest) > parse(current) and asset is not None)
        if asset:
            info.update(url=asset["browser_download_url"], size=asset.get("size"), digest=asset.get("digest") or "")
        info["installable"] = install_scope() is not None
    except urllib.error.HTTPError as ex:
        info["error"] = "no public release found on GitHub" if ex.code == 404 else f"GitHub answered {ex.code}"
    except Exception:
        info["error"] = "couldn't reach GitHub"
    with _lock:
        _state.update(info=info, checked=time.time())
    return info


def status():
    with _lock:
        return {"busy": _state["busy"], "step": _state["step"], "update_error": _state["error"]}


def start_update(current):
    with _lock:
        if _state["busy"]:
            return False
        _state.update(busy=True, step="Checking…", error="")
    threading.Thread(target=_run, args=(current,), daemon=True).start()
    return True


def _step(text):
    with _lock:
        _state["step"] = text


def _run(current):
    try:
        info = check(current, force=True)
        if not info.get("available"):
            raise RuntimeError(info.get("error") or "already up to date")
        scope = install_scope()
        if not scope:
            raise RuntimeError("EdgeDeck isn't installed as a Flatpak here; update it from source")
        if not str(info.get("url", "")).startswith(f"https://github.com/{REPO}/releases/download/"):
            raise RuntimeError("the download isn't on EdgeDeck's own releases page")
        _step(f"Downloading {info['latest']}…")
        os.makedirs(CACHE, exist_ok=True)
        path = os.path.join(CACHE, f"EdgeDeck-{info['latest']}.flatpak")
        req = urllib.request.Request(info["url"], headers={"User-Agent": "EdgeDeck-updater"})
        data = urllib.request.urlopen(req, timeout=60).read()
        want = info.get("digest", "")
        if not want.startswith("sha256:"):  # no checksum to check against: don't install it
            raise RuntimeError("the release has no checksum, so it can't be checked; download it from the releases page instead")
        if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), want[7:].lower()):
            raise RuntimeError("the download is damaged (checksum doesn't match)")
        with open(path, "wb") as f:
            f.write(data)
        _step("Installing…")
        r = subprocess.run(["flatpak", "install", scope, "-y", "--noninteractive", "--reinstall", "--bundle", path],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else "install failed")
        os.remove(path)
        _step("Restarting…")
        # Restart outside of our own process tree: stopping the app also stops this service.
        subprocess.Popen(["sh", "-c", f"sleep 1; flatpak kill {APP_ID}; sleep 2; flatpak run {APP_ID}"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as ex:
        with _lock:
            _state.update(busy=False, error=str(ex), step="")
