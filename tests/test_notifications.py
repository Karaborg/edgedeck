#!/usr/bin/env python3
"""Which icon a desktop notification gets on the panel: the sending app's own, or none (the panel draws a bell).

No network, no desktop, temporary folders only. Run from the repository root: python3 tests/test_notifications.py"""
import importlib.util
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
sys.path.insert(0, SERVER)
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


tmp = tempfile.mkdtemp(prefix="edgedeck-notify-")
os.environ["XDG_DATA_HOME"] = tmp
os.makedirs(os.path.join(tmp, "applications"))
os.makedirs(os.path.join(tmp, "icons", "hicolor", "scalable", "apps"))
for did, name, icon in (("org.edgedeck.TestChat", "EdgeDeck Test Chat", "org.edgedeck.TestChat"), ("edgedeck-test-bare", "EdgeDeck Test Bare", "edgedeck-test-no-icon")):
    with open(os.path.join(tmp, "applications", did + ".desktop"), "w") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec=true\nIcon={icon}\n")
for icon in ("org.edgedeck.TestChat", "edgedeck-test-themed"):
    with open(os.path.join(tmp, "icons", "hicolor", "scalable", "apps", icon + ".svg"), "w") as f:
        f.write("<svg xmlns='http://www.w3.org/2000/svg'/>")

spec = importlib.util.spec_from_file_location("t_notifications", os.path.join(SERVER, "plugins", "notifications", "backend.py"))
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)


def pic(app="", icon="", hints=None):
    n._items.clear()
    n._add(app, icon, "Hello", "", hints or {})
    return n._pic(n._items[0])


CHAT = "org.edgedeck.TestChat.desktop"
check("by its desktop file", pic("Chat", "", {"desktop-entry": "org.edgedeck.TestChat"}) == CHAT)
check("... also with .desktop at the end", pic("Chat", "", {"desktop-entry": CHAT}) == CHAT)
check("by its name", pic("edgedeck test chat") == CHAT)
check("its name goes before a general icon", pic("EdgeDeck Test Chat", "edgedeck-test-themed") == CHAT)
check("an icon from the theme", pic("notify-send", "edgedeck-test-themed") == "edgedeck-test-themed")
check("an app without an icon gets the bell", pic("EdgeDeck Test Bare", "", {"desktop-entry": "edgedeck-test-bare"}) == "")
check("an unknown app gets the bell", pic("Nobody") == "")
check("a path is never used", pic("x", "/etc/passwd") == "" and pic("x", "file:///etc/passwd") == "" and pic("x", "../../etc/passwd") == "")
check("nor a pattern", pic("x", "edgedeck-test-*") == "" and pic("x", "", {"desktop-entry": "../applications/*"}) == "")
check("a strange desktop-entry does no harm", pic("x", "", {"desktop-entry": ["a"]}) == "" and pic("x", "", {"desktop-entry": 3}) == "")
n._items.clear()
n._add("EdgeDeck Test Chat", "", "Hello", "", {})
n.start, n._conf = lambda ctx: None, lambda ctx: {"popups": True, "muted": [], "server": False, "popup_secs": 20}
check("the popup carries it", n.alerts({})[0].get("app_icon") == CHAT)
sys.exit(1 if failures else 0)
