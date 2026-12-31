#!/usr/bin/env python3
"""Smoke test for EdgeDeck's host service, with nothing but the system's python3.

It compiles every module and plugin backend, starts server.py with an empty config, and checks that
the main API answers, that actions need the token, and that a few offline plugin actions work.
It needs no network and no desktop, so it runs in plain distro containers (see .github/workflows/check.yml).
Run it from the repository root: python3 tests/smoke_service.py"""
import glob
import json
import os
import py_compile
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    print(f"Python {sys.version.split()[0]} on {sys.platform}")
    check("python is 3.8 or newer", sys.version_info >= (3, 8), sys.version)
    for f in sorted(glob.glob(os.path.join(SERVER, "*.py")) + glob.glob(os.path.join(SERVER, "plugins", "*", "*.py"))):
        try:
            py_compile.compile(f, doraise=True)
            check("compiles " + os.path.relpath(f, ROOT), True)
        except py_compile.PyCompileError as ex:
            check("compiles " + os.path.relpath(f, ROOT), False, str(ex))

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_windows_action.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("restart to Windows (fake commands)", r.returncode == 0, r.stdout[-3000:])

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_sleep.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("the service lives through sleep", r.returncode == 0, r.stdout[-3000:])

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_saved_data.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("plugins' saved data survives", r.returncode == 0, r.stdout[-3000:])

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_calendar.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("repeating calendar events", r.returncode == 0, r.stdout[-3000:])

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_notifications.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("notifications show the sender's icon", r.returncode == 0, r.stdout[-3000:])

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_security.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("what SECURITY.md promises", r.returncode == 0, r.stdout[-3000:])

    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_plugins.py")], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    check("adding and removing plugins", r.returncode == 0, r.stdout[-3000:])

    tmp = tempfile.mkdtemp(prefix="edgedeck-smoke-")
    cfg = os.path.join(tmp, "edgedeck", "config.json")
    os.makedirs(os.path.dirname(cfg))
    with open(cfg, "w") as f:
        json.dump({"screen": "TEST-1"}, f)
    port, token = free_port(), "smoke-test-token-0123456789"
    log = open(os.path.join(tmp, "service.log"), "w")
    # a throwaway home, and no desktop session: the service must not touch the real settings or desktop
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "DBUS_", "WAYLAND_", "DISPLAY", "KDE_"))}
    env.update(EDGEDECK_TOKEN=token, HOME=tmp, XDG_RUNTIME_DIR=tmp, XDG_CONFIG_HOME=os.path.join(tmp, ".config"),
               XDG_DATA_HOME=os.path.join(tmp, ".local", "share"), XDG_CACHE_HOME=os.path.join(tmp, ".cache"),
               DBUS_SESSION_BUS_ADDRESS="unix:path=" + os.path.join(tmp, "no-bus"))
    proc = subprocess.Popen([sys.executable, "-u", os.path.join(SERVER, "server.py"), "--config", cfg, "--port", str(port)],
                            stdout=log, stderr=subprocess.STDOUT, env=env)
    base = f"http://127.0.0.1:{port}"

    def req(path, data=None, headers=None, timeout=10):
        r = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                                   headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                body = resp.read()
                return resp.status, (json.loads(body) if body[:1] in (b"{", b"[") else body)
        except urllib.error.HTTPError as ex:
            return ex.code, None

    try:
        for _ in range(100):  # up to 20 s
            try:
                if req("/api/ping", timeout=1)[0] == 200:
                    break
            except Exception:
                pass
            if proc.poll() is not None:
                break
            time.sleep(0.2)
        check("service starts", proc.poll() is None and req("/api/ping")[0] == 200)
        if proc.poll() is not None:
            return
        auth = {"X-EdgeDeck-Token": token}
        for path in ("/api/layout", "/api/state", "/api/config", "/api/plugins", "/api/stats", "/api/devices",
                     "/api/alerts", "/api/catalog", "/api/media", "/api/mounts", "/", "/settings.html",
                     "/plugin-sdk.js", "/themes.js", "/plugins/finance/index.html"):
            code, _ = req(path, headers=auth)
            check(f"GET {path}", code == 200, f"HTTP {code}")
        for path in ("/api/config", "/api/alerts", "/api/media"):
            check(f"GET {path} without the token is refused", req(path)[0] == 403)
        code, plugins = req("/api/plugins", headers=auth)
        check("plugins are listed", code == 200 and len(plugins or []) >= 10, f"{len(plugins or [])} plugins")
        check("an action without the token is refused", req("/api/plugin/finance/catalog", {})[0] == 403)
        check("a wrong Host header is refused", req("/api/ping", headers={"Host": "evil.example"})[0] == 403)
        auth = {"X-EdgeDeck-Token": token}
        check("undoing Windows without the token is refused", req("/api/windows/undo", {})[0] == 403)
        code, r = req("/api/plugin/finance/catalog", {}, auth)
        check("plugin action with the token (finance catalog)", code == 200 and r and r.get("ok"), str(r)[:120])
        code, r = req("/api/plugin/reminders/list", {}, auth)
        check("plugin action (reminders list)", code == 200 and r and r.get("ok"), str(r)[:120])
        code, r = req("/api/plugin-layout", {"plugin_favs": ["finance"]}, auth)
        check("saving the apps page order", code == 200 and r and r.get("ok"), str(r)[:120])
        code, r = req("/api/plugin-layout", {"plugin_order": ["../etc"]}, auth)
        check("a bad plugin id is refused", code == 400)
        code, r = req("/api/hook/claude", {"hook_event_name": "SessionStart"}, {"X-EdgeDeck-Hook-Key": "wrong"})
        check("a hook with a wrong key is refused", code == 403)
        hook = json.load(open(os.path.join(tmp, "edgedeck", "hook.json")))
        check("hook key file is private", oct(os.stat(os.path.join(tmp, "edgedeck", "hook.json")).st_mode & 0o777) == "0o600")
        code, r = req("/api/hook/claude", {"hook_event_name": "SessionStart", "session_id": "smoke", "cwd": "/tmp/smoke"},
                      {"X-EdgeDeck-Hook-Key": hook["key"]})
        check("a hook with the right key is accepted", code == 200 and r and r.get("ok"), str(r)[:120])
        check("service still running", proc.poll() is None)
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
        if failures:
            print("\n--- service log ---\n" + open(os.path.join(tmp, "service.log")).read()[-4000:])


main()
print(f"\n{'All checks passed' if not failures else str(len(failures)) + ' check(s) failed'}")
sys.exit(1 if failures else 0)
