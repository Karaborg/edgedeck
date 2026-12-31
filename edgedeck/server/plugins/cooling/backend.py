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
import tempfile
import threading
import time

import store  # the service's own safe file saving (server/store.py)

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
MAX_PICTURE = 6 << 20  # what goes to the pump


def _picture_ext(data):
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    return None


MAX_DOWNLOAD = 15 << 20


def _video_ext(data):
    if data[4:8] == b"ftyp":
        return ".mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    return None


def _public_host(host):
    """True when every address the name points to is on the internet (not this computer or your network)."""
    import ipaddress
    import socket
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            return False
    return bool(infos)


def download(url):
    """A picture or video from a link (https only, internet addresses only, up to 15 MB)."""
    import urllib.parse
    import urllib.request
    u = urllib.parse.urlparse(str(url or "").strip())
    if u.scheme != "https" or not u.hostname or len(url) > 2000:
        raise ValueError("paste a link that starts with https://")
    if not _public_host(u.hostname):
        raise ValueError("that link doesn't point to the internet")

    class NoLocalRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            n = urllib.parse.urlparse(newurl)
            if n.scheme != "https" or not n.hostname or not _public_host(n.hostname):
                raise ValueError("that link redirects somewhere EdgeDeck won't follow")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    opener = urllib.request.build_opener(NoLocalRedirect)
    try:
        with opener.open(urllib.request.Request(url, headers={"User-Agent": "EdgeDeck-cooling"}), timeout=20) as r:
            data = r.read(MAX_DOWNLOAD + 1)
    except ValueError:
        raise
    except Exception as ex:
        raise ValueError(f"couldn't download it ({getattr(ex, 'code', None) or 'no answer'})")
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("that file is over 15 MB")
    return data


def _to_gif(ctx, data, ext):
    """A short video (MP4, WebM) as a looping GIF for the pump screen: 10 seconds at most, 240 px, 15 frames a second."""
    ffmpeg = shutil.which("ffmpeg") or shutil.which("ffmpeg", path=os.pathsep.join(LC_PLACES))
    if not ffmpeg:
        raise ValueError("a video needs ffmpeg to become a GIF; install ffmpeg, or pick a GIF")
    os.makedirs(ctx["data_dir"], exist_ok=True)
    src = os.path.join(ctx["data_dir"], "source" + ext)
    out = os.path.join(ctx["data_dir"], "converted.gif")
    with open(src, "wb") as f:
        f.write(data)
    vf = ("fps=15,scale=240:240:force_original_aspect_ratio=increase,crop=240:240,"
          "split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer")
    try:
        r = subprocess.run([ffmpeg, "-v", "error", "-y", "-t", "10", "-i", src, "-vf", vf, "-loop", "0", out],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        if r.returncode or not os.path.isfile(out):
            raise ValueError("couldn't turn that video into a GIF")
        with open(out, "rb") as f:
            return f.read()
    finally:
        for p in (src, out):
            try:
                os.remove(p)
            except OSError:
                pass


def save_bytes(ctx, data):
    """Store a picture for the screen; a video is turned into a GIF first."""
    vext = _video_ext(data)
    if vext:
        data = _to_gif(ctx, data, vext)
    if not 0 < len(data) <= MAX_PICTURE:
        raise ValueError("that picture is over 6 MB; pick a smaller one")
    ext = _picture_ext(data)
    if not ext:
        raise ValueError("pick a GIF, PNG, JPEG or a short MP4 / WebM video")
    os.makedirs(ctx["data_dir"], exist_ok=True)
    for old in glob.glob(os.path.join(ctx["data_dir"], "screen.*")):
        os.remove(old)
    path = os.path.join(ctx["data_dir"], "screen" + ext)
    with open(path, "wb") as f:
        f.write(data)
    return path


def save_picture(ctx, b64):
    import base64
    try:
        data = base64.b64decode(str(b64 or ""), validate=True)
    except ValueError:
        raise ValueError("couldn't read that file")
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("that file is over 15 MB")
    return save_bytes(ctx, data)


# The screen goes through lcd_helper.py, run with liquidctl's own Python and kept open: it draws the CPU + GPU
# dial and plays GIFs frame by frame (Kraken 2023 firmware 2.x can't take a GIF in one go). Without it (a
# liquidctl that isn't a Python script), the liquidctl command line is used for what it can do.
HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lcd_helper.py")
_helper = {"proc": None, "dev": None, "lock": threading.Lock()}
_gauge = {"dev": None, "last": None, "at": 0}
_job = {"state": "", "msg": ""}  # a picture or video on its way to the cooler (download, convert, send)


def _lc_python():
    exe = _lc_exe()
    try:
        with open(os.path.realpath(exe), "rb") as f:
            first = f.readline().decode(errors="ignore").strip()
    except (OSError, TypeError):
        return None
    if first.startswith("#!") and "python" in first:
        py = first[2:].strip().split()
        return py if os.path.isfile(py[0]) or py[0] == "/usr/bin/env" else None
    return None


def _helper_call(dev, cmd, timeout=40):
    """Send one command to the helper (starting it for this cooler if needed); its answer, or raise."""
    import select
    with _helper["lock"]:
        p = _helper["proc"]
        if not p or p.poll() is not None or _helper["dev"] != dev:
            if p and p.poll() is None:
                p.stdin.close()
                p.wait(timeout=5)
            py = _lc_python()
            if not py:
                raise LookupError("no liquidctl Python")
            env = dict(os.environ, PYTHONWARNINGS="ignore")
            p = subprocess.Popen(py + [HELPER, dev], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 text=True, bufsize=1, env=env, start_new_session=True)
            _helper.update(proc=p, dev=dev)
        p.stdin.write(json.dumps(cmd) + "\n")
        p.stdin.flush()
        ready, _, _ = select.select([p.stdout], [], [], timeout)
        line = p.stdout.readline().strip() if ready else ""
        if not line:
            p.kill()
            _helper["proc"] = None
            raise ValueError("the cooler didn't answer")
        if line.startswith("err"):
            if "no cooler" in line:
                p.kill()
                _helper["proc"] = None
            raise ValueError(line[4:] or "the cooler said no")
        return line


def _gpu_temp():
    try:
        import nvml  # the service's own NVIDIA reader (server/nvml.py)
        g = nvml.gpu()
        if g and g.get("temp") is not None:
            return g["temp"]
    except Exception:
        pass
    for h in glob.glob(os.path.join(HWMON, "hwmon*")):
        if _read(os.path.join(h, "name")) in ("amdgpu", "nouveau", "i915", "xe"):
            v = _num(os.path.join(h, "temp1_input"), 1000)
            if v is not None:
                return v
    return None


def _cpu_load(prev={}):
    """% of the CPU busy since the last call, from /proc/stat."""
    try:
        with open("/proc/stat") as f:
            v = [int(x) for x in f.readline().split()[1:]]
    except (OSError, ValueError):
        return None
    idle, total = v[3] + (v[4] if len(v) > 4 else 0), sum(v)
    last = prev.get("v")
    prev["v"] = (idle, total)
    if not last or total == last[1]:
        return None
    return max(0.0, min(100.0, 100 * (1 - (idle - last[0]) / (total - last[1]))))


def _gpu_load():
    try:
        import nvml
        g = nvml.gpu()
        return g["util"] if g else None
    except Exception:
        return None


def _gauge_loop():
    """While the dial is chosen: temperatures and loads every second, to the helper, which glides the dial to them."""
    last = None
    while _gauge["dev"]:
        dev = _gauge["dev"]
        sens = sensors()
        vals = {"cpu": next((x["value"] for x in sens if x["group"] == "CPU"), None), "gpu": _gpu_temp(),
                "liquid": next((x["value"] for x in sens if x["kind"] == "temp" and re.search(r"coolant|liquid", x["name"], re.I)), None),
                "cpu_load": _cpu_load(), "gpu_load": _gpu_load()}
        key = tuple(None if v is None else round(v * (10 if k == "liquid" else 1) / (2 if "load" in k else 1)) for k, v in vals.items())
        if key != last or time.time() - _gauge["at"] > 30 or _gauge["last"] is None:
            if _gauge["dev"] != dev:  # the screen was switched to something else meanwhile
                break
            try:
                _helper_call(dev, dict(vals, cmd="gauge"), timeout=20)
                last, _gauge["last"], _gauge["at"] = key, key, time.time()
            except Exception:
                time.sleep(5)
        time.sleep(1)


def _start_gauge(dev):
    first = not _gauge["dev"]
    _gauge.update(dev=dev, last=None, at=0)
    if first:
        threading.Thread(target=_gauge_loop, daemon=True).start()


def screen(dev, choice):
    """choice: {"show": "liquid" | "gauge" | "picture", "path": ...}, and "brightness" 0-100, "turn" 0/90/180/270."""
    d = {x["match"]: x for x in coolers()}.get(dev)
    if not d or not d.get("lcd"):
        raise ValueError("this cooler has no screen liquidctl can set")
    if choice.get("show") and choice["show"] != "gauge" and _gauge["dev"]:
        _gauge["dev"] = None
        time.sleep(1.2)  # let the dial's last update finish
    use_helper = bool(_lc_python())
    if use_helper:
        for k, cmd in (("brightness", "brightness"), ("turn", "orientation")):
            if choice.get(k) is not None:
                _helper_call(dev, {"cmd": cmd, "value": int(choice[k])})
        show = choice.get("show")
        if show == "gauge":
            _start_gauge(dev)
        elif show == "liquid":
            _helper_call(dev, {"cmd": "liquid"})
        elif show == "picture" and choice.get("path") and os.path.isfile(choice["path"]):
            _helper_call(dev, {"cmd": "gif" if choice["path"].endswith(".gif") else "static", "path": choice["path"]}, timeout=120)
        if choice.get("turn") is not None and _gauge["dev"]:
            _gauge["last"] = None  # redraw the dial the new way round
        return ""
    if choice.get("show") == "gauge":
        raise ValueError("the CPU + GPU dial needs liquidctl installed as a Python program (Homebrew, pipx or your distro's package)")
    base = ["--match", dev, "--direct-access"]
    with _lock:
        if choice.get("brightness") is not None:
            _lc(*base, "set", "lcd", "screen", "brightness", str(int(choice["brightness"])))
        if choice.get("turn") is not None:
            _lc(*base, "set", "lcd", "screen", "orientation", str(int(choice["turn"])))
        if choice.get("show") == "liquid":
            _lc(*base, "set", "lcd", "screen", "liquid")
        elif choice.get("show") == "picture" and choice.get("path") and os.path.isfile(choice["path"]):
            if choice["path"].endswith(".gif"):
                try:
                    _lc(*base, "set", "lcd", "screen", "gif", choice["path"], timeout=90)
                except ValueError as ex:
                    if "firmware" not in str(ex):
                        raise
                    _lc(*base, "set", "lcd", "screen", "static", choice["path"], timeout=60)
                    return "This firmware can't take animated GIFs from the liquidctl command, so it shows the first frame."
            else:
                _lc(*base, "set", "lcd", "screen", "static", choice["path"], timeout=60)
    return ""


def preview(ctx, dev):
    """What the pump shows, for the small preview: the dial's last frame or your picture, as a data URL."""
    import base64
    sc = _load(ctx).get("screens", {}).get(dev, {})
    path = None
    if sc.get("show") == "gauge":
        folder = os.path.join(tempfile.gettempdir(), f"edgedeck-lcd-{os.getuid()}")
        try:
            st = os.lstat(folder)
            path = os.path.join(folder, "frame.png") if st.st_uid == os.getuid() and not os.path.islink(folder) else None
        except OSError:
            path = None
        if path and os.path.islink(path):
            path = None
    elif sc.get("show") == "picture":
        path = sc.get("path")
    if not path or not os.path.isfile(path) or os.path.getsize(path) > 6 << 20:
        return {"show": sc.get("show") or "", "img": None}
    with open(path, "rb") as f:
        data = f.read()
    mime = "image/gif" if data[:3] == b"GIF" else "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    return {"show": sc["show"], "img": f"data:{mime};base64," + base64.b64encode(data).decode()}


# ---------- saved choice ----------
def _path(ctx):
    return os.path.join(ctx["data_dir"], "cooling.json")


def _load(ctx):
    return store.read(_path(ctx), {}, dict)


def _save(ctx, data):
    store.write(_path(ctx), data)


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
            for _ in range(6):  # right after boot the cooler may not be there yet
                if not _applied_boot["done"]:  # removed from the panel meanwhile
                    return
                try:
                    screen(dev, choice)
                    break
                except Exception:
                    time.sleep(10)
    threading.Thread(target=run, daemon=True).start()


def start(ctx):
    """When the service starts (not only when you open Cooling): speeds back on, and the pump screen's dial
    running again, otherwise the screen keeps the last picture it got and the numbers look stuck."""
    _boot_reapply(ctx)


def _close_helper():
    with _helper["lock"]:
        p, _helper["proc"] = _helper["proc"], None
        if p and p.poll() is None:
            try:
                p.stdin.close()
                p.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                p.kill()


def resume(ctx):
    """After sleep the cooler may have been without power and its connection is stale: a new helper, and everything
    you chose set again."""
    _close_helper()
    _applied_boot["done"] = False
    _boot_reapply(ctx)


def stop(ctx):
    """Removed from the panel: a dial nobody updates would show old numbers, so the pump's screen goes back to its own.
    Fan and pump speeds stay as set (the cooler keeps them itself). Your choices stay saved for when you add it again."""
    dev = _gauge["dev"]
    try:
        if dev:
            screen(dev, {"show": "liquid"})
    finally:
        _gauge["dev"] = None
        _close_helper()
        _applied_boot["done"] = False


def state(ctx):
    _boot_reapply(ctx)
    data = _load(ctx)
    saved = data.get("choices", {})
    has_lc = bool(_lc_exe())
    screens = {k: {x: v[x] for x in ("show", "brightness", "turn") if x in v} for k, v in data.get("screens", {}).items()}
    pv = {k: int(os.path.getmtime(v["path"])) if v.get("path") and os.path.isfile(v["path"]) else 0
          for k, v in data.get("screens", {}).items()}
    return {"sensors": sensors(), "liquidctl": has_lc, "coolers": coolers() if has_lc else [],
            "choices": saved, "screens": screens, "job": dict(_job), "preview_v": {k: f"{screens[k].get('show')}:{pv[k]}:{_gauge['at'] if screens[k].get('show') == 'gauge' else 0}" for k in screens},
            "dial": bool(_lc_python()), "profiles": [{"id": k, "name": v["name"]} for k, v in PROFILES.items()],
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
        with store.lock(_path(ctx)):
            data = _load(ctx)
            data.setdefault("choices", {})[dev] = choice
            _save(ctx, data)
        return state(ctx)
    if action == "gallery":  # open a GIF gallery in your normal browser, to copy a link from
        subprocess.Popen(["xdg-open", "https://nzxt-esc.com/gallery/gif/"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return {"ok": True}
    if action == "clipboard":  # the link you copied on your computer, for the link field (only if it is a link)
        for cmd in (["wl-paste", "--no-newline", "--type", "text/plain"], ["xclip", "-o", "-selection", "clipboard"], ["xsel", "-ob"]):
            if shutil.which(cmd[0]):
                try:
                    t = subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout.strip()
                except (OSError, subprocess.SubprocessError):
                    continue
                if re.fullmatch(r"https://\S{4,2000}", t):
                    return {"url": t}
                return {"url": ""}
        raise ValueError("can't read the clipboard here (needs wl-paste or xclip)")
    if action == "preview":
        return preview(ctx, str(payload.get("device") or ""))
    if action == "screen":
        dev = payload.get("device")
        if not isinstance(dev, str):
            raise ValueError("pick a cooler")
        if _job["state"] == "working":
            raise ValueError("still sending the last one; give it a moment")
        data = _load(ctx)
        cur = dict(data.get("screens", {}).get(dev, {}))
        for k, lo, hi in (("brightness", 0, 100), ("turn", 0, 270)):
            v = payload.get(k)
            if v is not None:
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi or (k == "turn" and v % 90):
                    raise ValueError(f"bad {k}")
                cur[k] = int(v)
        change = {k: cur[k] for k in ("brightness", "turn") if payload.get(k) is not None}
        if payload.get("show") in ("liquid", "gauge"):
            cur["show"] = change["show"] = payload["show"]
            cur.pop("path", None)

        def finish(note=""):
            with store.lock(_path(ctx)):
                data = _load(ctx)
                data.setdefault("screens", {})[dev] = cur
                _save(ctx, data)
            _job.update(state="done", msg=note or "Done.")

        if payload.get("picture") or payload.get("url"):
            # download, convert and send take a while: in the background, the screen follows its progress
            pic, url = payload.get("picture"), payload.get("url")
            _job.update(state="working", msg="Downloading it…" if url else "Reading the file…")

            def work():
                try:
                    if url:
                        raw = download(url)
                        _job["msg"] = "Turning the video into a GIF…" if _video_ext(raw) else "Sending it to the cooler…"
                        path = save_bytes(ctx, raw)
                    else:
                        path = save_picture(ctx, pic)
                    _job["msg"] = "Sending it to the cooler… a GIF can take a minute."
                    cur.update(show="picture", path=path)
                    finish(screen(dev, dict(change, show="picture", path=path)))
                except Exception as ex:
                    _job.update(state="error", msg=str(ex) if isinstance(ex, (ValueError, LookupError)) else "couldn't send it")
            threading.Thread(target=work, daemon=True).start()
            return state(ctx)
        note = screen(dev, change)
        finish(note)
        return dict(state(ctx), note=note)
    raise ValueError("unknown action")
