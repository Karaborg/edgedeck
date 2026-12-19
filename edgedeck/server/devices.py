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
