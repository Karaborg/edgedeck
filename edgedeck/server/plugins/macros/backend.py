"""Macros: Stream Deck style buttons. Each button runs its steps in order: press a key combination, type text,
open an app or a link, run a command, a media key, one of EdgeDeck's quick actions, or wait.

Keys go through a virtual keyboard EdgeDeck makes with Linux's uinput (/dev/uinput, which your session can
use on most desktops; no extra program). It works everywhere, on Wayland too, the same as a real keyboard.
Text is typed by pasting: put on the clipboard, Ctrl+V, the clipboard put back (any language, any layout).

Your buttons live in this plugin's folder (macros.json)."""
import fcntl
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time

# ---------- a virtual keyboard (uinput) ----------
EV_SYN, EV_KEY, SYN_REPORT = 0, 1, 0
UI_SET_EVBIT, UI_SET_KEYBIT, UI_DEV_SETUP, UI_DEV_CREATE = 0x40045564, 0x40045565, 0x405C5503, 0x5501

KEYS = {
    "esc": 1, "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11, "minus": 12,
    "equal": 13, "backspace": 14, "tab": 15, "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22,
    "i": 23, "o": 24, "p": 25, "enter": 28, "ctrl": 29, "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35,
    "j": 36, "k": 37, "l": 38, "shift": 42, "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50,
    "alt": 56, "space": 57, "capslock": 58, "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64,
    "f7": 65, "f8": 66, "f9": 67, "f10": 68, "f11": 87, "f12": 88, "numlock": 69, "scrolllock": 70,
    "rctrl": 97, "print": 99, "altgr": 100, "home": 102, "up": 103, "pageup": 104, "left": 105, "right": 106,
    "end": 107, "down": 108, "pagedown": 109, "insert": 110, "delete": 111, "mute": 113, "volumedown": 114,
    "volumeup": 115, "pause": 119, "meta": 125, "menu": 127, "nextsong": 163, "playpause": 164,
    "previoussong": 165, "stopcd": 166, "micmute": 248,
    "f13": 183, "f14": 184, "f15": 185, "f16": 186, "f17": 187, "f18": 188, "f19": 189, "f20": 190,
    "f21": 191, "f22": 192, "f23": 193, "f24": 194,
}
ALIASES = {"control": "ctrl", "ctl": "ctrl", "win": "meta", "super": "meta", "cmd": "meta", "return": "enter",
           "escape": "esc", "del": "delete", "ins": "insert", "pgup": "pageup", "pgdn": "pagedown", "prtsc": "print",
           "next": "nextsong", "previous": "previoussong", "prev": "previoussong", "stop": "stopcd",
           "volup": "volumeup", "voldown": "volumedown", "-": "minus", "=": "equal"}
# Turkish Q: these letters sit on other keys than on a US keyboard
TR_Q = {"i": 40, "ı": 23, "ğ": 26, "ü": 27, "ş": 39, "ö": 51, "ç": 52}
MODS = ("ctrl", "shift", "alt", "altgr", "meta", "rctrl")
MEDIA = {"playpause": "playpause", "next": "nextsong", "previous": "previoussong", "stop": "stopcd",
         "volup": "volumeup", "voldown": "volumedown", "mute": "mute", "micmute": "micmute"}

_kb = {"fd": None, "layout": None}
_kb_lock = threading.Lock()


def _layout():
    """The first keyboard layout of the desktop (KDE Plasma), e.g. "tr"; else the system one."""
    if _kb["layout"] is None:
        _kb["layout"] = ""
        try:
            out = subprocess.run(["busctl", "--user", "call", "org.kde.keyboard", "/Layouts", "org.kde.KeyboardLayouts",
                                  "getLayoutsList"], capture_output=True, text=True, timeout=2).stdout
            m = re.search(r'a\(sss\) \d+ "([^"]*)" "([^"]*)"', out)
            if m:
                _kb["layout"] = m.group(1) + (":" + m.group(2) if m.group(2) else "")
        except (OSError, subprocess.SubprocessError):
            pass
        if not _kb["layout"]:
            try:
                out = subprocess.run(["localectl", "status"], capture_output=True, text=True, timeout=2).stdout
                m = re.search(r"X11 Layout:\s*([a-z]+)", out)
                _kb["layout"] = m.group(1) if m else "us"
            except (OSError, subprocess.SubprocessError):
                _kb["layout"] = "us"
    return _kb["layout"]


def _code(name):
    n = ALIASES.get(name, name)
    if _layout() == "tr" and n in TR_Q:
        return TR_Q[n]
    if n in KEYS:
        return KEYS[n]
    raise ValueError(f"unknown key: {name}")


def parse_combo(text):
    """"ctrl+shift+m" -> key codes, modifiers first."""
    parts = [p.strip().lower() for p in str(text or "").replace(" ", "").split("+")]
    parts = [p if p else "+" for p in parts if p or len(parts) > 1][:6]
    if not parts or parts == ["+"]:
        raise ValueError("set the keys, like ctrl+shift+m")
    return [_code(p) for p in parts]


def _keyboard():
    if _kb["fd"] is not None:
        return _kb["fd"]
    try:
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    except OSError as ex:
        raise ValueError("this computer doesn't let EdgeDeck use a virtual keyboard (/dev/uinput: %s). "
                         "Adding yourself to the input group usually fixes it." % (ex.strerror or ex))
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    for c in range(1, 256):
        fcntl.ioctl(fd, UI_SET_KEYBIT, c)
    name = b"EdgeDeck virtual keyboard"
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("<HHHH80sI", 0x06, 0x1209, 0xED0D, 1, name, 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    time.sleep(0.6)  # the desktop needs a moment to take the new keyboard
    _kb["fd"] = fd
    return fd


def _emit(fd, typ, code, value):
    os.write(fd, struct.pack("<qqHHi", 0, 0, typ, code, value))


def press(codes, hold=0.02):
    with _kb_lock:
        fd = _keyboard()
        for c in codes:
            _emit(fd, EV_KEY, c, 1)
            _emit(fd, EV_SYN, SYN_REPORT, 0)
            time.sleep(0.008)
        time.sleep(hold)
        for c in reversed(codes):
            _emit(fd, EV_KEY, c, 0)
            _emit(fd, EV_SYN, SYN_REPORT, 0)
            time.sleep(0.008)


_sens = {}


def _sensitive_ok():
    """wl-clipboard 2.2 and later can mark what it copies as sensitive."""
    if "ok" not in _sens:
        try:
            _sens["ok"] = "--sensitive" in subprocess.run(["wl-copy", "--help"], capture_output=True, text=True, timeout=2).stdout
        except (OSError, subprocess.SubprocessError):
            _sens["ok"] = False
    return _sens["ok"]


def type_text(text, terminal=False):
    """Paste it: put it on the clipboard, Ctrl+V (Ctrl+Shift+V in terminals), then put the old clipboard back."""
    if not shutil.which("wl-copy"):
        raise ValueError("typing text needs wl-clipboard (wl-copy), which isn't installed")
    try:
        old = subprocess.run(["wl-paste", "--no-newline"], capture_output=True, timeout=2).stdout if shutil.which("wl-paste") else None
    except (OSError, subprocess.SubprocessError):
        old = None
    # --sensitive: clipboard managers (KDE's Klipper and others) leave it out of their history
    subprocess.run(["wl-copy", *(["--sensitive"] if _sensitive_ok() else []), "--", text], timeout=3,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.12)
    press([KEYS["ctrl"], KEYS["shift"], KEYS["v"]] if terminal else [KEYS["ctrl"], KEYS["v"]])
    time.sleep(0.35)
    if old is not None and len(old) < 1 << 20:
        p = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p.communicate(old, timeout=3)
        except subprocess.SubprocessError:
            p.kill()


# ---------- steps ----------
STEP_TYPES = ("keys", "text", "app", "url", "cmd", "media", "action", "wait")
ACTIONS = ("mic", "output", "screenshot", "night", "lock", "playpause")


def _spawn(cmd):
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _run_action(name):
    import actions  # EdgeDeck's quick actions (the service's own module)
    if name == "mic":
        actions.mic_toggle()
    elif name == "output":
        actions.output_cycle({})
    elif name == "screenshot":
        actions.screenshot("")
    elif name == "night":
        actions.screens_off(lambda: None)
    elif name == "lock":
        actions.session("lock")
    elif name == "playpause":
        press([KEYS["playpause"]])


def _open_app(desktop):
    import apps as appmod
    path = appmod.desktop_files().get(desktop)
    if not path:
        raise ValueError("that app isn't installed any more")
    r = appmod.App({"desktop": desktop}, appmod.desktop_files()).launch()
    if r == "no command":
        raise ValueError("that app has no command to start")


def run_step(st):
    t = st.get("t")
    if t == "keys":
        press(parse_combo(st.get("keys")))
    elif t == "text":
        type_text(str(st.get("text") or ""), bool(st.get("terminal")))
    elif t == "app":
        _open_app(str(st.get("desktop") or ""))
    elif t == "url":
        u = str(st.get("url") or "")
        if not re.match(r"^https?://", u):
            raise ValueError("a link starts with http:// or https://")
        _spawn(["xdg-open", u])
    elif t == "cmd":
        _spawn(["sh", "-c", str(st.get("cmd") or "")])
    elif t == "media":
        press([KEYS[MEDIA[st.get("what")]]]) if st.get("what") in MEDIA else None
    elif t == "action":
        if st.get("what") in ACTIONS:
            _run_action(st["what"])
    elif t == "wait":
        time.sleep(max(0, min(10000, int(st.get("ms") or 0))) / 1000)


# ---------- your buttons ----------
_running = {}
_last = {"error": "", "at": 0}


def _path(ctx):
    return os.path.join(ctx["data_dir"], "macros.json")


STARTER = {"pages": [{"name": "Main", "buttons": [
    {"id": "b1", "label": "Mute mic", "icon": "i:mic", "color": "#f43f5e", "steps": [{"t": "action", "what": "mic"}]},
    {"id": "b2", "label": "Play / Pause", "icon": "i:play", "color": "#22c55e", "steps": [{"t": "media", "what": "playpause"}]},
    {"id": "b3", "label": "Next song", "icon": "i:next", "color": "#10b981", "steps": [{"t": "media", "what": "next"}]},
    {"id": "b4", "label": "Screenshot", "icon": "i:camera", "color": "#3b82f6", "steps": [{"t": "action", "what": "screenshot"}]},
    {"id": "b5", "label": "Copy", "icon": "i:copy", "color": "#8b5cf6", "steps": [{"t": "keys", "keys": "ctrl+c"}]},
    {"id": "b6", "label": "Paste", "icon": "i:clipboard", "color": "#8b5cf6", "steps": [{"t": "keys", "keys": "ctrl+v"}]},
]}]}


def load(ctx):
    try:
        with open(_path(ctx)) as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("pages"), list):
            return d
    except (OSError, ValueError):
        pass
    return json.loads(json.dumps(STARTER))


def _clean_step(s):
    if not isinstance(s, dict) or s.get("t") not in STEP_TYPES:
        raise ValueError("unknown step")
    t = s["t"]
    out = {"t": t}
    if t == "keys":
        parse_combo(s.get("keys"))
        out["keys"] = str(s["keys"])[:60]
    elif t == "text":
        out["text"] = str(s.get("text") or "")[:4000]
        out["terminal"] = bool(s.get("terminal"))
    elif t == "app":
        out["desktop"] = str(s.get("desktop") or "")[:200]
        out["name"] = str(s.get("name") or "")[:80]
    elif t == "url":
        if not re.match(r"^https?://\S+$", str(s.get("url") or "")):
            raise ValueError("a link starts with http:// or https://")
        out["url"] = str(s["url"])[:2000]
    elif t == "cmd":
        out["cmd"] = str(s.get("cmd") or "")[:2000]
        if not out["cmd"].strip():
            raise ValueError("write the command")
    elif t in ("media", "action"):
        if s.get("what") not in (MEDIA if t == "media" else ACTIONS):
            raise ValueError("pick what it does")
        out["what"] = s["what"]
    elif t == "wait":
        out["ms"] = max(0, min(10000, int(s.get("ms") or 0)))
    return out


def save(ctx, data):
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not 1 <= len(pages) <= 10:
        raise ValueError("bad pages")
    clean = []
    for p in pages:
        btns = []
        for b in (p.get("buttons") or [])[:32]:
            btns.append({"id": re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("id") or ""))[:24] or f"b{time.time_ns()}",
                         "label": str(b.get("label") or "")[:40], "icon": str(b.get("icon") or "")[:24],
                         "color": b.get("color") if re.fullmatch(r"#[0-9a-fA-F]{6}", str(b.get("color") or "")) else "#3b82f6",
                         "steps": [_clean_step(s) for s in (b.get("steps") or [])[:30]]})
        clean.append({"name": str(p.get("name") or "Page")[:30], "buttons": btns})
    os.makedirs(ctx["data_dir"], exist_ok=True)
    tmp = _path(ctx) + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"pages": clean}, f, ensure_ascii=False)
    os.replace(tmp, _path(ctx))
    return {"pages": clean}


def run(ctx, bid):
    btn = next((b for p in load(ctx)["pages"] for b in p.get("buttons") or [] if b.get("id") == bid), None)
    if not btn:
        raise ValueError("that button isn't there any more")
    if _running.get(bid):
        return {"ok": True, "busy": True}
    if any(s.get("t") == "keys" or s.get("t") == "text" or s.get("t") == "media" for s in btn["steps"]):
        with _kb_lock:
            _keyboard()  # say now if keys can't work, not halfway through

    def go():
        _running[bid] = True
        try:
            for s in btn["steps"]:
                run_step(s)
                time.sleep(0.03)
            _last.update(error="", at=time.time())
        except Exception as ex:
            _last.update(error=f"{btn['label'] or 'Button'}: {ex}", at=time.time())
        finally:
            _running[bid] = False
    threading.Thread(target=go, daemon=True).start()
    return {"ok": True}


def handle(action, payload, ctx):
    if action == "load":
        apps = []
        try:
            import apps as appmod
            apps = [{"desktop": a["desktop"], "name": a["name"]} for a in appmod.installed_apps()]
        except Exception:
            pass
        return {**load(ctx), "apps": apps, "layout": _layout(), "error": _last["error"] if time.time() - _last["at"] < 15 else ""}
    if action == "save":
        return save(ctx, payload)
    if action == "list":  # for the panel's quick actions and Settings
        return [{"id": b["id"], "label": b.get("label") or "Button", "icon": b.get("icon") or "", "color": b.get("color") or "#3b82f6",
                 "page": p.get("name") or ""} for p in load(ctx)["pages"] for b in p.get("buttons") or []]
    if action == "run":
        return run(ctx, str(payload.get("id") or ""))
    if action == "test":  # one step from the editor
        s = _clean_step(payload.get("step"))
        threading.Thread(target=lambda: _safe(run_step, s), daemon=True).start()
        return {"ok": True}
    if action == "status":
        return {"error": _last["error"] if time.time() - _last["at"] < 15 else ""}
    raise ValueError("unknown action")


def _safe(fn, *a):
    try:
        fn(*a)
    except Exception as ex:
        _last.update(error=str(ex), at=time.time())
