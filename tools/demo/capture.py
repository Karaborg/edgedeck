#!/usr/bin/env python3
"""Record sample answers for the browser demo from a running service on a demo profile.

Usage (on the host, with a demo profile that holds sample data only):
  python3 tools/demo/capture.py <config.json> [fake-claude-settings.json]
Writes tools/demo/fixtures.json and tools/demo/icons/. Never point it at your own profile."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "..", "edgedeck", "server", "server.py")
TOKEN = "demo-capture-token-0123456789"


def sanitize(text, out):
    """The demo is public: no user name, no device ids."""
    home = os.path.expanduser("~")
    text = text.replace(json.dumps(home)[1:-1], "/home/demo")
    for i, d in enumerate(out["get"].get("/api/devices") or []):
        if d.get("id"):
            text = text.replace(json.dumps(d["id"])[1:-1], f"demo-device-{i + 1}")
    return text


def main():
    cfg = os.path.abspath(sys.argv[1])
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = {**os.environ, "EDGEDECK_TOKEN": TOKEN}
    if len(sys.argv) > 2:
        env["EDGEDECK_CLAUDE_SETTINGS"] = os.path.abspath(sys.argv[2])
    proc = subprocess.Popen([sys.executable, SERVER, "--config", cfg, "--port", str(port)], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"

    def get(path, raw=False):
        with urllib.request.urlopen(urllib.request.Request(base + path, headers={"X-EdgeDeck-Token": TOKEN}), timeout=30) as r:
            return r.read() if raw else json.loads(r.read())

    def call(pid, action, payload=None):
        req = urllib.request.Request(f"{base}/api/plugin/{pid}/{action}", data=json.dumps(payload or {}).encode(),
                                     headers={"X-EdgeDeck-Token": TOKEN, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("result")

    try:
        for _ in range(100):
            try:
                get("/api/ping"); break
            except Exception:
                time.sleep(0.2)
        out = {"get": {}, "plugin": {}, "stats": []}
        for p in ("/api/config", "/api/layout", "/api/state", "/api/plugins", "/api/devices", "/api/catalog"):
            out["get"][p] = get(p)
        plugin_calls = [
            ("finance", "quotes"), ("finance", "catalog"),
            ("leagues", "setup"), ("leagues", "followed"),
            ("calendar", "settings"), ("calendar", "events"), ("calendar", "upcoming"),
            ("audio", "state"), ("claude", "overview"), ("reminders", "list"), ("water", "status"),
            ("speedtest", "status"), ("speedtest", "history"), ("dnsleak", "status"),
            ("pihole", "setup"), ("servers", "status"), ("obs", "status"), ("aws", "setup"), ("aws", "sample"),
            ("notifications", "overview"),
        ]
        for pid, action in plugin_calls:
            try:
                out["plugin"][f"{pid}/{action}"] = call(pid, action)
            except Exception as ex:
                print("skip", pid, action, ex)
        setup = out["plugin"].get("leagues/setup") or {}
        for lg in setup.get("leagues", []):
            out["plugin"][f"leagues/league:{lg}"] = call("leagues", "league", {"league": lg})
            out["plugin"][f"leagues/teams:{lg}"] = call("leagues", "teams", {"league": lg})
        print("recording stats for 40 s…")
        for _ in range(40):
            out["stats"].append(get("/api/stats"))
            time.sleep(1)
        os.makedirs(os.path.join(HERE, "icons"), exist_ok=True)
        for a in out["get"]["/api/layout"].get("apps", []):
            try:
                data = get("/api/icon/" + urllib.parse.quote(a["id"]), raw=True)
                ext = ".svg" if data.lstrip()[:5] in (b"<?xml", b"<svg ") else ".png"
                with open(os.path.join(HERE, "icons", a["id"] + ext), "wb") as f:
                    f.write(data)
            except Exception as ex:
                print("no icon for", a["id"], ex)
        text = sanitize(json.dumps(out, separators=(",", ":")), out)
        with open(os.path.join(HERE, "fixtures.json"), "w") as f:
            f.write(text)
        print("wrote fixtures.json:", len(out["plugin"]), "plugin answers,", len(out["stats"]), "stats samples")
    finally:
        proc.terminate()


main()
