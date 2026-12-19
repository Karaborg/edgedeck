"""Battery levels of mice, keyboards, headsets, gamepads, phones… from UPower (system D-Bus).

UPower covers Bluetooth devices and also wireless receivers (e.g. Logitech) and gamepads, so it
shows more than BlueZ alone would. The computer's own battery is included on laptops.
"""
import json
import subprocess

UPOWER = "org.freedesktop.UPower"
# UPower device types -> the icon the panel draws
KINDS = {2: "laptop", 5: "mouse", 6: "keyboard", 8: "phone", 9: "media", 10: "tablet", 12: "gamepad",
         13: "pen", 14: "touchpad", 17: "headset", 18: "speaker", 19: "headphones", 21: "speaker",
         22: "remote", 26: "watch", 28: "bluetooth"}
# UPower BatteryLevel for devices that only report coarse levels
LEVELS = {3: 10, 4: 20, 5: 35, 6: 55, 7: 75, 8: 100}


def busctl(*args):
    try:
        r = subprocess.run(["busctl", "--system", "--json=short", *args], capture_output=True, text=True, timeout=3)
        return json.loads(r.stdout)["data"] if r.returncode == 0 and r.stdout else None
    except Exception:
        return None


def devices():
    """[{id, name, kind, percent, charging}] sorted lowest battery first."""
    paths = busctl("call", UPOWER, "/org/freedesktop/UPower", UPOWER, "EnumerateDevices")
    out = []
    for path in (paths[0] if paths else []):
        props = busctl("call", UPOWER, path, "org.freedesktop.DBus.Properties", "GetAll", "s", f"{UPOWER}.Device")
        if not props:
            continue
        p = {k: v.get("data") for k, v in props[0].items()}
        kind = KINDS.get(p.get("Type"))
        if not kind or not p.get("IsPresent", True):
            continue  # AC adapter, UPS, unknown, or not connected right now
        if kind == "laptop" and not p.get("PowerSupply"):
            continue
        pct = p.get("Percentage")
        if (pct is None or pct == 0) and p.get("BatteryLevel") in LEVELS:
            pct = LEVELS[p["BatteryLevel"]]
        name = (p.get("Model") or "").strip() or ("This computer" if kind == "laptop" else kind.title())
        out.append({
            "id": p.get("Serial") or p.get("NativePath") or path.rsplit("/", 1)[-1],
            "name": name, "kind": kind, "percent": round(pct) if pct is not None else None,
            "charging": p.get("State") == 1,
        })
    return sorted(out, key=lambda d: (d["percent"] is None, d["percent"] or 0))


# ---------- Solaar: Logitech devices the kernel doesn't report (Bolt receivers, headsets…) ----------
import re
import shutil
import threading
import time

SOLAAR_FLATPAK = "io.github.pwr_solaar.solaar"
SOLAAR_KINDS = {"mouse": "mouse", "keyboard": "keyboard", "headset": "headset", "trackball": "mouse",
                "touchpad": "touchpad", "numpad": "keyboard", "remote": "remote", "receiver": None}


def solaar_command():
    if shutil.which("solaar"):
        return ["solaar", "show"]
    try:
        out = subprocess.run(["flatpak", "list", "--app", "--columns=application"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    return ["flatpak", "run", "--command=solaar", SOLAAR_FLATPAK, "show"] if SOLAAR_FLATPAK in out.split() else None


def parse_solaar(text):
    """Devices from `solaar show`. Device blocks start with '  N: Name' (paired with a receiver) or
    with an unindented name followed by 5-space-indented details (connected directly, e.g. headsets)."""
    devs, cur = [], None
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^  \d+: (.+)$", line)
        direct = (line and not line[0].isspace() and i + 1 < len(lines) and lines[i + 1].startswith("     ")
                  and not lines[i + 1].startswith("      "))
        if m or direct:
            cur = {"name": (m.group(1) if m else line).strip(), "kind": None, "unit": None, "percent": None, "charging": False}
            devs.append(cur)
            continue
        if not line or not line[0].isspace():
            cur = None  # a receiver or something else
            continue
        if cur is None or not line.startswith("     ") or line.startswith("      "):
            continue
        k, _, v = line.strip().partition(":")
        k, v = k.strip(), v.strip()
        if k == "Kind":
            cur["kind"] = v.lower()
        elif k == "Unit ID":
            cur["unit"] = v.split()[0] if v else None
        elif k == "Battery":
            p = re.match(r"(\d+)%", v)
            cur["percent"] = int(p.group(1)) if p else None
            cur["charging"] = "RECHARGING" in v or "CHARGING" in v.replace("DISCHARGING", "")
    out = []
    for d in devs:
        if d["percent"] is None or d["kind"] == "receiver":
            continue
        unit = (d["unit"] or "").lower()
        out.append({"id": unit if unit and unit != "ffffffff" else "solaar:" + d["name"], "name": d["name"],
                    "kind": SOLAAR_KINDS.get(d["kind"] or "", "bluetooth") or "bluetooth",
                    "percent": d["percent"], "charging": d["charging"]})
    return out


class Solaar:
    """Runs `solaar show` in the background (it takes several seconds) and keeps the last result."""
    EVERY = 300  # seconds; each read talks to the devices, so not too often

    def __init__(self):
        self.cmd = solaar_command()
        self.last, self.t, self.busy = [], 0, False

    def get(self):
        if self.cmd and not self.busy and time.time() - self.t > self.EVERY:
            self.busy = True
            threading.Thread(target=self.read, daemon=True).start()
        return self.last

    def read(self):
        try:
            r = subprocess.run(self.cmd, capture_output=True, text=True, timeout=60, env={**__import__("os").environ, "LC_ALL": "C"})
            if r.stdout:
                self.last = parse_solaar(r.stdout)
        except Exception:
            pass
        finally:
            self.t, self.busy = time.time(), False


SOLAAR = Solaar()


def norm(s):
    return re.sub(r"[^0-9a-z]", "", (s or "").lower())


def all_devices():
    """UPower plus Solaar, without duplicates (Solaar knows the right kind, e.g. mouse vs keyboard)."""
    up = devices()
    sol = SOLAAR.get()
    out = {}
    for d in up:
        out[norm(d["id"])] = d
    for d in sol:
        key = norm(d["id"])
        same = out.get(key) or next((x for x in out.values() if norm(x["name"]) == norm(d["name"])), None)
        if same:
            same.update(kind=d["kind"], name=d["name"])  # keep UPower's live percentage and id
        else:
            out[key] = d
    return sorted(out.values(), key=lambda d: (d["percent"] is None, d["percent"] or 0))
