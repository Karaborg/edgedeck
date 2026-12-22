"""Lighting: RGB on the motherboard, RAM, cooler, fans and more, through OpenRGB.

EdgeDeck doesn't touch the hardware itself. It talks to OpenRGB's SDK server (on this computer, port 6742),
the documented network protocol OpenRGB offers to other programs. OpenRGB knows the devices (ASUS Aura,
Corsair RAM, NZXT, MSI, Gigabyte, ...) and needs no root once its udev rules are installed.

Only standard library: a small client for the parts of the protocol used here (protocol version 4)."""
import os
import shutil
import socket
import struct
import subprocess
import threading
import time

HOST, PORT = "127.0.0.1", 6742
CLIENT_PROTOCOL = 4       # OpenRGB 0.9 and later; a newer server talks this version with us
FLATPAK_ID = "org.openrgb.OpenRGB"

# packet ids
COUNT, DATA, PROTO, NAME, LIST_UPDATED = 0, 1, 40, 50, 100
PROFILES, LOAD_PROFILE = 150, 152
UPDATE_LEDS, UPDATE_ZONE_LEDS, SET_CUSTOM, UPDATE_MODE, SAVE_MODE = 1050, 1051, 1100, 1101, 1102

# mode flags and colour modes
HAS_SPEED, HAS_BRIGHTNESS, HAS_PER_LED, HAS_MODE_COLOR, HAS_RANDOM = 1 << 0, 1 << 4, 1 << 5, 1 << 6, 1 << 7
MANUAL_SAVE = 1 << 8
CM_NONE, CM_PER_LED, CM_MODE, CM_RANDOM = 0, 1, 2, 3

DEVICE_TYPES = ["Motherboard", "RAM", "Graphics card", "Cooler", "LED strip", "Keyboard", "Mouse", "Mouse pad",
                "Headset", "Headset stand", "Gamepad", "Light", "Speaker", "Virtual", "Storage", "Case", "Microphone",
                "Accessory", "Keypad"]

_lock = threading.Lock()
_conn = {"sock": None, "proto": 0}
_cache = {"at": 0, "devices": None}


class Offline(Exception):
    pass


# ---------- wire format ----------
def _s(b, o):
    n, = struct.unpack_from("<H", b, o)
    return b[o + 2:o + 2 + n].rstrip(b"\0").decode("utf-8", "replace"), o + 2 + n


def _pack_s(text):
    raw = text.encode() + b"\0"
    return struct.pack("<H", len(raw)) + raw


def _color(v):
    return "#%02x%02x%02x" % (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)


def _rgb(hexs):
    h = str(hexs or "").lstrip("#")
    if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
        raise ValueError("pick a colour")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def _parse_mode(b, o, proto):
    m = {}
    m["name"], o = _s(b, o)
    m["value"], m["flags"], m["speed_min"], m["speed_max"] = struct.unpack_from("<iIII", b, o); o += 16
    if proto >= 3:
        m["bright_min"], m["bright_max"] = struct.unpack_from("<II", b, o); o += 8
    m["colors_min"], m["colors_max"], m["speed"] = struct.unpack_from("<III", b, o); o += 12
    if proto >= 3:
        m["bright"], = struct.unpack_from("<I", b, o); o += 4
    m["direction"], m["color_mode"] = struct.unpack_from("<II", b, o); o += 8
    n, = struct.unpack_from("<H", b, o); o += 2
    m["colors"] = list(struct.unpack_from(f"<{n}I", b, o)); o += 4 * n
    return m, o


def _pack_mode(m, proto):
    out = _pack_s(m["name"]) + struct.pack("<iIII", m["value"], m["flags"], m["speed_min"], m["speed_max"])
    if proto >= 3:
        out += struct.pack("<II", m.get("bright_min", 0), m.get("bright_max", 0))
    out += struct.pack("<III", m["colors_min"], m["colors_max"], m["speed"])
    if proto >= 3:
        out += struct.pack("<I", m.get("bright", 0))
    out += struct.pack("<II", m["direction"], m["color_mode"])
    out += struct.pack("<H", len(m["colors"])) + struct.pack(f"<{len(m['colors'])}I", *m["colors"])
    return out


def _parse_device(b, proto):
    o = 4  # data_size
    d = {}
    d["type"], = struct.unpack_from("<i", b, o); o += 4
    d["name"], o = _s(b, o)
    if proto >= 1:
        d["vendor"], o = _s(b, o)
    d["description"], o = _s(b, o)
    d["version"], o = _s(b, o)
    d["serial"], o = _s(b, o)
    d["location"], o = _s(b, o)
    n, d["active"] = struct.unpack_from("<Hi", b, o); o += 6
    d["modes"] = []
    for _ in range(n):
        m, o = _parse_mode(b, o, proto)
        d["modes"].append(m)
    n, = struct.unpack_from("<H", b, o); o += 2
    d["zones"] = []
    for _ in range(n):
        z = {}
        z["name"], o = _s(b, o)
        z["type"], z["leds_min"], z["leds_max"], z["leds"] = struct.unpack_from("<iIII", b, o); o += 16
        ml, = struct.unpack_from("<H", b, o); o += 2
        o += ml
        if proto >= 4:
            ns, = struct.unpack_from("<H", b, o); o += 2
            for _ in range(ns):
                _, o = _s(b, o)
                o += 12
        d["zones"].append(z)
    n, = struct.unpack_from("<H", b, o); o += 2
    for _ in range(n):
        _, o = _s(b, o)
        o += 4
    n, = struct.unpack_from("<H", b, o); o += 2
    d["colors"] = list(struct.unpack_from(f"<{n}I", b, o))
    return d


# ---------- connection ----------
def _send(sock, dev, pid, data=b""):
    sock.sendall(b"ORGB" + struct.pack("<III", dev, pid, len(data)) + data)


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise Offline("OpenRGB closed the connection")
        buf += chunk
    return buf


def _recv(sock, want):
    """The next packet with this id; others (device list changed) are noted and skipped."""
    while True:
        head = _recv_exact(sock, 16)
        if head[:4] != b"ORGB":
            raise Offline("that isn't OpenRGB on port 6742")
        dev, pid, size = struct.unpack("<III", head[4:])
        if size > 8 << 20:
            raise Offline("OpenRGB sent too much")
        data = _recv_exact(sock, size) if size else b""
        if pid == LIST_UPDATED:
            _cache["at"] = 0
            continue
        if pid == want:
            return data


def _open():
    if _conn["sock"] is not None:
        return _conn["sock"]
    try:
        s = socket.create_connection((HOST, PORT), timeout=1.5)
    except OSError:
        raise Offline("OpenRGB isn't running with its SDK server")
    s.settimeout(4)
    try:
        _send(s, 0, PROTO, struct.pack("<I", CLIENT_PROTOCOL))
        server, = struct.unpack("<I", _recv(s, PROTO)[:4])
        _send(s, 0, NAME, b"EdgeDeck\0")
    except (OSError, struct.error):
        s.close()
        raise Offline("OpenRGB didn't answer")
    _conn["sock"], _conn["proto"] = s, min(server, CLIENT_PROTOCOL)
    return s


def _drop():
    try:
        if _conn["sock"]:
            _conn["sock"].close()
    except OSError:
        pass
    _conn["sock"] = None


def _talk(fn):
    """Run fn(sock, proto) on the shared connection; reconnect once if it went stale."""
    with _lock:
        for attempt in (0, 1):
            try:
                return fn(_open(), _conn["proto"])
            except Offline:
                _drop()
                if attempt:
                    raise
            except (OSError, struct.error):
                _drop()
                if attempt:
                    raise Offline("lost the connection to OpenRGB")


def _devices(force=False):
    if not force and _cache["devices"] is not None and time.time() - _cache["at"] < 20:
        return _cache["devices"]

    def get(s, proto):
        _send(s, 0, COUNT)
        n, = struct.unpack("<I", _recv(s, COUNT)[:4])
        out = []
        for i in range(min(n, 64)):
            _send(s, i, DATA, struct.pack("<I", proto))
            out.append(_parse_device(_recv(s, DATA), proto))
        return out
    devs = _talk(get)
    _cache["devices"], _cache["at"] = devs, time.time()
    return devs


# ---------- what the screen sees ----------
def _public_mode(i, m):
    has_color = bool(m["flags"] & (HAS_PER_LED | HAS_MODE_COLOR))
    return {"i": i, "name": m["name"], "color": has_color,
            "speed": bool(m["flags"] & HAS_SPEED) and m["speed_min"] != m["speed_max"],
            "bright": bool(m["flags"] & HAS_BRIGHTNESS) and m.get("bright_min", 0) != m.get("bright_max", 0),
            "saves": bool(m["flags"] & MANUAL_SAVE)}


def _summary(i, d):
    mode = d["modes"][d["active"]] if 0 <= d["active"] < len(d["modes"]) else None
    shown = [c for c in (mode["colors"] if mode and mode["color_mode"] == CM_MODE and mode["colors"] else d["colors"])][:24]
    sp = bright = None
    if mode:
        if mode["flags"] & HAS_SPEED and mode["speed_min"] != mode["speed_max"]:
            lo, hi = mode["speed_min"], mode["speed_max"]
            sp = round(100 * (mode["speed"] - lo) / (hi - lo))
        if mode["flags"] & HAS_BRIGHTNESS and mode.get("bright_min", 0) != mode.get("bright_max", 0):
            lo, hi = mode["bright_min"], mode["bright_max"]
            bright = round(100 * (mode["bright"] - lo) / (hi - lo))
    return {"i": i, "name": d["name"], "vendor": d.get("vendor", ""),
            "kind": DEVICE_TYPES[d["type"]] if 0 <= d["type"] < len(DEVICE_TYPES) else "Device",
            "active": d["active"], "modes": [_public_mode(j, m) for j, m in enumerate(d["modes"])],
            "zones": [{"i": j, "name": z["name"], "leds": z["leds"]} for j, z in enumerate(d["zones"]) if z["leds"]],  # empty headers hidden
            "leds": len(d["colors"]), "colors": list(dict.fromkeys(_color(c) for c in shown))[:8],
            "speed": sp, "bright": bright,
            # for the preview: the LEDs' colours in order (a few), and the effect's name
            "preview": [_color(c) for c in (shown if shown else [0])][:16], "effect": mode["name"] if mode else "",
            # an effect with its own colours (Rain, Color Shift...): how many, and which, so each can be picked
            "slots": [_color(c) for c in (mode["colors"] if mode else [])] if mode and mode["flags"] & HAS_MODE_COLOR
            and not mode["flags"] & HAS_PER_LED and mode["color_mode"] == CM_MODE and len(mode["colors"]) > 1 else []}


def state():
    try:
        devs = _devices()
    except Offline as ex:
        return {"online": False, "why": str(ex), "openrgb": _installed()}
    try:
        profiles = _talk(_profiles)
    except Offline:
        profiles = []
    out = [_summary(i, d) for i, d in enumerate(devs)]
    names = [x["name"] for x in out]
    for x in out:  # two RAM sticks of the same kind: "… 1" and "… 2"
        if names.count(x["name"]) > 1:
            x["name"] += f" {sum(1 for y in out[:out.index(x) + 1] if y['name'].startswith(x['name']))}"
    return {"online": True, "devices": out, "profiles": profiles}


def _profiles(s, proto):
    if proto < 2:
        return []
    _send(s, 0, PROFILES)
    b = _recv(s, PROFILES)
    n, = struct.unpack_from("<H", b, 4)
    o, out = 6, []
    for _ in range(n):
        name, o = _s(b, o)
        out.append(name)
    return out


# ---------- changes ----------
def _pick_mode(d, mode_i):
    """The mode to use for "this colour": the one asked for, else Static, else Direct, else the first with a colour."""
    if mode_i is not None:
        if not 0 <= mode_i < len(d["modes"]):
            raise ValueError("that effect isn't there any more")
        return mode_i
    names = [m["name"].lower() for m in d["modes"]]
    for want in ("static", "direct", "custom"):
        if want in names and d["modes"][names.index(want)]["flags"] & (HAS_PER_LED | HAS_MODE_COLOR):
            return names.index(want)
    for j, m in enumerate(d["modes"]):
        if m["flags"] & (HAS_PER_LED | HAS_MODE_COLOR):
            return j
    raise ValueError(f"{d['name']} has no colour to set")


def _scale(pct, lo, hi):
    pct = max(0, min(100, int(pct)))
    return round(lo + (hi - lo) * pct / 100)


_last_color = {"c": None}  # the colour picked last: an effect with its own colours starts from it


def _hue_shift(c, deg):
    import colorsys
    r, g, b = c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    r, g, b = colorsys.hls_to_rgb((h + deg / 360) % 1, l, s)
    return round(r * 255) | (round(g * 255) << 8) | (round(b * 255) << 16)


def _effect_colors(m, c=None):
    """Colours for an effect that takes its own (Color Shift, Rain, Visor...): the one picked, plus a second
    one for effects that move between two. OpenRGB often keeps them black, which looks like the light is off."""
    n = max(1, m["colors_min"] or len(m["colors"]) or 1)
    if m["colors_max"]:
        n = min(n, m["colors_max"])
    base = c if c is not None else _last_color["c"]
    if base is None:
        if any(m["colors"]):
            return m["colors"]
        base = 0x2A2AFF  # a red (stored as 0xBBGGRR) to start from
    return [base if i == 0 else _hue_shift(base, 150 * i) for i in range(n)]


def apply(dev_i, mode_i=None, color=None, zone=None, speed=None, bright=None, devs=None, slot=None):
    devs = devs or _devices(force=True)
    if not 0 <= dev_i < len(devs):
        raise ValueError("that device isn't there any more")
    d = devs[dev_i]
    c = _rgb(color) if color is not None else None
    act = d["modes"][d["active"]] if 0 <= d["active"] < len(d["modes"]) else None
    if mode_i is not None:
        mi = mode_i
    elif c is not None:
        # a colour while an effect with its own colours runs recolours that effect; otherwise a plain colour
        keep = act and act["flags"] & HAS_MODE_COLOR and not act["flags"] & HAS_PER_LED and act["name"].lower() not in ("static", "direct")
        mi = d["active"] if keep else _pick_mode(d, None)
    else:
        mi = d["active"]
    if not 0 <= mi < len(d["modes"]):
        raise ValueError("that effect isn't there any more")
    m = dict(d["modes"][mi])
    if speed is not None and m["flags"] & HAS_SPEED and m["speed_min"] != m["speed_max"]:
        m["speed"] = _scale(speed, m["speed_min"], m["speed_max"])
    if m["flags"] & HAS_BRIGHTNESS and m.get("bright_min", 0) != m.get("bright_max", 0):
        if bright is not None:
            m["bright"] = _scale(bright, m["bright_min"], m["bright_max"])
        elif mi != d["active"] and m.get("bright", 0) == m["bright_min"]:
            m["bright"] = m["bright_max"]  # a new effect stored at zero brightness: full
    if mi != d["active"] and m["flags"] & HAS_SPEED and m["speed_min"] != m["speed_max"] and speed is None:
        m["speed"] = (m["speed_min"] + m["speed_max"]) // 2  # a new effect: medium speed
    if c is not None:
        _last_color["c"] = c
    if c is not None and m["flags"] & HAS_PER_LED:
        m["color_mode"] = CM_PER_LED
    elif m["flags"] & HAS_MODE_COLOR and slot is not None and c is not None and 0 <= slot < max(len(m["colors"]), m["colors_min"]):
        m["color_mode"] = CM_MODE  # one of an effect's colours (the first or the second of Rain...)
        cols = list(m["colors"]) if any(m["colors"]) else _effect_colors(m)
        while len(cols) < m["colors_min"]:
            cols.append(cols[-1] if cols else c)
        cols[slot] = c
        m["colors"] = cols
    elif m["flags"] & HAS_MODE_COLOR and (c is not None or mi != d["active"] or not any(m["colors"])):
        m["color_mode"] = CM_MODE
        m["colors"] = _effect_colors(m, c)
    elif mode_i is not None and m["color_mode"] == CM_NONE and m["flags"] & HAS_RANDOM:
        m["color_mode"] = CM_RANDOM
    per_led = c if c is not None and m["color_mode"] == CM_PER_LED else None
    if per_led is None and mi != d["active"] and m["color_mode"] == CM_PER_LED and m["flags"] & HAS_PER_LED and not any(d["colors"]):
        per_led = _last_color["c"] if _last_color["c"] is not None else 0xFFFFFF  # Static/Direct with every LED black

    def go(s, proto):
        body = struct.pack("<i", mi) + _pack_mode(m, proto)
        _send(s, dev_i, UPDATE_MODE, struct.pack("<I", len(body) + 4) + body)
        if per_led is not None:
            if zone is not None and 0 <= zone < len(d["zones"]):
                n = d["zones"][zone]["leds"]
                body = struct.pack("<IH", zone, n) + struct.pack(f"<{n}I", *([per_led] * n))
                _send(s, dev_i, UPDATE_ZONE_LEDS, struct.pack("<I", len(body) + 4) + body)
            else:
                n = len(d["colors"])
                body = struct.pack("<H", n) + struct.pack(f"<{n}I", *([per_led] * n))
                _send(s, dev_i, UPDATE_LEDS, struct.pack("<I", len(body) + 4) + body)
    _talk(go)
    _cache["at"] = 0


def save(dev_i):
    """Store the current effect in the device itself, so it stays after a restart (devices that support it)."""
    devs = _devices(force=True)
    if not 0 <= dev_i < len(devs):
        raise ValueError("that device isn't there any more")
    d = devs[dev_i]
    m = d["modes"][d["active"]]
    if not m["flags"] & MANUAL_SAVE:
        raise ValueError(f"{d['name']} keeps its colours by itself, or can't store them")

    def go(s, proto):
        body = struct.pack("<i", d["active"]) + _pack_mode(m, proto)
        _send(s, dev_i, SAVE_MODE, struct.pack("<I", len(body) + 4) + body)
    _talk(go)


def load_profile(name):
    if not isinstance(name, str) or not 0 < len(name) <= 200 or "\0" in name:
        raise ValueError("pick a profile")
    _talk(lambda s, proto: _send(s, 0, LOAD_PROFILE, name.encode() + b"\0"))
    _cache["at"] = 0


# ---------- starting OpenRGB ----------
def _installed():
    if shutil.which("openrgb"):
        return "openrgb"
    for base in ("/var/lib/flatpak", os.path.expanduser("~/.local/share/flatpak")):
        if os.path.isdir(os.path.join(base, "app", FLATPAK_ID)):
            return "flatpak"
    return ""


def start_openrgb():
    how = _installed()
    if not how:
        raise ValueError("OpenRGB isn't installed")
    cmd = ["openrgb"] if how == "openrgb" else ["flatpak", "run", FLATPAK_ID]
    subprocess.Popen(cmd + ["--server", "--startminimized"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(40):  # it scans for devices first; that takes a few seconds
        time.sleep(0.5)
        try:
            socket.create_connection((HOST, PORT), timeout=0.5).close()
            time.sleep(1.5)
            return state()
        except OSError:
            pass
    return state()


def _int(v, name, lo=0, hi=100):
    if v is None:
        return None
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not lo <= v <= hi:
        raise ValueError(f"bad {name}")
    return int(v)


def handle(action, payload, ctx):
    payload = payload if isinstance(payload, dict) else {}
    if action == "state":
        return state()
    if action == "start":
        return start_openrgb()
    if action == "set":
        targets = payload.get("devices")
        devs = _devices(force=True)
        if not isinstance(targets, list) or not targets:
            raise ValueError("pick a device")
        errors = []
        for t in targets[:64]:
            dev_i = _int(t, "device", 0, 63)
            try:
                apply(dev_i, _int(payload.get("mode"), "effect", 0, 255), payload.get("color"),
                      _int(payload.get("zone"), "zone", 0, 255), _int(payload.get("speed"), "speed"),
                      _int(payload.get("bright"), "brightness"), devs=devs, slot=_int(payload.get("slot"), "colour", 0, 15))
            except ValueError as ex:
                if len(targets) == 1:
                    raise
                errors.append(str(ex))
        st = state()
        st["note"] = "; ".join(errors[:2])
        return st
    if action == "off":
        devs = _devices(force=True)
        for i, d in enumerate(devs):
            names = [m["name"].lower() for m in d["modes"]]
            if "off" in names:
                apply(i, names.index("off"), devs=devs)
            else:
                try:
                    apply(i, None, "#000000", devs=devs)
                except ValueError:
                    pass
        return state()
    if action == "save":
        save(_int(payload.get("device"), "device", 0, 63))
        return state()
    if action == "profile":
        load_profile(payload.get("name"))
        time.sleep(0.4)
        return state()
    raise ValueError("unknown action")
