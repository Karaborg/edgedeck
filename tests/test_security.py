#!/usr/bin/env python3
"""The promises in SECURITY.md: imported settings bring no silent commands, the token isn't visible to other accounts,
reads need it, pages carry security headers. No network beyond this computer, throwaway folders only.
Run from the repository root: python3 tests/test_security.py"""
import glob
import http.client
import http.server
import importlib.util
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
WEB = os.path.join(SERVER, "web")
sys.path.insert(0, SERVER)
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


def part(fn):
    try:
        fn()
    except Exception as ex:
        check(fn.__name__, False, f"{type(ex).__name__}: {ex}")


def plugin(pid):
    spec = importlib.util.spec_from_file_location("t_" + pid, os.path.join(SERVER, "plugins", pid, "backend.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def importing():
    import server
    tail = "x" * 400 + "; HIDDEN-TAIL"
    prof = {"edgedeck_profile": 1, "config": {
        "theme": "ember", "background_image": "/etc/hostname", "alert_sound_file": "/etc/hostname",
        "apps": [{"name": "Firefox", "command": ["sh", "-c", "touch /tmp/APP-START"]},
                 {"desktop": "steam.desktop", "close_command": ["sh", "-c", "APP-CLOSE"]}, {"desktop": "obs.desktop"}, "junk"],
        "actions": ["lock", {"label": "Mine", "command": tail}, {"macro": "m1", "label": "M"}],
        "screenshot_command": "SHOT\u202e-CMD"}}
    r = server.import_profile(prof)
    asked = json.dumps(r["commands"])
    for word in ("APP-START", "APP-CLOSE", "HIDDEN-TAIL", "SHOT"):
        check(f"import asks about {word}", word in asked)
    check("text-direction tricks are shown, not obeyed", "\u202e" not in "".join(str(c) for c in r["commands"]))
    safe = json.dumps(r["config"])
    check("what it loads by default has no commands", not any(w in safe for w in ("APP-START", "APP-CLOSE", "HIDDEN-TAIL", "SHOT")), safe[:200])
    check("the rest of the file still loads", r["config"].get("theme") == "ember" and {"desktop": "obs.desktop"} in r["config"]["apps"]
          and {"desktop": "steam.desktop"} in r["config"]["apps"] and "lock" in r["config"]["actions"])
    check("a file on this computer isn't picked by the profile", not r["config"].get("background_image") and not r["config"].get("alert_sound_file"))
    full = json.dumps(r.get("config_with_commands"))
    check("keeping them is still possible", all(w in full for w in ("APP-START", "APP-CLOSE", "HIDDEN-TAIL", "SHOT")))


def service():
    tmp = tempfile.mkdtemp(prefix="edgedeck-security-")
    cfg = os.path.join(tmp, "edgedeck", "config.json")
    os.makedirs(os.path.dirname(cfg))
    with open(cfg, "w") as f:
        json.dump({"screen": "TEST-1", "background_image": os.path.join(tmp, "bg.png")}, f)
    with open(os.path.join(tmp, "bg.png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    token = "security-test-token-0123456789"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "DBUS_", "WAYLAND_", "DISPLAY", "KDE_", "EDGEDECK_"))}
    env.update(HOME=tmp, XDG_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=os.path.join(tmp, ".config"), XDG_DATA_HOME=os.path.join(tmp, ".local", "share"),
               XDG_CACHE_HOME=os.path.join(tmp, ".cache"), DBUS_SESSION_BUS_ADDRESS="unix:path=" + os.path.join(tmp, "no-bus"))
    log = open(os.path.join(tmp, "log"), "w+")
    proc = subprocess.Popen([sys.executable, "-u", os.path.join(SERVER, "server.py"), "--config", cfg, "--port", str(port), "--token-stdin"],
                            stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, env=env)
    proc.stdin.write(token.encode() + b"\n")
    proc.stdin.close()

    def get(path, headers=None, method="GET", body=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        return r.status, r.headers, r.read()

    auth = {"X-EdgeDeck-Token": token}
    try:
        for _ in range(100):
            try:
                get("/api/ping")
                break
            except OSError:
                time.sleep(0.1)
        check("the token can come through standard input", proc.poll() is None and get("/api/config", auth)[0] == 200)
        if proc.poll() is not None:
            log.seek(0)
            print(log.read()[-800:])
            return
        for what in ("cmdline", "environ"):
            with open(f"/proc/{proc.pid}/{what}", "rb") as f:
                check(f"the token isn't in the service's {what}", token.encode() not in f.read())
        for p in ("stats", "update", "catalog", "screenshot-tools", "config", "layout", "state", "alerts", "media", "devices", "plugins",
                  "pictures", "background", "background?path=/x", "art", "icon/desktop:x", "wallpaper/1/a.png", "wallpaper/k/1/a.png", "nothing-here"):
            check(f"/api/{p} is refused without the token", get("/api/" + p)[0] == 403)
        check("/api/stats answers with it", get("/api/stats", auth)[0] == 200)
        check("a token with odd characters is just wrong", get("/api/config", {"X-EdgeDeck-Token": "\xe9\xff"})[0] == 403)
        check("the same for actions", get("/api/volume/x", {"X-EdgeDeck-Token": "\xe9\xff"}, "POST")[0] == 403)
        keys = json.loads(get("/api/pictures", auth)[2])
        check("pictures open with their own key", get("/api/background?k=" + keys["picture"])[0] == 200)
        check("a key only opens its own kind", get("/api/background?k=" + keys["icon"])[0] == 403)
        check("a picture key is not the token", token not in json.dumps(keys) and get("/api/config?k=" + keys["picture"])[0] == 403)
        check("an icon with the key gets past the door", get("/api/icon/desktop:none?k=" + keys["icon"])[0] == 404)
        check("a wallpaper file with the key gets past the door", get(f"/api/wallpaper/{keys['wallpaper']}/1/a.png")[0] == 404)
        for p in ("/", "/settings.html", "/plugins/finance/index.html", "/app.js", "/api/ping", "/nothing"):
            h = get(p)[1]
            check(f"{p}: nosniff, no referrer, no Python version", h.get("X-Content-Type-Options") == "nosniff"
                  and h.get("Referrer-Policy") == "no-referrer" and "Python" not in (h.get("Server") or ""), str(h))
        for p in ("/", "/settings.html"):
            h = get(p)[1]
            csp = h.get("Content-Security-Policy") or ""
            script = re.search(r"script-src ([^;]*)", csp)
            check(f"{p}: only its own scripts, never inside another page", bool(script) and script.group(1).strip() == "'self'"
                  and "frame-ancestors 'none'" in csp and h.get("X-Frame-Options") == "DENY", csp)
        csp = get("/plugins/finance/index.html")[1].get("Content-Security-Policy") or ""
        check("a plugin page stays locked in even when opened by itself", "sandbox allow-scripts" in csp and "frame-ancestors 'self'" in csp
              and "allow-same-origin" not in csp, csp)
        # a damaged settings file must not be lost by the next save
        with open(cfg, "w") as f:
            f.write('{"screen": "TEST-1", "apps": [')
        r = get("/api/plugin-layout", auth, "POST", json.dumps({"plugin_favs": ["finance"]}))
        kept = glob.glob(cfg + ".broken-*")
        check("a damaged settings file is kept aside before saving over it", r[0] == 200 and len(kept) == 1 and '"apps": [' in text(kept[0]), str(kept))
        now = json.loads(text(cfg))
        check("and the settings from before it are what's saved", now.get("screen") == "TEST-1" and now.get("plugin_favs") == ["finance"])
        jobs = [threading.Thread(target=get, args=("/api/plugin-layout", auth, "POST", json.dumps(b)))
                for b in ({"plugin_favs": ["water"]}, {"plugin_order": ["steam"]}) * 8]
        [j.start() for j in jobs]
        [j.join() for j in jobs]
        now = json.loads(text(cfg))
        check("two changes at once are both kept", now.get("plugin_favs") == ["water"] and now.get("plugin_order") == ["steam"], str(now)[:200])
        check("settings are readable by you only", os.stat(cfg).st_mode & 0o777 == 0o600)
    finally:
        proc.terminate()
        proc.wait(5)
        log.close()


def aws_region():
    aws, asked = plugin("aws"), []
    real = aws.urllib.request.urlopen
    aws._creds = lambda setup: {"key_id": "K", "secret": "S", "token": "SESSION"}

    def fake(req, timeout=0):
        asked.append(req.host)
        raise OSError("stop")
    aws.urllib.request.urlopen = fake
    ctx = {"data_dir": tempfile.mkdtemp(prefix="edgedeck-aws-"), "settings": {}}
    aws._load_setup = lambda ctx: {"mode": "keys", "allow_actions": True, "region": "eu-west-1"}
    for action, extra in (("diagram", {}), ("instance", {"id": "i-1", "op": "stop"})):
        for region in ("evil.example/", "evil.example#", "x@evil.example"):
            try:
                aws.handle(action, {"region": region, **extra}, ctx)
            except Exception:
                pass
    check("a made-up AWS region sends nothing", not asked, str(asked))
    try:
        aws.handle("instance", {"region": "eu-west-1", "id": "i-1", "op": "stop"}, ctx)
    except Exception:
        pass
    aws.urllib.request.urlopen = real
    check("a real one still works", asked == ["ec2.eu-west-1.amazonaws.com"], str(asked))


def pihole_certificate():
    if not shutil.which("openssl"):
        print("skip Pi-hole's certificate (no openssl here)")
        return
    d, seen = tempfile.mkdtemp(prefix="edgedeck-pihole-"), []

    class Fake(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
            body = b'{"session": {"valid": true, "sid": "s"}}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def box(name):
        crt, key = os.path.join(d, name + ".crt"), os.path.join(d, name + ".key")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=pi.hole", "-keyout", key, "-out", crt],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.load_cert_chain(crt, key)
        return c
    first, other = box("first"), box("other")

    def serve(context, port=0):
        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *a):
                pass
        s = S(("127.0.0.1", port), Fake)
        s.socket = context.wrap_socket(s.socket, server_side=True)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        return s
    pi = plugin("pihole")
    ctx = {"data_dir": d, "settings": {}}
    s = serve(first)
    port = s.server_address[1]
    pi.handle("connect", {"address": f"127.0.0.1:{port}", "password": "secret"}, ctx)
    check("connecting to a home Pi-hole works", len(seen) == 1)
    check("its certificate is remembered", len(pi._load(ctx).get("cert", "")) == 64)
    pi._login(pi._load(ctx))
    check("and accepted again", len(seen) == 2)
    s.shutdown()
    s.server_close()
    s = serve(other, port)  # someone else answers at the same address
    said = ""
    try:
        pi._login(pi._load(ctx))
    except Exception as ex:
        said = str(ex)
    check("the password isn't sent to a different certificate", len(seen) == 2, str(seen))
    check("and it says why", "certificate" in said, said)
    try:
        pi.handle("connect", {"address": f"127.0.0.1:{port}", "password": "secret"}, ctx)
    except Exception:
        pass
    check("not when connecting again by accident either", len(seen) == 2)
    pi.handle("connect", {"address": f"127.0.0.1:{port}", "password": "secret", "new_certificate": True}, ctx)
    check("only when you say the new one is yours", len(seen) == 3)
    old = {"address": f"127.0.0.1:{port}", "password": "secret"}  # saved by an older EdgeDeck
    pi._save(ctx, old)
    pi._sess["key"] = None
    try:
        pi.handle("overview", {}, ctx)
    except Exception:
        pass
    check("an older connection learns it by itself", len(pi._load(ctx).get("cert", "")) == 64)
    s.shutdown()


def sources():
    app = text(os.path.join(ROOT, "edgedeck", "app.py"))
    check("the app doesn't put the token on a command line", "--env=EDGEDECK_TOKEN" not in app and "--token-stdin" in app)
    pages = [os.path.join(WEB, n) for n in ("app.js", "settings.js")] + glob.glob(os.path.join(SERVER, "plugins", "*", "*.html"))
    bad = [os.path.relpath(p, SERVER) for p in pages for m in re.findall(r"const esc = .*", text(p)) if "&#39;" not in m]
    check("esc() covers both kinds of quotes everywhere", not bad, ", ".join(bad))
    inline = [f"{n}: {m}" for n in ("app.js", "settings.js", "index.html", "settings.html")
              for m in re.findall(r"<[^>]*\son[a-z]+=|<script(?![^>]*src=)[^>]*>|javascript:", text(os.path.join(WEB, n)))]
    check("the panel has no inline scripts (its policy would block them)", not inline, str(inline)[:300])


for fn in (importing, service, aws_region, pihole_certificate, sources):
    part(fn)
print(f"\n{'All checks passed' if not failures else str(len(failures)) + ' check(s) failed'}")
sys.exit(1 if failures else 0)
