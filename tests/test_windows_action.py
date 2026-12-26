#!/usr/bin/env python3
"""The "Windows" quick action, with fake commands only: nothing here can change the boot entries or restart anything.

PATH holds nothing but a folder of fakes, set before the service's modules load, and the folders where the service
looks for efibootmgr itself point there too. Each fake writes its call to a log. tests/smoke_service.py runs this."""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="edgedeck-windows-")
BIN, LOG, NEXT = (os.path.join(TMP, x) for x in ("bin", "log", "next"))
os.mkdir(BIN)
for k in [k for k in os.environ if k.startswith(("DBUS_", "XDG_", "WAYLAND_", "DISPLAY"))]:
    del os.environ[k]
os.environ.update(PATH=BIN, HOME=TMP, XDG_RUNTIME_DIR=TMP)

sys.path.insert(0, os.path.join(ROOT, "edgedeck", "server"))
import actions  # noqa: E402
import server  # noqa: E402

assert actions.C_ENV["PATH"] == BIN
actions.SBIN = (BIN,)
actions.EFI_DIR = TMP

failures = []
LINUX = "BootCurrent: 0002\nTimeout: 1 seconds\nBootOrder: 0002,001A\nBoot0002* Fedora\tHD(1,GPT)\n"
WINDOWS = LINUX + "Boot001A* Windows Boot Manager\tHD(1,GPT)\n"


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if not ok else ""), flush=True)
    if not ok:
        failures.append(name)


def fake(name, body):
    path = os.path.join(BIN, name)
    with open(path, "w") as f:
        f.write(f'#!/bin/sh\necho "{name} $*" >> "{LOG}"\n{body}\n')
    os.chmod(path, 0o755)


def setup(entries=WINDOWS, sudo="exit 1", pkexec='exec "$@"', efi=True, tool=True):
    for f in os.listdir(BIN):
        os.remove(os.path.join(BIN, f))
    for f in (LOG, NEXT):
        if os.path.exists(f):
            os.remove(f)
    actions.EFI_DIR = TMP if efi else os.path.join(TMP, "none")
    if tool:
        with open(os.path.join(TMP, "entries"), "w") as f:
            f.write(entries)
        fake("efibootmgr", f'''case "$1" in
-n) echo "$2" > "{NEXT}" ;;
-N) echo "Boot entry 0001 does not exist" >&2; exit 17 ;;  # what efibootmgr 18 does without a Boot0001
"") if [ -s "{NEXT}" ]; then read n < "{NEXT}"; echo "BootNext: $n"; fi
    while IFS= read -r l; do printf '%s\\n' "$l"; done < "{TMP}/entries" ;;
*) exit 9 ;;
esac''')
    fake("sudo", sudo)
    fake("pkexec", pkexec)
    fake("busctl", 'case "$*" in *list*) echo \'[{"name":"org.kde.Shutdown"}]\' ;; esac')
    fake("systemctl", "")


def calls(*words):
    if not os.path.exists(LOG):
        return []
    with open(LOG) as f:
        return [l.strip() for l in f if any(w in l for w in words)]


def restarts():
    return calls("logoutAnd", "reboot", "poweroff")


def wait_for(cond, seconds=10):
    end = time.time() + seconds
    while not cond() and time.time() < end:
        time.sleep(0.05)
    return cond()


WAITING = "exec /bin/sleep 30"  # the password window, open

# finding the entry
setup()
tool = os.path.join(BIN, "efibootmgr")
check("finds the Windows entry", actions.windows_entry() == (tool, "001A", ""), actions.windows_entry())
check("Windows is offered", "available" not in actions.catalog()["windows"])
check("Windows needs a hold, and isn't a default", actions.CATALOG["windows"][2] and "windows" not in actions.DEFAULT_ACTIONS)
setup(LINUX + "Boot0003  Windows Boot Manager\tHD(2)\nBoot0004* Windows Boot Manager\tHD(1)\n")
check("an active entry goes first", actions.windows_entry()[1] == "0004")
setup(LINUX + "Boot0005* My Windows tool\nBoot12* Windows\nBoot0XYZ* Windows\n")
check("other labels and malformed numbers don't count", actions.windows_entry()[1] is None, actions.windows_entry())

# can't work here
for name, kw, word in (("no Windows entry", {"entries": LINUX}, "No Windows"), ("no efibootmgr", {"tool": False}, "efibootmgr"),
                       ("no UEFI", {"efi": False}, "UEFI")):
    setup(**kw)
    r = actions.restart_to_windows()
    check(name + ": a clear error", word in r.get("error", ""), r)
    check(name + ": no password, no restart", not calls("sudo", "pkexec") and not restarts(), calls(""))
    check(name + ": not offered, but keeps its name", actions.catalog()["windows"].get("available") is False
          and actions.describe("windows")["label"] == "Windows")

# it works
setup()
r = actions.restart_to_windows()
log = calls("")
setting, going = "efibootmgr -n 001A", "logoutAndReboot"
check("password given: restarts", r == {"restarting": True}, r)
at = [next((i for i, l in enumerate(log) if l.startswith(setting)), -1), next((i for i, l in enumerate(log) if going in l), -1)]
check("BootNext first, then the restart", 0 <= at[0] < at[1], log)
check("sudo -n first, then pkexec", calls("sudo", "pkexec") == [f"sudo -n {tool} -n 001A", f"pkexec {tool} -n 001A"], calls("sudo", "pkexec"))
check("the boot order is never touched", not calls("efibootmgr -o", " -o "), log)
setup(sudo='shift; exec "$@"')
r = actions.restart_to_windows()
check("sudo without a password: no window", r == {"restarting": True} and not calls("pkexec"), r)

# it doesn't
for name, code, word in (("password window closed", 126, "Canceled"), ("not authorized", 127, "Not authorized")):
    setup(pkexec=f"exit {code}")
    r = actions.restart_to_windows()
    check(name + ": error, no restart", r == {"error": word, "armed": False} and not restarts(), (r, restarts()))
setup(pkexec="exit 0")
r = actions.restart_to_windows()
check("said yes but BootNext isn't set: no restart", "error" in r and not restarts(), r)
actions.PASSWORD_WAIT = 0.5
setup(pkexec=WAITING)
r = actions.restart_to_windows()
check("no password in time: error, no restart", "in time" in r.get("error", "") and not restarts(), r)
setup(pkexec='"$@"; ' + WAITING)
r = actions.restart_to_windows()
check("out of time, but BootNext was set: says so, no restart", r.get("armed") is True and not restarts(), r)
actions.PASSWORD_WAIT = 120

# undo
setup()
actions.restart_to_windows()
r = actions.undo_windows()
check("undo: the next start is the usual system again", r == {"undone": True} and actions._boot_next(tool) == "0002"
      and calls("pkexec")[-1] == f"pkexec {tool} -n 0002", (r, calls("pkexec")))
n = len(calls("pkexec"))
check("nothing to undo: no password", actions.undo_windows() == {"undone": True} and len(calls("pkexec")) == n)
actions.restart_to_windows()
with open(os.path.join(TMP, "entries"), "w") as f:
    f.write(WINDOWS.replace("BootOrder: 0002", "BootOrder: 0009,0002"))
check("undo skips an entry that's gone", actions._usual_start(tool) == "0002", actions._usual_start(tool))
fake("pkexec", "exit 126")
check("undo canceled: Windows is still set", actions.undo_windows() == {"error": "Canceled", "armed": True})

# through the service, with the password window open
cfg = os.path.join(TMP, "config.json")
with open(cfg, "w") as f:
    json.dump({"actions": ["mic", "windows"]}, f)
srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
port = srv.server_address[1]
server.STATE.update(config_path=cfg, port=port, token="t")
threading.Thread(target=srv.serve_forever, daemon=True).start()


def req(path, post=False):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=b"" if post else None, headers={"X-EdgeDeck-Token": "t"})
    with urllib.request.urlopen(r, timeout=20) as resp:
        return json.loads(resp.read())


setup(pkexec=WAITING)
got = {}
t = threading.Thread(target=lambda: got.update(req("/api/action/1", True)))
t.start()
check("the password window opens", wait_for(lambda: calls("pkexec")))
slowest = 0
for path in ("/api/ping", "/api/layout", "/api/state", "/api/catalog", "/api/config") * 3:
    t0 = time.time()
    req(path)
    slowest = max(slowest, time.time() - t0)
check("the panel's other requests don't wait for it", t.is_alive() and slowest < 2, f"slowest {slowest:.2f} s")
r = req("/api/action/1", True)["out"]
check("a second press doesn't open another window", "Already" in r.get("error", "") and len(calls("pkexec")) == 1, r)
req("/api/windows/cancel", True)
t.join(10)
check("✕ closes the window and nothing restarts", got.get("out") == {"error": "Canceled", "armed": False} and not restarts(), got)
setup()
check("the button restarts to Windows", req("/api/action/1", True)["out"] == {"restarting": True} and len(restarts()) == 1)
check("undo through the service", req("/api/windows/undo", True)["out"] == {"undone": True})
req("/api/force/restart", True)
check("hold to force uses the normal forced restart", restarts()[-1] == "systemctl reboot", restarts())
srv.shutdown()
shutil.rmtree(TMP, ignore_errors=True)

print(f"\n{'All checks passed' if not failures else str(len(failures)) + ' check(s) failed'}")
sys.exit(1 if failures else 0)
