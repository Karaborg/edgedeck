"""Quick action buttons (mic, audio output, screenshot, screen off, lock, power) with desktop fallbacks."""
import json
import os
import re
import shutil
import subprocess
import threading
import time

C_ENV = {**os.environ, "LC_ALL": "C"}  # parse tool output in English (avoids e.g. Turkish "I"/"ı" issues)

# id: (label, icon, needs hold)
CATALOG = {
    "mic":        ("Mic", "mic", False),
    "output":     ("Output", "speaker", False),
    "screenshot": ("Screenshot", "screenshot", False),
    "night":      ("Screens off", "moon", False),
    "lock":       ("Lock", "lock", False),
    "playpause":  ("Play / Pause", "play", False),
    "sleep":      ("Sleep", "sleep", True),
    "restart":    ("Restart", "restart", True),
    "shutdown":   ("Shut down", "power", True),
    "windows":    ("Windows", "windows", True),  # only offered where it can work, see catalog()
}
DEFAULT_ACTIONS = ["mic", "output", "screenshot", "night", "lock", "sleep", "restart", "shutdown"]


def run(cmd, timeout=4):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=C_ENV)
        return r.returncode == 0, r.stdout
    except Exception:
        return False, ""


def spawn(cmd):
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def has_bus_name(name):
    ok, out = run(["busctl", "--user", "list", "--json=short"])
    try:
        return ok and any(x.get("name") == name for x in json.loads(out))
    except Exception:
        return False


# ---------- audio ----------
# The buttons' audio state (volume, mute, microphone, output) is read again only after PipeWire/PulseAudio says
# something changed (`pactl subscribe`), not with several programs every few seconds.
_audio = {"gen": 0, "cache": {}, "watch": None, "lock": threading.Lock()}


def _audio_watch():
    while True:
        try:
            p = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=C_ENV,
                                 preexec_fn=_die_with_us)
            for line in p.stdout:
                if "sink" in line or "source" in line or "server" in line or "card" in line:
                    _audio["gen"] += 1
        except Exception:
            pass
        _audio["gen"] += 1  # it stopped (audio server restarted): read again, then listen again
        time.sleep(5)


def _die_with_us():
    """In the child: end when the service ends (Linux), so no listener is left behind after a restart."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, 15)  # PR_SET_PDEATHSIG, SIGTERM
    except Exception:
        pass


def _cached(key, fn):
    if not shutil.which("pactl"):
        return fn()
    with _audio["lock"]:
        if _audio["watch"] is None:
            _audio["watch"] = threading.Thread(target=_audio_watch, daemon=True)
            _audio["watch"].start()
    gen, hit = _audio["gen"], _audio["cache"].get(key)
    if hit and hit[0] == gen and time.time() - hit[1] < 60:  # (and once a minute anyway)
        return hit[2]
    v = fn()
    _audio["cache"][key] = (gen, time.time(), v)
    return v


def _changed():
    _audio["gen"] += 1


def mic_state():
    return _cached("mic", _mic_state)


def _mic_state():
    if shutil.which("pactl"):
        ok, out = run(["pactl", "get-source-mute", "@DEFAULT_SOURCE@"])
        if ok:
            return "muted" if "yes" in out else "on"
    return "none"


def mic_toggle():
    _changed()
    if shutil.which("pactl"):
        run(["pactl", "set-source-mute", "@DEFAULT_SOURCE@", "toggle"])
    elif shutil.which("wpctl"):
        run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"])
    return mic_state()


def volume_state():
    return _cached("vol", _volume_state)


def _volume_state():
    """System output volume: {"percent": 0-150, "muted": bool}, or None without PulseAudio/PipeWire."""
    ok, out = run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"])
    m = re.search(r"(\d+)%", out) if ok else None
    if not m:
        return None
    ok, mute = run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"])
    return {"percent": int(m.group(1)), "muted": "yes" in mute}


def set_volume(arg):
    _changed()
    if arg == "mute":
        run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
    elif arg.isdigit():
        run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"])
        run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{min(int(arg), 100)}%"])
    return volume_state()


def sinks():
    """Usable outputs: not S/PDIF, and the active port is plugged in."""
    ok, out = run(["pactl", "-f", "json", "list", "sinks"])
    try:
        data = json.loads(out) if ok else []
    except Exception:
        data = []
    res = []
    for s in data:
        name = s.get("name", "")
        if "iec958" in name or "spdif" in name.lower():
            continue
        ports = {p.get("name"): p for p in s.get("ports", [])}
        port = ports.get(s.get("active_port"))
        if port and port.get("availability") == "not available":
            continue
        clean = lambda v: "" if v in (None, "(null)") else v
        desc = clean(s.get("description")) or clean((port or {}).get("description")) or name.split(".")[-1]
        res.append({"name": name, "description": desc, "port": clean((port or {}).get("description"))})
    return res


def short_sink_name(s, names):
    if s["name"] in names:
        return names[s["name"]]
    port = s.get("port", "")
    if re.search(r"hdmi|displayport", s["name"] + port, re.I):
        return "Monitor"
    if re.search(r"headphone", port, re.I):
        return "Headphones"
    if re.search(r"speaker", port, re.I):
        return "Speakers"
    d = re.sub(r"\s+(Analog|Digital)\s+(Stereo|Surround.*|Mono)$", "", s["description"])
    d = re.sub(r"\b(Gaming Headset|Headset|Wireless|USB Audio|Audio)\b", "", d).strip(" -")
    return (d or s["description"])[:14]


def output_state(names):
    return _cached(("out", json.dumps(names, sort_keys=True)), lambda: _output_state(names))


def _output_state(names):
    ok, cur = run(["pactl", "get-default-sink"])
    cur = cur.strip()
    for s in sinks():
        if s["name"] == cur:
            return short_sink_name(s, names)
    return "—"


def output_cycle(names):
    _changed()
    lst = sinks()
    if not lst:
        return "no output"
    ok, cur = run(["pactl", "get-default-sink"])
    cur = cur.strip()
    idx = next((i for i, s in enumerate(lst) if s["name"] == cur), -1)
    nxt = lst[(idx + 1) % len(lst)]
    run(["pactl", "set-default-sink", nxt["name"]])
    return short_sink_name(nxt, names)


# ---------- screen / session ----------
# Screenshot tools: (native command, Flatpak id, arguments for "select an area")
SCREENSHOT_TOOLS = {
    "flameshot": ("flameshot", "org.flameshot.Flameshot", ["gui"]),
    "spectacle": ("spectacle", "org.kde.spectacle", ["-r"]),
    "gnome-screenshot": ("gnome-screenshot", "org.gnome.Screenshot", ["-i"]),
    "ksnip": ("ksnip", "org.ksnip.ksnip", ["-r"]),
}


def installed_flatpaks():
    ok, out = run(["flatpak", "list", "--app", "--columns=application"])
    return set(out.split()) if ok else set()


def screenshot_tools():
    """Which tools are installed, for the settings page."""
    fps = installed_flatpaks()
    return [k for k, (cmd, fp, _) in SCREENSHOT_TOOLS.items() if shutil.which(cmd) or fp in fps]


def screenshot(choice):
    """choice: "" (auto), a tool name from SCREENSHOT_TOOLS, or any shell command."""
    choice = (choice or "").strip() if isinstance(choice, str) else choice
    if isinstance(choice, list):
        spawn(choice)
        return ""
    key = (choice or "").lower().replace(" ", "-")
    tools = [key] if key in SCREENSHOT_TOOLS else list(SCREENSHOT_TOOLS) if not choice else []
    if not tools:
        spawn(["sh", "-c", choice])  # a custom command
        return ""
    if "flameshot" in tools and has_bus_name("org.flameshot.Flameshot"):
        # Ask the Flameshot that's already running (tray). A second, short-lived Flameshot would take
        # the copied picture with it when it exits: on Wayland the clipboard belongs to a running program.
        ok, _ = run(["busctl", "--user", "call", "org.flameshot.Flameshot", "/", "org.flameshot.Flameshot", "captureScreen"])
        if ok:
            return ""
    fps = installed_flatpaks()
    for t in tools:
        cmd, fp, args = SCREENSHOT_TOOLS[t]
        if shutil.which(cmd):
            spawn([cmd, *args])
            return ""
        if fp in fps:
            spawn(["flatpak", "run", fp, *args])
            return ""
    return "not installed"


def screens_off(pause_media):
    pause_media()
    time.sleep(0.4)
    if shutil.which("kscreen-doctor"):
        run(["kscreen-doctor", "--dpms", "off"])
    else:  # GNOME and others: start the screensaver (blanks the screens)
        run(["busctl", "--user", "call", "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
             "org.gnome.ScreenSaver", "SetActive", "b", "true"])
    return ""


def session(op):
    kde = has_bus_name("org.kde.Shutdown")
    if op == "lock":
        run(["loginctl", "lock-session"])
    elif op == "sleep":
        run(["systemctl", "suspend"])
    elif op == "restart":
        if kde:
            run(["busctl", "--user", "call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logoutAndReboot"])
        else:
            run(["systemctl", "reboot"])
    elif op == "shutdown":
        if kde:
            run(["busctl", "--user", "call", "org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", "logoutAndShutdown"])
        else:
            run(["systemctl", "poweroff"])
    return ""


def force(op):
    """Skip the desktop's polite logout (an app asking to save can hold it up forever)."""
    if op in ("restart", "shutdown"):
        run(["systemctl", "reboot" if op == "restart" else "poweroff"])
    return ""


# ---------- restart to Windows, once ----------
# UEFI's BootNext picks the system for the next start only; the normal boot order is never touched. Writing it needs
# root: sudo when it asks nothing, otherwise the desktop's own password window (pkexec).
EFI_DIR = "/sys/firmware/efi"
SBIN = ("/usr/sbin", "/sbin", "/usr/local/sbin")  # often not in a normal user's PATH
PASSWORD_WAIT = 120
_efi = {"busy": threading.Lock(), "proc": None, "cancel": False}


def efibootmgr():
    found = shutil.which("efibootmgr")
    return found or next((p for p in (os.path.join(d, "efibootmgr") for d in SBIN) if os.access(p, os.X_OK)), None)


def windows_entry():
    """(efibootmgr's path, Windows' boot number, "") or (None, None, why not)."""
    if not os.path.isdir(EFI_DIR):
        return None, None, "This computer doesn't start with UEFI"
    tool = efibootmgr()
    if not tool:
        return None, None, "efibootmgr isn't installed"
    ok, out = run([tool])
    if not ok:
        return None, None, "Couldn't read the boot entries"
    found = re.findall(r"^Boot([0-9A-Fa-f]{4})([* ])\s*Windows", out, re.M)
    if not found:
        return None, None, "No Windows boot entry found"
    return tool, next((n for n, mark in found if mark == "*"), found[0][0]), ""


def _boot_next(tool):
    """The number set for the next start, "" when none is, None when it can't be read."""
    ok, out = run([tool])
    if not ok:
        return None
    m = re.search(r"^BootNext:\s*([0-9A-Fa-f]{4})\s*$", out, re.M)
    return m.group(1).upper() if m else ""


def _usual_start(tool):
    """The entry the computer starts with when BootNext isn't set: the first usable one in the boot order."""
    ok, out = run([tool])
    m = re.search(r"^BootOrder:\s*([0-9A-Fa-f,]+)", out, re.M) if ok else None
    usable = {n.upper() for n in re.findall(r"^Boot([0-9A-Fa-f]{4})\*", out, re.M)}
    return next((n for n in (m.group(1).upper().split(",") if m else []) if n in usable), None)


def _root_step(cmd, timeout):
    """Exit code, or None if it was canceled or took too long. cancel_password() can end it from another request."""
    if _efi["cancel"]:
        return None
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env=C_ENV, start_new_session=True)
    except OSError:
        return 127
    _efi["proc"] = p
    try:
        if _efi["cancel"]:  # canceled while it was starting
            _stop(p)
        code = p.wait(timeout)
        return None if _efi["cancel"] else code
    except subprocess.TimeoutExpired:
        _stop(p)
        return None
    finally:
        _efi["proc"] = None


def _stop(p):
    try:
        p.terminate()
        p.wait(3)
    except (OSError, subprocess.TimeoutExpired):
        pass  # already past the password and running as root: the caller reads back what it did


def _as_root(cmd):
    """Run it as root. Returns "" or a short reason."""
    if shutil.which("sudo") and _root_step(["sudo", "-n", *cmd], 10) == 0:
        return ""
    if not _efi["cancel"]:
        if not shutil.which("pkexec"):
            return "pkexec isn't installed"
        code = _root_step(["pkexec", *cmd], PASSWORD_WAIT)
        if code == 0:
            return ""
        if code is None and not _efi["cancel"]:
            return "No password entered in time"
        if code == 127:
            return "Not authorized"
        if code not in (None, 126):  # 126: the password window was closed
            return "Couldn't change the next start"
    return "Canceled"


def restart_to_windows():
    """Restarts only after BootNext is really set. "armed" in an error: the next start opens Windows all the same."""
    if not _efi["busy"].acquire(False):
        return {"error": "Already waiting for the password"}
    try:
        _efi["cancel"] = False
        tool, num, why = windows_entry()
        if why:
            return {"error": why}
        why = _as_root([tool, "-n", num])
        now = _boot_next(tool)
        armed = now == num.upper()
        if not why and _efi["cancel"]:
            why = "Canceled"
        if why or not armed:
            return {"error": why or "Couldn't change the next start", "armed": armed or (now is None and not why)}
        session("restart")
        return {"restarting": True}
    finally:
        _efi["busy"].release()


def undo_windows():
    """Back to the usual system, if Windows is still set for the next start. It sets the next start to that system
    instead of clearing BootNext: `efibootmgr -N` (version 18) fails on computers without a Boot0001 entry."""
    if not _efi["busy"].acquire(False):
        return {"error": "Already waiting for the password"}
    try:
        _efi["cancel"] = False
        tool, num, why = windows_entry()
        if why:
            return {"error": why}
        if _boot_next(tool) not in (num.upper(), None):
            return {"undone": True}
        usual = _usual_start(tool)
        if usual == num.upper():
            return {"undone": True}  # Windows is what this computer starts anyway
        why = _as_root([tool, "-n", usual]) if usual else "No other system in the boot order"
        if _boot_next(tool) in (num.upper(), None):
            return {"error": why or "Couldn't change the next start", "armed": True}
        return {"undone": True}
    finally:
        _efi["busy"].release()


def cancel_password():
    """✕ while the password window is open: close it, so a password typed later doesn't restart the computer."""
    _efi["cancel"] = True
    p = _efi["proc"]
    if p:
        _stop(p)
    return ""


def catalog():
    """For the settings page. Windows is marked when it can't work here, so it isn't offered."""
    out = {k: {"label": v[0], "icon": v[1], "hold": v[2]} for k, v in CATALOG.items()}
    if windows_entry()[2]:
        out["windows"]["available"] = False
    return out


def describe(entry, hold_overrides=None):
    """Config entry (a catalog id, or a custom {label, icon, command, hold}) -> button description.
    hold_overrides: {"lock": True, "sleep": False} replaces the built-in tap/hold choice."""
    if isinstance(entry, str):
        if entry not in CATALOG:
            return None
        label, icon, hold = CATALOG[entry]
        hold = bool((hold_overrides or {}).get(entry, hold))
        return {"id": entry, "label": label, "icon": icon, "hold": hold}
    if isinstance(entry, dict) and entry.get("command"):
        return {"id": entry.get("id") or "custom", "label": entry.get("label", "Custom"),
                "icon": entry.get("icon", "terminal"), "hold": bool(entry.get("hold"))}
    return None
