"""Pi-hole v6: today's numbers, the last 24 hours, top blocked domains, top clients, clear logs.

The address and password live in the plugin's own folder (chmod 600). Pi-hole's HTTPS certificate is
usually self-signed on a home network, so nobody can vouch for it. Instead it's remembered the first time,
and nothing is sent to an address that suddenly shows another one (unless that one is a properly signed one).
One session is kept and renewed when it runs out."""
import hashlib
import http.client
import json
import os
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request

import store  # the service's own safe file saving (server/store.py)

_sess = {"key": None, "sid": None}
_lock = threading.Lock()
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE  # checked in Connection below


class CertificateChanged(Exception):
    pass


def _signed(host, port):
    """Does this address show a certificate that a known authority signed for it?"""
    try:
        with socket.create_connection((host, port), timeout=8) as s, ssl.create_default_context().wrap_socket(s, server_hostname=host):
            return True
    except (OSError, ValueError):
        return False


def _opener(conf):
    class Connection(http.client.HTTPSConnection):
        def connect(self):
            super().connect()  # nothing of ours is sent yet
            cert = hashlib.sha256(self.sock.getpeercert(binary_form=True)).hexdigest()
            if conf.get("cert") and cert != conf["cert"] and not _signed(self.host, self.port):
                self.close()
                raise CertificateChanged("Pi-hole shows a different certificate than before, so the password wasn't sent. If you "
                                         "updated or reinstalled Pi-hole this is normal: trust the new certificate and connect again.")
            conf.setdefault("cert", cert)

    class Handler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(Connection, req, context=CTX)
    return urllib.request.build_opener(Handler(context=CTX))


def _path(ctx):
    return os.path.join(ctx["data_dir"], "pihole.json")


def _load(ctx):
    return store.read(_path(ctx), None, dict)


def _save(ctx, conf):
    store.write(_path(ctx), conf)


def _base(addr):
    addr = addr.strip().rstrip("/")
    if not addr.startswith(("http://", "https://")):
        addr = "https://" + addr
    return addr[:-6] if addr.endswith("/admin") else addr


def _req(conf, path, method="GET", body=None, sid=None):
    headers = {"User-Agent": "EdgeDeck-pihole", "Accept": "application/json"}
    if sid:
        headers["X-FTL-SID"] = sid
    data = None
    if body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    r = urllib.request.Request(_base(conf["address"]) + "/api" + path, data=data, method=method, headers=headers)
    with _opener(conf).open(r, timeout=8) as res:
        raw = res.read()
    return json.loads(raw) if raw else {}


def _login(conf):
    res = _req(conf, "/auth", "POST", {"password": conf.get("password", "")})
    s = res.get("session") or {}
    if not s.get("valid"):
        raise PermissionError("Pi-hole didn't accept the password")
    return s.get("sid")  # None when Pi-hole has no password


def api(conf, path, method="GET", body=None):
    key = (conf["address"], conf.get("password", ""))
    for attempt in (1, 2):
        with _lock:
            if _sess["key"] != key:
                _sess.update(key=key, sid=_login(conf))
            sid = _sess["sid"]
        try:
            return _req(conf, path, method, body, sid)
        except urllib.error.HTTPError as ex:
            if ex.code == 401 and attempt == 1:
                with _lock:
                    _sess["key"] = None  # session ran out: log in again
                continue
            raise


def overview(conf):
    s = api(conf, "/stats/summary")
    q = s.get("queries", {})
    top_b = api(conf, "/stats/top_domains?blocked=true&count=8").get("domains", [])
    top_c = api(conf, "/stats/top_clients?count=8").get("clients", [])
    hist = api(conf, "/history").get("history", [])
    return {
        "total": q.get("total", 0), "blocked": q.get("blocked", 0), "percent": round(q.get("percent_blocked", 0), 1),
        "unique": q.get("unique_domains", 0), "clients": (s.get("clients") or {}).get("active", 0),
        "gravity": (s.get("gravity") or {}).get("domains_being_blocked", 0),
        "top_blocked": [{"domain": d.get("domain"), "count": d.get("count")} for d in top_b],
        "top_clients": [{"ip": c.get("ip"), "name": c.get("name") or "", "count": c.get("count")} for c in top_c],
        "history": [{"t": h.get("timestamp"), "total": h.get("total", 0), "blocked": h.get("blocked", 0)} for h in hist[-144:]],
        "time": time.strftime("%H:%M"),
    }


def _remember(ctx, conf):
    """A connection saved before certificates were remembered: keep the one it just showed."""
    with store.lock(_path(ctx)):
        now = _load(ctx)
        if now and "cert" not in now and conf.get("cert") and now["address"] == conf["address"]:
            _save(ctx, {**now, "cert": conf["cert"]})


def handle(action, payload, ctx):
    conf = _load(ctx)
    if action == "setup":
        return {"connected": bool(conf), "address": (conf or {}).get("address", "")}
    if action == "connect":
        new = {"address": str(payload.get("address", "")).strip(), "password": str(payload.get("password", ""))}
        if not new["address"]:
            raise ValueError("enter your Pi-hole's address, e.g. 192.168.1.2 or pi.hole")
        if not new["password"] and conf and conf["address"] == new["address"]:
            new["password"] = conf.get("password", "")  # keep the saved one
        if conf and conf.get("cert") and _base(conf["address"]) == _base(new["address"]) and not payload.get("new_certificate"):
            new["cert"] = conf["cert"]
        try:
            _login(new)
        except urllib.error.HTTPError as ex:
            if ex.code in (401, 403):
                raise PermissionError("Pi-hole didn't accept the password") from None
            raise ConnectionError(f"Pi-hole answered {ex.code}") from None
        except urllib.error.URLError as ex:
            raise ConnectionError(f"can't reach Pi-hole at {new['address']} ({getattr(ex, 'reason', ex)})") from None
        _save(ctx, new)
        _sess["key"] = None
        return {"ok": True}
    if action == "disconnect":
        try:
            os.remove(_path(ctx))
        except OSError:
            pass
        return {"ok": True}
    if not conf:
        raise LookupError("not connected")
    if action == "overview":
        known = "cert" in conf
        try:
            return overview(conf)
        finally:
            if not known:
                _remember(ctx, conf)
    if action == "flush_logs":
        if payload.get("confirm") != "flush":
            raise PermissionError("needs confirmation")
        api(conf, "/action/flush/logs", "POST")
        return {"ok": True}
    raise ValueError("unknown action")
