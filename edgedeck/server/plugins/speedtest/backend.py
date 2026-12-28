"""Speed test against Cloudflare's public speed-test server (speed.cloudflare.com). No account.
The test runs in a background thread; the screen polls "status"."""
import os
import socket
import threading
import time
import urllib.error
import urllib.request

import store  # the service's own safe file saving (server/store.py)

BASE = "https://speed.cloudflare.com"
UA = {"User-Agent": "EdgeDeck-speedtest"}
_state = {"phase": "idle", "ping": None, "down": None, "up": None, "live": None, "error": "", "when": None}
_lock = threading.Lock()


def _set(**kw):
    with _lock:
        _state.update(kw)


def _ping(tries=10):
    """Round trip to the server in ms: how long a plain TCP connection takes to open (the quickest).
    Timing a whole web request would add DNS, encryption and the server's own work, tens of ms;
    and some connections take a longer way through the internet, which made the median jump about."""
    host = BASE.split("//", 1)[1]
    with socket.create_connection((host, 443), timeout=5) as s:  # finds an address that works
        family, addr = s.family, s.getpeername()
    times = []
    for _ in range(tries):
        with socket.socket(family, socket.SOCK_STREAM) as s:
            s.settimeout(5)
            t = time.perf_counter()
            s.connect(addr)
            times.append((time.perf_counter() - t) * 1000)
        time.sleep(0.05)
    ms = min(times)
    return round(ms, 1) if ms < 10 else round(ms)


class Limited(Exception):
    """The server is rate-limiting this connection (HTTP 429)."""
    def __init__(self, retry_after):
        super().__init__("limited")
        self.retry_after = retry_after


def _down(seconds=8, streams=3):
    """Download in pieces over a few parallel connections until `seconds` pass; Mbit/s.
    Pieces are 5 MB: Cloudflare refuses large single downloads from a connection that has
    run many tests, and smaller pieces over parallel connections measure fast lines better."""
    total, start, stop = [0], time.perf_counter(), [False]
    size, err = [5_000_000], []
    lock = threading.Lock()

    def worker():
        while not stop[0] and time.perf_counter() - start < seconds:
            try:
                r = urllib.request.urlopen(urllib.request.Request(f"{BASE}/__down?bytes={size[0]}", headers=UA), timeout=15)
                while not stop[0]:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    with lock:
                        total[0] += len(chunk)
                    if time.perf_counter() - start > seconds:
                        break
            except urllib.error.HTTPError as ex:
                if ex.code == 429 and size[0] > 1_000_000:
                    size[0] //= 2  # try smaller pieces
                    continue
                err.append(Limited(int(ex.headers.get("Retry-After") or 0)) if ex.code == 429 else ex)
                stop[0] = True
            except Exception as ex:
                err.append(ex)
                stop[0] = True

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(streams)]
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads):
        el = time.perf_counter() - start
        if el > 0.3:
            _set(live=round(total[0] * 8 / el / 1e6, 1))
        time.sleep(0.2)
    if err and total[0] < 1_000_000:
        raise err[0]
    return round(total[0] * 8 / (time.perf_counter() - start) / 1e6, 1)


def _up(seconds=6):
    blob = b"0" * 2_000_000  # small pieces: large uploads get rate-limited sooner
    total, start = 0, time.perf_counter()
    while time.perf_counter() - start < seconds:
        req = urllib.request.Request(f"{BASE}/__up", data=blob, headers={**UA, "Content-Type": "application/octet-stream"})
        try:
            urllib.request.urlopen(req, timeout=20).read()
        except urllib.error.HTTPError as ex:
            if ex.code == 429:
                raise Limited(int(ex.headers.get("Retry-After") or 0))
            raise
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
        if isinstance(ex, Limited):
            mins = max(1, round(ex.retry_after / 60)) if ex.retry_after else None
            msg = ("The speed-test server is limiting tests from your connection (too many in a short time). "
                   + (f"Try again in about {mins} min." if mins else "Try again later."))
        elif isinstance(ex, urllib.error.HTTPError):
            msg = f"the speed-test server answered {ex.code}"
        else:
            msg = "couldn't reach the speed-test server" if isinstance(ex, OSError) else str(ex)  # URLError, timeouts
        _set(phase="error", error=msg, live=None)


def _hist_path(data_dir):
    return os.path.join(data_dir, "history.json")


def _history(data_dir):
    return store.read(_hist_path(data_dir), [], list)


def _save(data_dir):
    with _lock:
        new = {k: _state[k] for k in ("when", "ping", "down", "up")}
    with store.lock(_hist_path(data_dir)):
        store.write(_hist_path(data_dir), (_history(data_dir) + [new])[-30:])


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
