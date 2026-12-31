#!/usr/bin/env python3
"""Adding and removing plugins: what a new user starts with, what people who update keep, and that removing one stops
it, puts back what it changed and deletes what it saved only when asked. In a throwaway home, with the real service.
Run it from the repository root: python3 tests/test_plugins.py"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
TOKEN = "plugins-test-token-0123456789"
STARTERS = {"audio", "calendar", "reminders", "speedtest"}
BEFORE = {"audio", "aws", "calendar", "claude", "dnsleak", "finance", "leagues", "notifications", "obs", "pihole",
          "reminders", "servers", "speedtest", "steam", "water"}  # on by default up to 0.24
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


class Service:
    """The service in a home of its own. config: what config.json holds before it starts (None: no file)."""
    def __init__(self, config=None, files=None):
        self.home = tempfile.mkdtemp(prefix="edgedeck-plugins-")
        self.folder = os.path.join(self.home, "edgedeck")
        self.config = os.path.join(self.folder, "config.json")
        os.makedirs(self.folder)
        for rel, text in {**(files or {}), **({"edgedeck/config.json": json.dumps(config)} if config is not None else {})}.items():
            p = os.path.join(self.home, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f:
                f.write(text)
        self.start()

    def start(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        h = self.home
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "DBUS_", "WAYLAND_", "DISPLAY", "KDE_"))}
        env.update(EDGEDECK_TOKEN=TOKEN, HOME=h, XDG_RUNTIME_DIR=h, XDG_CONFIG_HOME=h + "/.config", XDG_DATA_HOME=h + "/.local/share",
                   XDG_DATA_DIRS=h + "/.local/share", XDG_CACHE_HOME=h + "/.cache", DBUS_SESSION_BUS_ADDRESS="unix:path=" + h + "/no-bus")
        self.log = open(os.path.join(h, "service.log"), "a")
        self.proc = subprocess.Popen([sys.executable, "-u", os.path.join(SERVER, "server.py"), "--config", self.config,
                                      "--port", str(self.port)], stdout=self.log, stderr=subprocess.STDOUT, env=env)
        for _ in range(100):
            try:
                if self.req("/api/ping")[0] == 200:
                    return
            except OSError:
                time.sleep(0.1)
        raise SystemExit("the service didn't start: " + open(os.path.join(h, "service.log")).read()[-2000:])

    def stop(self):
        self.proc.terminate()
        self.proc.wait(10)
        self.log.close()

    def req(self, path, data=None, token=True):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=json.dumps(data).encode() if data is not None else None,
                                   headers={"Content-Type": "application/json", **({"X-EdgeDeck-Token": TOKEN} if token else {})})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status, json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as ex:
            body = ex.read()
            return ex.code, json.loads(body) if body[:1] == b"{" else None

    def on(self):
        return {p["id"] for p in self.req("/api/plugins")[1] if p["enabled"]}

    def info(self, pid):
        return next(p for p in self.req("/api/plugins?all")[1] if p["id"] == pid)

    def set(self, pid, on, **more):
        return self.req("/api/plugin-set", {"id": pid, "on": on, **more})

    def path(self, *parts):
        return os.path.join(self.home, *parts)

    def saved(self):
        with open(self.config) as f:
            return json.load(f)


def new_user():
    s = Service()
    try:
        check("a new user starts with four plugins", s.on() == STARTERS, str(sorted(s.on())))
        s.req("/api/plugin-layout", {"plugin_favs": ["audio"]})
        check("and still has four after the first save", s.on() == STARTERS)
        s.stop(); s.start()
        check("and after a restart", s.on() == STARTERS, str(sorted(s.on())))
        cfg = s.req("/api/config")[1]
        cfg.pop("plugins_added")
        s.req("/api/config", cfg)
        s.stop(); s.start()
        check("a save that misses the mark doesn't bring the old defaults back", s.on() == STARTERS, str(sorted(s.on())))
        # adding and removing
        check("a plugin that isn't added can't run", s.req("/api/plugin/water/state", {})[0] == 400)
        check("adding without the token is refused", s.req("/api/plugin-set", {"id": "water", "on": True}, token=False)[0] == 403)
        code, r = s.set("water", True)
        check("adding one works right away", code == 200 and r["ok"] and s.on() == STARTERS | {"water"}, str(r)[:200])
        check("and it starts", s.req("/api/plugin-ready", {"id": "water"}) == (200, {"ok": True}))
        check("one that isn't added doesn't", s.req("/api/plugin-ready", {"id": "aws"})[0] == 400 and s.req("/api/plugin-ready", {"id": "water"}, token=False)[0] == 403)
        for bad in ({"id": "../x", "on": True}, {"id": "nope", "on": True}, {"id": "water"}, {"id": "water", "on": "yes"}, {"id": ["water"], "on": True}):
            check(f"refused: {bad}", s.req("/api/plugin-set", bad)[0] == 400)
        s.req("/api/plugin-layout", {"plugin_favs": ["water", "audio"], "home_screen": "water"})
        code, r = s.set("water", False)
        check("removing it takes it off the main view and the favourites", r.get("home_screen") == "system" and r.get("plugin_favs") == ["audio"], str(r)[:300])
        check("and off the panel", s.on() == STARTERS)
        check("both are written down", s.saved()["plugins"]["water"]["enabled"] is False and s.saved()["home_screen"] == "system")
    finally:
        s.stop()


def updating():
    old = {"screen": "TEST-1", "plugins": {"spotify": {"enabled": True}, "pihole": {"enabled": False}, "aws": {"x": 1}, "odd": 3}}
    s = Service(old)
    try:
        want = BEFORE - {"pihole"} | {"spotify"}
        check("updating keeps the plugins you had, and off stays off", s.on() == want, str(sorted(s.on() ^ want)))
        check("nothing is written until you change something", s.saved() == old)
        s.set("aws", False)
        check("then it's written down", s.saved().get("plugins_added") is True and s.saved()["plugins"]["aws"] == {"x": 1, "enabled": False}, str(s.saved().get("plugins")))
        s.stop(); s.start()
        check("and stays after a restart", s.on() == want - {"aws"}, str(sorted(s.on() ^ want)))
        r = s.req("/api/import", {"edgedeck_profile": 1, "config": {"plugins": {"spotify": {"enabled": True}, "water": {"enabled": False}}}})[1]
        now = r["config"]["plugins"]
        check("a settings file from an old version brings its plugins too", now["aws"]["enabled"] and now["spotify"]["enabled"] and not now["water"]["enabled"])
        r = s.req("/api/import", {"edgedeck_profile": 1, "config": {"plugins": {}, "plugins_added": True}})[1]
        check("one from this version brings only what it says", r["config"]["plugins"] == {})
        cfg = s.req("/api/config")[1]
        cfg["plugins"] = {"aws": 3, "water": None}
        s.req("/api/config", cfg)
        check("broken plugin settings don't break the panel", s.req("/api/plugins")[0] == 200 and s.set("water", True)[0] == 200 and "water" in s.on())
    finally:
        s.stop()


def data_and_claude():
    own = {"model": "x", "statusLine": {"type": "command", "command": "my-line"},
           "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "my-hook"}]}]}}
    s = Service({"plugins_added": True, "plugins": {}}, {".claude/settings.json": json.dumps(own),
                ".local/share/applications/steam.desktop": "[Desktop Entry]\nType=Application\nName=Steam\nExec=steam\n"})
    claude = s.path(".claude", "settings.json")
    read = lambda: json.load(open(claude))
    try:
        check("a plugin for an app you have is suggested", s.info("steam")["suggested"] and not s.info("obs")["suggested"])
        check("one you never added has nothing saved", not s.info("claude")["has_data"])
        s.set("claude", True)
        s.req("/api/plugin/claude/connect", {"usage": True})
        check("Claude Code is connected", "hook.py" in json.dumps(read()) and read()["statusLine"]["command"] != "my-line")
        s.set("claude", False)
        for _ in range(50):
            if read() == own:
                break
            time.sleep(0.1)
        check("removing it puts Claude Code's own settings back", read() == own, json.dumps(read())[:400])
        check("what it saved stays", s.info("claude")["has_data"])
        s.set("claude", True)
        s.req("/api/plugin/claude/connect", {"usage": True})
        code, r = s.set("claude", False, forget=True)
        check("removing it with what it saved", r.get("forgotten") is True and not os.path.exists(s.path("edgedeck", "plugins", "claude")), str(r)[:300])
        check("the settings are put back before that", read() == own, json.dumps(read())[:400])

        # Claude's settings can't be read: our file must stay, Claude Code still points at it
        s.set("claude", True)
        s.req("/api/plugin/claude/connect", {"usage": True})
        good = open(claude).read()
        with open(claude, "w") as f:
            f.write(good[:-20])
        code, r = s.set("claude", False, forget=True)
        check("nothing is deleted when that can't be put back", r.get("forgotten") is False and os.path.exists(s.path("edgedeck", "plugins", "claude", "hook.py")), str(r)[:300])
        with open(claude, "w") as f:
            f.write(good)
        code, r = s.set("claude", False, forget=True)
        check("deleting it later puts them back first", r.get("forgotten") is True and read() == own, str(r)[:300])

        # saved data: only its own folder, and gone from memory too
        s.req("/api/plugin/reminders/add", {"title": "secret", "text": "secret", "minutes": 60, "in": 3600})
        check("(a reminder is saved)", "secret" in json.dumps(s.req("/api/plugin/reminders/list", {})[1]))
        keep = s.path("edgedeck", "keep.txt")
        open(keep, "w").write("mine")
        folder = s.path("edgedeck", "plugins", "speedtest")
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        os.path.isdir(folder) and os.rmdir(folder)
        os.symlink(os.path.dirname(keep), folder)
        code, r = s.set("speedtest", False, forget=True)
        check("a link in place of the folder is removed, not followed", os.path.exists(keep) and os.path.exists(s.config) and not os.path.lexists(folder), str(r)[:200])
        s.set("reminders", False, forget=True)
        s.set("reminders", True)
        check("added again, it starts empty", "secret" not in json.dumps(s.req("/api/plugin/reminders/list", {})[1]))

        # quickly off and on again: the last one wins, in order
        for on in (True, False, True, False, True):
            s.set("notifications", on)
        check("off and on again quickly", "notifications" in s.on() and s.req("/api/plugin/notifications/overview", {})[0] == 200)
        log = open(s.path("service.log")).read()
        check("no errors in the service's log", "Traceback" not in log and log.count("plugin add/remove:") <= 2, log[-1500:])
    finally:
        s.stop()


JOBS = {"new": new_user, "update": updating, "data": data_and_claude}
if len(sys.argv) > 1:
    JOBS[sys.argv[1]]()
else:  # side by side: each has a service of its own
    runs = [subprocess.Popen([sys.executable, os.path.abspath(__file__), j], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             universal_newlines=True) for j in JOBS]
    for p in runs:
        print(p.communicate(timeout=100)[0], end="", flush=True)
        if p.returncode:
            failures.append("see above")
print("All checks passed" if not failures else f"{len(failures)} check(s) failed")
sys.exit(1 if failures else 0)
