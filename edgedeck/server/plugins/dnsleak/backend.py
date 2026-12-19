"""DNS leak test with bash.ws: look up unique random names under bash.ws; its name servers record
which DNS resolvers asked, and the results page lists them (with country and provider) next to
your public IP. Runs in a background thread; the screen polls "status"."""
import json
import socket
import threading
import time
import urllib.request

BASE = "https://bash.ws"
UA = {"User-Agent": "EdgeDeck-dnsleak"}
_state = {"phase": "idle", "ip": [], "dns": [], "conclusion": "", "leak": None, "error": "", "when": None}
_lock = threading.Lock()


def _get(url, timeout=10):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode()


def _lookup(name):
    try:
        socket.getaddrinfo(name, None)
    except OSError:
        pass  # the names don't exist: only the question matters, it reaches bash.ws's name servers


def _run():
    try:
        with _lock:
            _state.update(phase="testing", ip=[], dns=[], conclusion="", leak=None, error="")
        test_id = _get(f"{BASE}/id").strip()
        if not test_id.isalnum():
            raise ValueError("unexpected answer from the test service")
        threads = [threading.Thread(target=_lookup, args=(f"{i}.{test_id}.bash.ws",), daemon=True) for i in range(1, 11)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(8)
        time.sleep(1)
        rows = json.loads(_get(f"{BASE}/dnsleak/test/{test_id}?json"))
        pick = lambda r: {"ip": r.get("ip", ""), "country": r.get("country_name", ""), "code": (r.get("country") or "").lower(),
                          "provider": r.get("asn", "")}
        ips = [pick(r) for r in rows if r.get("type") == "ip"]
        dns = [pick(r) for r in rows if r.get("type") == "dns"]
        concl = next((r.get("ip", "") for r in rows if r.get("type") == "conclusion"), "")
        # Same provider as your connection: your ISP's DNS, or a resolver on your own network.
        own = {r["provider"] for r in ips}
        for d in dns:
            d["same_provider"] = d["provider"] in own
        leak = None if not concl else ("not leaking" not in concl.lower())
        with _lock:
            _state.update(phase="done", ip=ips, dns=dns, conclusion=concl, leak=leak, when=time.strftime("%Y-%m-%d %H:%M"))
    except Exception as ex:
        with _lock:
            _state.update(phase="error", error="couldn't reach the test service" if isinstance(ex, OSError) else str(ex))


def handle(action, payload, ctx):
    if action == "start":
        with _lock:
            busy = _state["phase"] == "testing"
        if not busy:
            threading.Thread(target=_run, daemon=True).start()
        return {"started": not busy}
    if action == "status":
        with _lock:
            return json.loads(json.dumps(_state))
    raise ValueError("unknown action")
