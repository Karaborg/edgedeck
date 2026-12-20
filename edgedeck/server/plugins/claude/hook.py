#!/usr/bin/env python3
"""EdgeDeck's Claude Code hook: tells the EdgeDeck panel what your sessions are doing.
Installed by EdgeDeck's Claude Code plugin (Connect), removed with Disconnect.

- Session events go to the panel and return at once.
- A permission request is shown on the panel; this waits a short while for your tap there.
  No tap, EdgeDeck not running, or anything unexpected: it prints nothing and Claude Code
  asks you the normal way. It never answers on its own.
- With --statusline it records your usage limits, then prints your own status line (if you had one)."""
import json
import os
import subprocess
import sys
import time
import urllib.request

HOOK_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "hook.json")


def send(payload, timeout=2):
    with open(HOOK_FILE) as f:
        h = json.load(f)
    req = urllib.request.Request(f"http://127.0.0.1:{h['port']}/api/hook/claude", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "X-EdgeDeck-Hook-Key": h["key"]})
    r = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    return r.get("result") or {}


def statusline(raw):
    try:
        data = json.loads(raw or "{}")
        send({"event": "Usage", "rate_limits": data.get("rate_limits"), "model": (data.get("model") or {}).get("display_name"),
              "session_id": data.get("session_id")}, timeout=0.8)
    except Exception:
        pass
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "statusline-own.json")
    try:
        with open(own) as f:
            cmd = json.load(f).get("command")
    except (OSError, ValueError):
        cmd = None
    if cmd:  # the status line you had before: run it as before
        r = subprocess.run(cmd, shell=True, input=raw, capture_output=True, text=True, timeout=10)
        sys.stdout.write(r.stdout)
        return
    try:
        data = json.loads(raw or "{}")
        parts = [(data.get("model") or {}).get("display_name") or "Claude"]
        rl = data.get("rate_limits") or {}
        for k, n in (("five_hour", "5h"), ("seven_day", "7d")):
            if isinstance(rl.get(k), dict) and rl[k].get("used_percentage") is not None:
                parts.append(f"{n} {round(rl[k]['used_percentage'])}%")
        print(" · ".join(parts))
    except Exception:
        print("Claude")


def main():
    raw = sys.stdin.read()
    if "--statusline" in sys.argv:
        statusline(raw)
        return
    try:
        data = json.loads(raw)
    except ValueError:
        return
    ev = data.get("hook_event_name")
    try:
        if ev != "PermissionRequest":
            send(data)
            return
        r = send(data)
        rid, wait = r.get("id"), float(r.get("wait") or 0)
        end = time.time() + min(wait, 300)
        while rid and time.time() < end:
            time.sleep(0.5)
            d = send({"hook_event_name": "PermissionPoll", "id": rid}).get("decision")
            if d in ("allow", "deny"):
                out = {"behavior": d}
                if d == "deny":
                    out["message"] = "Denied from the EdgeDeck panel."
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": out}}))
                return
        if rid:
            send({"hook_event_name": "PermissionPoll", "id": rid, "gave_up": True})
    except Exception:
        return  # EdgeDeck isn't running: Claude Code carries on as usual


if __name__ == "__main__":
    main()
