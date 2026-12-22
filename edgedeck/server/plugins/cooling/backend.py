"""Cooling: temperatures and fan/pump speeds, and quiet/balanced/performance curves for AIO coolers.

Reading needs nothing: the kernel's hwmon sensors (/sys/class/hwmon) already list CPU, coolant, RAM and
drive temperatures and fan and pump speeds (NZXT Kraken, Corsair, motherboard fan headers, ...).

Changing speeds goes through liquidctl (free, GPL), when it's installed and allowed to use the cooler
(its udev rules). EdgeDeck never writes to /sys or asks for root; the motherboard's own fan headers stay
with the BIOS (or a tool like CoolerControl)."""
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time

HWMON = "/sys/class/hwmon"
CPU_NAMES = ("k10temp", "coretemp", "zenpower")
RAM_NAMES = ("spd5118", "jc42", "ee1004")
DRIVE_NAMES = ("nvme", "drivetemp")

# curves: (liquid °C, duty %) pairs, as liquidctl takes them; the cooler follows them by itself
PROFILES = {
    "silent": {"name": "Silent", "pump": [(20, 50), (30, 60), (35, 70), (40, 85), (45, 100)],
               "fan": [(20, 25), (30, 35), (35, 50), (40, 75), (45, 100)]},
    "balanced": {"name": "Balanced", "pump": [(20, 60), (30, 70), (35, 80), (40, 90), (45, 100)],
                 "fan": [(20, 30), (30, 45), (35, 60), (40, 85), (45, 100)]},
    "performance": {"name": "Performance", "pump": [(20, 80), (30, 90), (35, 100)],
                    "fan": [(20, 50), (30, 65), (35, 80), (40, 100)]},
}
FIXED_MIN = {"pump": 50, "fan": 20}  # a pump much below half can starve the CPU block; fans may stop below 20%

_lock = threading.Lock()
_applied_boot = {"done": False}


def _read(p):
    try:
        with open(p) as f:
            return f.read().strip()
    except OSError:
        return None


def _num(p, div=1):
    v = _read(p)
    try:
        return int(v) / div if v is not None else None
    except ValueError:
        return None


def sensors():
    """[{"group", "name", "kind": "temp"|"fan", "value", "unit"}] from every hwmon device."""
    out = []
    ram_n = drive_n = 0
    for h in sorted(glob.glob(os.path.join(HWMON, "hwmon*")), key=lambda p: int(re.sub(r"\D", "", p) or 0)):
        name = _read(os.path.join(h, "name")) or ""
        temps = sorted(glob.glob(os.path.join(h, "temp*_input")))
        fans = sorted(glob.glob(os.path.join(h, "fan*_input")))
        if name in CPU_NAMES:
            for t in temps:
                label = _read(t.replace("_input", "_label")) or "CPU"
                if label in ("Tctl", "Package id 0", "Tdie") or len(temps) == 1:
                    out.append({"group": "CPU", "name": "CPU", "kind": "temp", "value": _num(t, 1000), "unit": "°C"})
                    break
        elif name in RAM_NAMES:
            ram_n += 1
            for t in temps[:1]:
                out.append({"group": "RAM", "name": f"RAM stick {ram_n}", "kind": "temp", "value": _num(t, 1000), "unit": "°C"})
        elif name in DRIVE_NAMES:
            drive_n += 1
            for t in temps[:1]:
                out.append({"group": "Drives", "name": f"Drive {drive_n}", "kind": "temp", "value": _num(t, 1000), "unit": "°C"})
        elif name in ("amdgpu", "nouveau", "i915", "xe", "iwlwifi_1", "mt7921_phy0", "acpitz") or name.startswith(("hidpp", "mt79", "iwl", "BAT")):
            continue
        else:
            group = {"kraken2023": "NZXT Kraken", "kraken3": "NZXT Kraken", "kraken2": "NZXT Kraken", "nzxtsmart2": "NZXT controller",
                     "corsaircpro": "Corsair Commander", "corsairpsu": "Corsair PSU", "corsair_cpro": "Corsair Commander",
                     "asusec": "Motherboard", "asus_ec_sensors": "Motherboard", "nct6775": "Motherboard", "nct6798": "Motherboard",
                     "nct6799": "Motherboard", "it87": "Motherboard", "it8688": "Motherboard", "it8689": "Motherboard",
                     "asus": "Motherboard", "gigabyte_wmi": "Motherboard", "dell_smm": "Motherboard"}.get(name, name)
            for t in temps:
                v = _num(t, 1000)
                label = _read(t.replace("_input", "_label")) or "Temperature"
                if v is not None and -20 < v < 150 and not (group == "Motherboard" and v <= 0):
                    out.append({"group": group, "name": label, "kind": "temp", "value": v, "unit": "°C"})
            for f in fans:
                v = _num(f)
                label = _read(f.replace("_input", "_label")) or ("Fan " + re.sub(r"\D", "", os.path.basename(f)))
                if v is not None and (v > 0 or group != "Motherboard"):
                    out.append({"group": group, "name": label, "kind": "fan", "value": v, "unit": "rpm"})
    return out


# ---------- liquidctl ----------
# where liquidctl may be: the system, Homebrew (Bazzite, Silverblue) or pipx; the service's PATH may lack the last two
LC_PLACES = ("/home/linuxbrew/.linuxbrew/bin", os.path.expanduser("~/.linuxbrew/bin"), os.path.expanduser("~/.local/bin"),
             "/usr/local/bin")


def _lc_exe():
    return shutil.which("liquidctl") or shutil.which("liquidctl", path=os.pathsep.join(LC_PLACES))


def _lc(*args, timeout=15):
    exe = _lc_exe()
    if not exe:
        raise LookupError("liquidctl isn't installed")
    env = dict(os.environ, PYTHONWARNINGS="ignore")  # some builds print SyntaxWarnings before the answer
    r = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env)
    if r.returncode:
        msg = (r.stderr or r.stdout).strip().splitlines()
        msg = msg[-1] if msg else "liquidctl failed"
        if "ermission" in msg or "access" in msg.lower() or "langid" in msg:
            msg = "liquidctl isn't allowed to use the cooler: install liquidctl's udev rules (71-liquidctl.rules)"
        raise ValueError(msg[:200])
    return r.stdout


_list_cache = {"at": 0, "devs": []}


def coolers():
    """Devices liquidctl can set speeds on: [{"match", "name", "pump", "fan"}]."""
    if time.time() - _list_cache["at"] < 60:
        return _list_cache["devs"]
    devs = []
    try:
        for d in json.loads(_lc("--json", "list") or "[]"):
            desc = str(d.get("description", ""))
            low = desc.lower()
            # what each family takes; others are listed without controls
            pump = any(k in low for k in ("kraken", "h100i", "h115i", "h150i", "h170i", "elite", "capellix", "hydro", "platinum", "pro xt", "ek-"))
            fan = pump or any(k in low for k in ("smart device", "commander", "rgb & fan", "grid+"))
            # the pump's own screen: Kraken Z3, 2023 and Elite (liquidctl "set lcd screen ...")
            lcd = "kraken" in low and any(k in low for k in ("z53", "z63", "z73", "z3", "2023", "2024", "elite", "plus"))
            if pump or fan or lcd:  # liquidctl also lists RGB-only devices (e.g. ASUS Aura): those belong to Lighting
                devs.append({"match": desc, "name": desc, "pump": pump, "fan": fan, "lcd": lcd})
    except (LookupError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired, OSError):
        pass
    _list_cache.update(at=time.time(), devs=devs)
    return devs


def _curve(points):
    return [str(x) for p in points for x in p]


def _validate(kind, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("bad speed")
    v = int(value)
    if not FIXED_MIN[kind] <= v <= 100:
        raise ValueError(f"the {kind} speed must be between {FIXED_MIN[kind]}% and 100%")
    return v


def apply(dev, choice):
    """choice: {"profile": "silent"} or {"pump": 70, "fan": 40} (fixed %). liquidctl talks to the cooler directly
    (--direct-access), since writing through the kernel driver would need root."""
    devs = {d["match"]: d for d in coolers()}
    if dev not in devs:
        raise ValueError("that cooler isn't there any more")
    d = devs[dev]
    base = ["--match", dev, "--direct-access"]
    with _lock:
        try:
            _lc(*base, "initialize", timeout=20)  # most coolers want this once after a power-on; harmless again
        except ValueError:
            pass
        if "profile" in choice:
            p = PROFILES.get(choice["profile"])
            if not p:
                raise ValueError("pick a profile")
            if d["pump"]:
                _lc(*base, "set", "pump", "speed", *_curve(p["pump"]))
            if d["fan"]:
                _lc(*base, "set", "fan", "speed", *_curve(p["fan"]))
        else:
            for kind in ("pump", "fan"):
                if choice.get(kind) is not None and d[kind]:
                    _lc(*base, "set", kind, "speed", str(_validate(kind, choice[kind])))


# ---------- the pump's screen ----------
MAX_PICTURE = 6 << 20


def _picture_ext(data):
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    return None


def save_picture(ctx, b64):
    import base64
    try:
        data = base64.b64decode(str(b64 or ""), validate=True)
    except ValueError:
        raise ValueError("couldn't read that picture")
    if not 0 < len(data) <= MAX_PICTURE:
        raise ValueError("pick a picture or GIF under 6 MB")
    ext = _picture_ext(data)
    if not ext:
        raise ValueError("pick a GIF, PNG or JPEG")
    os.makedirs(ctx["data_dir"], exist_ok=True)
    for old in glob.glob(os.path.join(ctx["data_dir"], "screen.*")):
        os.remove(old)
    path = os.path.join(ctx["data_dir"], "screen" + ext)
    with open(path, "wb") as f:
        f.write(data)
    return path


def screen(dev, choice):
    """choice: {"show": "liquid"} or {"show": "picture", "path": ...}, and "brightness" 0-100, "turn" 0/90/180/270."""
    d = {x["match"]: x for x in coolers()}.get(dev)
    if not d or not d.get("lcd"):
        raise ValueError("this cooler has no screen liquidctl can set")
    base = ["--match", dev, "--direct-access"]
    with _lock:
        try:
            _lc(*base, "initialize", timeout=20)
        except ValueError:
            pass
        if choice.get("brightness") is not None:
            _lc(*base, "set", "lcd", "screen", "brightness", str(int(choice["brightness"])))
        if choice.get("turn") is not None:
            _lc(*base, "set", "lcd", "screen", "orientation", str(int(choice["turn"])))
        if choice.get("show") == "liquid":
            _lc(*base, "set", "lcd", "screen", "liquid")
        elif choice.get("show") == "picture" and choice.get("path") and os.path.isfile(choice["path"]):
            kind = "gif" if choice["path"].endswith(".gif") else "static"
            _lc(*base, "set", "lcd", "screen", kind, choice["path"], timeout=90)  # a GIF upload takes a while


# ---------- saved choice ----------
def _path(ctx):
    return os.path.join(ctx["data_dir"], "cooling.json")


def _load(ctx):
    try:
        with open(_path(ctx)) as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(ctx, data):
    os.makedirs(ctx["data_dir"], exist_ok=True)
    tmp = _path(ctx) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, _path(ctx))


def _boot_reapply(ctx):
    """Coolers forget their curves when the power goes off: set the saved choice again once per service start."""
    if _applied_boot["done"]:
        return
    _applied_boot["done"] = True
    data = _load(ctx)
    saved, screens = data.get("choices", {}), data.get("screens", {})
    if not (saved or screens) or not _lc_exe():
        return

    def run():
        for dev, choice in saved.items():
            try:
                apply(dev, choice)
            except Exception:
                pass
        for dev, choice in screens.items():
            try:
                screen(dev, choice)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


def state(ctx):
    _boot_reapply(ctx)
    data = _load(ctx)
    saved = data.get("choices", {})
    has_lc = bool(_lc_exe())
    screens = {k: {x: v[x] for x in ("show", "brightness", "turn") if x in v} for k, v in data.get("screens", {}).items()}
    return {"sensors": sensors(), "liquidctl": has_lc, "coolers": coolers() if has_lc else [],
            "choices": saved, "screens": screens, "profiles": [{"id": k, "name": v["name"]} for k, v in PROFILES.items()],
            "fixed_min": FIXED_MIN}


def handle(action, payload, ctx):
    payload = payload if isinstance(payload, dict) else {}
    if action == "state":
        return state(ctx)
    if action == "set":
        dev = payload.get("device")
        if not isinstance(dev, str):
            raise ValueError("pick a cooler")
        if payload.get("profile") is not None:
            choice = {"profile": str(payload["profile"])}
        else:
            choice = {k: _validate(k, payload[k]) for k in ("pump", "fan") if payload.get(k) is not None}
            if not choice:
                raise ValueError("pick a speed")
        apply(dev, choice)
        data = _load(ctx)
        data.setdefault("choices", {})[dev] = choice
        _save(ctx, data)
        return state(ctx)
    if action == "screen":
        dev = payload.get("device")
        if not isinstance(dev, str):
            raise ValueError("pick a cooler")
        data = _load(ctx)
        cur = dict(data.get("screens", {}).get(dev, {}))
        for k, lo, hi in (("brightness", 0, 100), ("turn", 0, 270)):
            v = payload.get(k)
            if v is not None:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi or (k == "turn" and v % 90):
                    raise ValueError(f"bad {k}")
                cur[k] = int(v)
        change = {k: cur[k] for k in ("brightness", "turn") if payload.get(k) is not None}
        if payload.get("picture"):
            cur.update(show="picture", path=save_picture(ctx, payload["picture"]))
            change.update(show="picture", path=cur["path"])
        elif payload.get("show") == "liquid":
            cur["show"] = "liquid"
            cur.pop("path", None)
            change["show"] = "liquid"
        screen(dev, change)
        data.setdefault("screens", {})[dev] = cur
        _save(ctx, data)
        return state(ctx)
    raise ValueError("unknown action")
