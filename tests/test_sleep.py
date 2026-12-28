#!/usr/bin/env python3
"""The service must live through the computer's sleep, and still leave when the app is really gone.

Nothing sleeps for real: the service runs with clocks that jump ahead seven hours, the way they do on waking.
Run it from the repository root: python3 tests/test_sleep.py"""
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
WATCHDOG = 6
failures = []

# runs server.py; when the file argv[1] appears, the clocks that count sleep jump (the monotonic one doesn't)
WRAPPER = r"""
import os, runpy, sys, time
flag, server = sys.argv[1], sys.argv[2]
sys.argv = sys.argv[2:]
sys.path.insert(0, os.path.dirname(server))
real_time, real_get = time.time, time.clock_gettime
jump = lambda: 7 * 3600 if os.path.exists(flag) else 0
time.time = lambda: real_time() + jump()
time.clock_gettime = lambda c: real_get(c) + (jump() if c == time.CLOCK_BOOTTIME else 0)
import plugins
plugins.resume_all = lambda *a: print("PLUGINS RESUMED", flush=True)
runpy.run_path(server, run_name="__main__")
"""


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


class Service:
    def __init__(self):
        self.tmp = tmp = tempfile.mkdtemp(prefix="edgedeck-sleep-")
        self.flag = os.path.join(tmp, "slept")
        cfg = os.path.join(tmp, "edgedeck", "config.json")
        os.makedirs(os.path.dirname(cfg))
        with open(cfg, "w") as f:
            json.dump({"screen": "TEST-1"}, f)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "DBUS_", "WAYLAND_", "DISPLAY", "KDE_"))}
        env.update(EDGEDECK_TOKEN="sleep-test-token", HOME=tmp, XDG_RUNTIME_DIR=tmp,
                   DBUS_SESSION_BUS_ADDRESS="unix:path=" + os.path.join(tmp, "no-bus"))
        self.log = os.path.join(tmp, "service.log")
        with open(self.log, "w") as log:
            self.proc = subprocess.Popen([sys.executable, "-u", "-c", WRAPPER, self.flag, os.path.join(SERVER, "server.py"),
                                          "--config", cfg, "--port", str(self.port), "--watchdog", str(WATCHDOG)],
                                         stdout=log, stderr=subprocess.STDOUT, env=env)
        self.pinging = True
        for _ in range(100):
            if self.ping():
                break
            time.sleep(0.1)
        threading.Thread(target=self._pings, daemon=True).start()

    def ping(self):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/ping", timeout=1).read()
            return True
        except Exception:
            return False

    def _pings(self):  # the app
        while self.proc.poll() is None:
            if self.pinging:
                self.ping()
            time.sleep(3)

    def text(self):
        with open(self.log) as f:
            return f.read()

    def end(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(5)


def sleeps():
    s = Service()
    try:
        time.sleep(1)
        open(s.flag, "w").close()  # seven hours pass
        time.sleep(WATCHDOG + 3)
        check("the service is still there after the computer slept", s.proc.poll() is None and s.ping(), s.text()[-500:])
        check("plugins are told once that it woke up", s.text().count("PLUGINS RESUMED") == 1, s.text()[-500:])
        s.pinging = False
        try:
            s.proc.wait(WATCHDOG + 6)
        except subprocess.TimeoutExpired:
            pass
        check("it still leaves when the app is gone", s.proc.poll() == 0, s.text()[-500:])
    finally:
        s.end()


def frozen():
    """systemd freezes programs around a sleep: that time isn't the app's silence either."""
    s = Service()
    try:
        s.pinging = False
        s.ping()
        s.proc.send_signal(signal.SIGSTOP)
        time.sleep(WATCHDOG + 3)
        s.proc.send_signal(signal.SIGCONT)
        time.sleep(3)
        check("the service is still there after being frozen", s.proc.poll() is None, s.text()[-500:])
    finally:
        s.end()


threads = [threading.Thread(target=f) for f in (sleeps, frozen)]
for t in threads:
    t.start()
for t in threads:
    t.join()
sys.exit(1 if failures else 0)
