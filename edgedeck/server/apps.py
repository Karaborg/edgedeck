"""App buttons: find installed apps (.desktop files), their icons, and open / focus / close them."""
import configparser
import glob
import json
import os
import shlex
import signal
import subprocess

HOME = os.path.expanduser("~")


def data_dirs():
    dirs = [os.environ.get("XDG_DATA_HOME") or f"{HOME}/.local/share"]
    dirs += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    dirs += [f"{HOME}/.local/share/flatpak/exports/share", "/var/lib/flatpak/exports/share", "/usr/share"]
    seen, out = set(), []
    for d in dirs:
        if d and d not in seen and os.path.isdir(d):
            seen.add(d); out.append(d)
    return out


def parse_desktop(path):
    cp = configparser.RawConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
        return dict(cp["Desktop Entry"])
    except Exception:
        return None


def desktop_files():
    """{desktop id: path}, earlier data dirs win (like the desktop does)."""
    out = {}
    for d in data_dirs():
        base = os.path.join(d, "applications")
        for p in glob.glob(f"{base}/**/*.desktop", recursive=True):
            did = os.path.relpath(p, base).replace("/", "-")
            out.setdefault(did, p)
    return out


def installed_apps():
    """Apps the user could put on the panel, for the settings picker."""
    apps = []
    for did, path in desktop_files().items():
        e = parse_desktop(path)
        if not e or e.get("Type") != "Application" or e.get("NoDisplay") == "true" or e.get("Hidden") == "true" or not e.get("Exec"):
            continue
        apps.append({"desktop": did, "name": e.get("Name", did), "comment": e.get("Comment", "")})
    return sorted(apps, key=lambda a: a["name"].lower())


# ---------- icons ----------
ICON_THEMES = ["hicolor", "breeze", "breeze-dark", "Adwaita", "Papirus", "Papirus-Dark"]


def find_icon(name):
    if not name:
        return None
    if os.path.isabs(name):
        return name if os.path.isfile(name) else None
    best, best_score = None, -1
    for d in data_dirs() + [f"{HOME}/.icons"]:
        for theme in ICON_THEMES:
            for p in glob.glob(f"{d}/icons/{theme}/*/apps/{name}.*") + glob.glob(f"{d}/icons/{theme}/apps/*/{name}.*"):
                if not p.endswith((".svg", ".png")):
                    continue
                parts = p.split("/")
                i = len(parts) - 1 - parts[::-1].index("apps")
                # hicolor: <theme>/<size>/apps/x  ·  breeze: <theme>/apps/<size>/x
                size = parts[i - 1] if parts[i - 1] != theme else parts[i + 1]
                if size == "scalable":
                    score = 10000
                else:
                    try:
                        score = int(size.split("x")[0].split("@")[0])
                    except ValueError:
                        score = 1
                    if p.endswith(".svg"):
                        score += 1000  # vector icons scale nicely
                if "symbolic" in p:
                    score -= 5000
                if score > best_score:
                    best, best_score = p, score
        for p in glob.glob(f"{d}/pixmaps/{name}.*"):
            if best is None:
                best = p
    return best


# ---------- one app on the panel ----------
WRAPPERS = {"env", "sh", "bash", "nice", "ionice", "gamemoderun", "prime-run"}
FIELD_CODES = ("%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m")


class App:
    def __init__(self, entry, desktop_index):
        self.entry = entry
        did = entry.get("desktop", "")
        if did and not did.endswith(".desktop"):
            did += ".desktop"
        path = desktop_index.get(did)
        e = parse_desktop(path) if path else {}
        e = e or {}
        self.id = entry.get("id") or did[:-8] or entry.get("name", "app")
        self.name = entry.get("name") or e.get("Name") or self.id
        argv = [a for a in shlex.split(e.get("Exec", ""), posix=True) if a not in FIELD_CODES] if e.get("Exec") else []
        self.argv = entry.get("command") or argv
        self.flatpak = e.get("X-Flatpak") or self._flatpak_from_argv(self.argv)
        self.icon = find_icon(entry.get("icon") or e.get("Icon"))
        self.proc = entry.get("process") or (None if self.flatpak else self._proc_from_argv(self.argv))
        self.wm = {x.lower() for x in (did[:-8], e.get("StartupWMClass"), self.flatpak, self.proc, entry.get("window_class")) if x}
        self.close_cmd = entry.get("close_command") or self._quirk_close()

    @staticmethod
    def _flatpak_from_argv(argv):
        if argv and os.path.basename(argv[0]) == "flatpak" and "run" in argv:
            rest = [a for a in argv[argv.index("run") + 1:] if not a.startswith("-")]
            return rest[0] if rest else None
        return None

    @staticmethod
    def _proc_from_argv(argv):
        a = list(argv)
        if a and os.path.basename(a[0]).startswith("distrobox") and "--" in a:
            a = a[a.index("--") + 1:]  # app exported from a distrobox container
        while a and (os.path.basename(a[0]) in WRAPPERS or "=" in a[0].split("/")[0]):
            a = a[1:]
            while a and (a[0].startswith("-") or "=" in a[0]):
                a = a[1:]
        if not a:
            return None
        name = os.path.basename(a[0])
        # many launchers are scripts named after the real binary; real comm is max 15 chars
        return name[:15]

    def _quirk_close(self):
        if self.proc == "steam":
            return ["steam", "-shutdown"]
        if self.flatpak == "com.valvesoftware.Steam":
            return ["flatpak", "run", "com.valvesoftware.Steam", "-shutdown"]
        return None

    def public(self):
        return {"id": self.id, "name": self.name}

    # ----- state -----
    def main_pids(self, table=None):
        if not self.proc:
            return []
        table = proc_table() if table is None else table
        # skip child processes of Electron / Chromium / Firefox, and EdgeDeck's own windows
        return [pid for pid, cmd in table.get(self.proc, [])
                if "--type=" not in cmd and "-contentproc" not in cmd and "edgedeck" not in cmd.lower()]

    def running(self, flatpak_inst, table=None):
        if self.flatpak:
            return self.flatpak in flatpak_inst
        return bool(self.main_pids(table))

    # ----- actions -----
    def launch(self):
        cmd = ["flatpak", "run", self.flatpak] if self.flatpak and not self.entry.get("command") else self.argv
        if not cmd:
            return "no command"
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return "opening"

    def is_obs(self):
        return self.flatpak == "com.obsproject.Studio" or self.proc == "obs"

    def open(self, flatpak_inst):
        if self.is_obs():
            if self.running(flatpak_inst):
                return "already open"
            # OBS leaves .sentinel/run_* behind after a crash and then asks about safe mode. Clean them up.
            base = f"{HOME}/.var/app/com.obsproject.Studio/config/obs-studio" if self.flatpak else f"{HOME}/.config/obs-studio"
            for f in glob.glob(f"{base}/.sentinel/run_*"):
                try:
                    os.remove(f)
                except OSError:
                    pass
        return self.launch()

    def toggle(self):
        """Tapping a running app: to the front, or, when it's already in front, out of the way (minimized).
        KDE Plasma only (a one-off KWin script); elsewhere the same as focus()."""
        wins = [w for w in kwin_windows() if self.wm & set(w[2].lower().split()) and "EdgeDeck Panel" not in w[1]]
        if not wins:
            return self.focus()
        js = TOGGLE_JS.replace("__TOKENS__", json.dumps(sorted(self.wm)))
        if not run_kwin_once(js):
            return self.focus()
        return "toggled"

    def focus(self):
        wins = [w for w in kwin_windows() if self.wm & set(w[2].lower().split()) and "EdgeDeck Panel" not in w[1]]
        if wins:
            subprocess.run(["busctl", "--user", "call", "org.kde.KWin", "/WindowsRunner", "org.kde.krunner1",
                            "Run", "ss", wins[0][0], ""], capture_output=True, timeout=3)
            return "focused"
        if self.is_obs():
            return "no window"
        # No window (minimised to the tray, or not KDE): running it again brings most apps back
        return self.launch()

    def close(self, flatpak_inst):
        if self.close_cmd:
            subprocess.Popen(self.close_cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "closing"
        if self.flatpak:
            pids = flatpak_inst.get(self.flatpak, [])
            script = (f"kill -TERM {' '.join(pids)} 2>/dev/null; sleep 6; "
                      f"flatpak ps --columns=application | grep -qx {shlex.quote(self.flatpak)} && flatpak kill {shlex.quote(self.flatpak)}")
            subprocess.Popen(["sh", "-c", script], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "closing"
        for pid in self.main_pids():
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        return "closing"


_cmdlines = {}  # (pid, start time) -> command line: it doesn't change, so it's read once per process


def proc_table():
    """One pass over /proc: {comm: [(pid, command line)]}."""
    table, seen = {}, {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                st = f.read()
            comm = st[st.index("(") + 1:st.rindex(")")]
            key = (d, st[st.rindex(")") + 2:].split(None, 20)[19])  # field 22: when it started (a reused pid differs)
            cmd = _cmdlines.get(key)
            if cmd is None:
                with open(f"/proc/{d}/cmdline", "rb") as f:
                    cmd = f.read().replace(b"\0", b" ").decode(errors="replace")
        except (OSError, ValueError, IndexError):
            continue
        seen[key] = cmd
        table.setdefault(comm, []).append((int(d), cmd))
    _cmdlines.clear(); _cmdlines.update(seen)
    return table


def flatpak_instances():
    """{app id: [child pids]} of running Flatpak apps. Read from the files `flatpak ps` reads itself
    ($XDG_RUNTIME_DIR/.flatpak/<instance>/), which saves starting it every few seconds."""
    base = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", ".flatpak")
    if os.path.isdir(base):
        inst = {}
        for name in os.listdir(base):
            if not name.isdigit():
                continue
            try:
                with open(os.path.join(base, name, "bwrapinfo.json")) as f:
                    pid = str(int(json.load(f)["child-pid"]))
                app = ""
                with open(os.path.join(base, name, "info")) as f:
                    section = ""
                    for line in f:
                        line = line.strip()
                        if line.startswith("["):
                            section = line
                        elif section == "[Application]" and line.startswith("name="):
                            app = line[5:]
                            break
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if app and os.path.exists(f"/proc/{pid}"):  # the folder stays a while after the app quits
                inst.setdefault(app, []).append(pid)
        return inst
    try:
        out = subprocess.run(["flatpak", "ps", "--columns=application,child-pid"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return {}
    inst = {}
    for line in out.splitlines():
        p = line.split()
        if len(p) == 2 and p[1].isdigit():
            inst.setdefault(p[0], []).append(p[1])
    return inst


# In front = the top normal window on its screen (not focus: tapping the panel can take that). Then minimize
# all of the app's windows; otherwise bring its newest one forward.
TOGGLE_JS = """
const want = __TOKENS__;
const mine = (w) => {
  if (!w.normalWindow || /EdgeDeck Panel/.test(String(w.caption))) return false;
  const t = [w.resourceClass, w.resourceName, w.desktopFileName].map((x) => String(x || "").toLowerCase());
  return t.some((x) => x && want.some((k) => x === k || x.split(/[ .]/).includes(k) || x.endsWith("." + k)));
};
const order = workspace.stackingOrder;
const wins = order.filter(mine);
const shown = wins.filter((w) => !w.minimized);
const onTop = shown.some((w) => {
  const above = order.slice(order.indexOf(w) + 1).filter((o) => o.normalWindow && !o.minimized && o.output === w.output &&
    !/EdgeDeck Panel/.test(String(o.caption)) && !o.skipTaskbar);
  return above.length === 0;
});
if (onTop) { for (const w of shown) w.minimized = true; }
else if (wins.length) { const w = wins[wins.length - 1]; w.minimized = false; workspace.activeWindow = w; }
"""


def run_kwin_once(js):
    """Run a short KWin script once (KDE Plasma). False when KWin isn't there."""
    import secrets
    import tempfile
    bus = ["busctl", "--user", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
    fd, path = tempfile.mkstemp(prefix="edgedeck-kwin-", suffix=".js")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(js)
        name = f"edgedeck-once-{secrets.token_hex(4)}"
        r = subprocess.run(bus + ["loadScript", "ss", path, name], capture_output=True, timeout=3)
        if r.returncode:
            return False
        subprocess.run(bus + ["start"], capture_output=True, timeout=3)
        import time
        time.sleep(0.3)
        subprocess.run(bus + ["unloadScript", "s", name], capture_output=True, timeout=3)
        return True
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def kwin_windows():
    """Open windows via KWin's window runner (KDE Plasma only): [(id, caption, class tokens)]."""
    rows = []
    for kw in ("window", "pencere", "fenster", "fenêtre", "ventana", "finestra", "janela", "okno", "окно"):
        try:
            out = subprocess.run(["busctl", "--user", "--json=short", "call", "org.kde.KWin", "/WindowsRunner",
                                  "org.kde.krunner1", "Match", "s", kw], capture_output=True, text=True, timeout=3).stdout
            rows = json.loads(out)["data"][0]
        except Exception:
            return []  # not KDE
        if rows:
            break
    wins = []
    for r in rows:
        cls = r[2]
        try:  # the runner sometimes leaves the app id empty: ask KWin for the class
            out = subprocess.run(["busctl", "--user", "--json=short", "call", "org.kde.KWin", "/KWin", "org.kde.KWin",
                                  "getWindowInfo", "s", r[0].split("_", 1)[-1]], capture_output=True, text=True, timeout=2).stdout
            info = json.loads(out)["data"][0]
            cls = " ".join(str(info.get(k, {}).get("data", "")) for k in ("resourceClass", "desktopFile", "resourceName"))
        except Exception:
            pass
        wins.append((r[0], r[1], cls))
    return wins
