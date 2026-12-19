"""Speed test against Cloudflare's public speed-test server (speed.cloudflare.com). No account.
The test runs in a background thread; the screen polls "status"."""
import json
import os
import threading
import time
import urllib.request

BASE = "https://speed.cloudflare.com"
UA = {"User-Agent": "EdgeDeck-speedtest"}
_state = {"phase": "idle", "ping": None, "down": None, "up": None, "live": None, "error": "", "when": None}
_lock = threading.Lock()


def _set(**kw):
    with _lock:
        _state.update(kw)


def _ping():
    times = []
    for _ in range(6):
        t = time.perf_counter()
        urllib.request.urlopen(urllib.request.Request(f"{BASE}/__down?bytes=0", headers=UA), timeout=5).read()
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    return round(times[len(times) // 2])  # median


def _down(seconds=8):
    """Download chunks until `seconds` have passed; Mbit/s."""
    total, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        r = urllib.request.urlopen(urllib.request.Request(f"{BASE}/__down?bytes=25000000", headers=UA), timeout=15)
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            total += len(chunk)
            el = time.perf_counter() - start
            if el > 0.3:
                _set(live=round(total * 8 / el / 1e6, 1))
            if el > seconds:
                break
    return round(total * 8 / (time.perf_counter() - start) / 1e6, 1)


def _up(seconds=6):
    blob = b"0" * 5_000_000
    total, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        req = urllib.request.Request(f"{BASE}/__up", data=blob, headers={**UA, "Content-Type": "application/octet-stream"})
        urllib.request.urlopen(req, timeout=20).read()
        total += len(blob)
        _set(live=round(total * 8 / (time.perf_counter() - start) / 1e6, 1))
    return round(total * 8 / (time.perf_counter() - start) / 1e6, 1)


def _run(data_dir):
    try:
        _set(phase="ping", ping=None, down=None, up=None, live=None, error="")
        _set(ping=_ping(), phase="download")
        _set(down=_down(), phase="upload", live=None)
        _set(up=_up(), phase="done", live=None, when=time.strftime("%Y-%m-%d %H:%M"))
        _save(data_dir)
    except Exception as ex:
        msg = "couldn't reach the speed-test server" if isinstance(ex, OSError) else str(ex)  # URLError and timeouts are OSErrors
        _set(phase="error", error=msg, live=None)


def _hist_path(data_dir):
    return os.path.join(data_dir, "history.json")


def _history(data_dir):
    try:
        return json.load(open(_hist_path(data_dir)))
    except (OSError, ValueError):
        return []


def _save(data_dir):
    h = _history(data_dir)
    with _lock:
        h.append({k: _state[k] for k in ("when", "ping", "down", "up")})
    with open(_hist_path(data_dir), "w") as f:
        json.dump(h[-30:], f)


def handle(action, payload, ctx):
    if action == "start":
        with _lock:
            busy = _state["phase"] in ("ping", "download", "upload")
        if not busy:
            threading.Thread(target=_run, args=(ctx["data_dir"],), daemon=True).start()
        return {"started": not busy}
    if action == "status":
        with _lock:
            return dict(_state)
    if action == "history":
        return _history(ctx["data_dir"])
    raise ValueError("unknown action")
