"""Notifications: copies of your desktop notifications on the panel (a popup and a recent list).
Usually it only listens (the desktop keeps showing them as before). When no app on this computer
shows notifications at all, you can let EdgeDeck be the one that shows them.
Notifications stay in memory only; nothing is written to disk."""
import html
import os
import re
import threading
import time

import apps  # the service's own list of installed apps and their icons (server/apps.py)
import store  # the service's own safe file saving (server/store.py)

try:
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
except Exception:  # no PyGObject on this system
    Gio = GLib = None

NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
XML = """<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/><arg type="a{sv}" direction="in"/>
<arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="CloseNotification"><arg type="u" direction="in"/></method>
<method name="GetCapabilities"><arg type="as" direction="out"/></method>
<method name="GetServerInformation"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="s" direction="out"/></method>
<signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
</interface></node>"""

_lock = threading.Lock()
_items = []            # newest first
_state = {"mode": None, "error": None, "started": False, "next": 1, "conn": None, "release": None}


def _conf_path(ctx):
    return os.path.join(ctx["data_dir"], "notifications.json")


def _conf(ctx):
    c = store.read(_conf_path(ctx), {}, dict)
    return {"popups": True, "muted": [], "server": False, "popup_secs": 20, **c}


def _save_conf(ctx, c):
    store.write(_conf_path(ctx), c)


def _clean(t):
    return html.unescape(re.sub(r"<[^>]+>", "", t or "")).strip()


def _add(app, icon, summary, body, hints, replaces=0):
    desk = hints.get("desktop-entry") if isinstance(hints, dict) else None
    desk = desk if isinstance(desk, str) else None  # (an app can put anything there)
    if not app and desk:
        app = desk
    if not summary and not body:
        return 0
    with _lock:
        nid = replaces or _state["next"]
        if not replaces:
            _state["next"] += 1
        _items[:] = [x for x in _items if x["id"] != nid]
        _items.insert(0, {"id": nid, "app": app or "App", "icon": icon or "", "desktop": desk or "",
                          "summary": _clean(summary)[:200], "body": _clean(body)[:400], "t": time.time()})
        del _items[60:]
    return nid


# ---------- the icon of the app that sent it ----------
_pics = {}


def _find_pic(app, icon, desktop):
    """What the panel can draw for a sender: a desktop file with an icon ("steam.desktop"), a themed icon's
    name, or "" when there's neither. Never the path or picture an app sends."""
    files = apps.desktop_files()

    def shows(did):
        e = apps.parse_desktop(files[did]) if did in files else None
        return bool(e and apps.find_icon(e.get("Icon")))

    did = re.sub(r"\.desktop$", "", desktop) + ".desktop"
    if desktop and shows(did):
        return did
    for a in apps.installed_apps():  # many apps only send their name
        if a["name"].lower() == app.lower() and shows(a["desktop"]):
            return a["desktop"]
    return icon if re.fullmatch(r"[A-Za-z0-9._-]{1,100}", icon) and apps.find_icon(icon) else ""


def _pic(x):
    key = (x["app"], x["icon"], x["desktop"])
    if key not in _pics:
        if len(_pics) > 200:
            _pics.clear()
        try:
            _pics[key] = _find_pic(*key)
        except Exception:
            _pics[key] = ""
    return _pics[key]


# ---------- listening (another app shows them) ----------
def _monitor():
    conn = Gio.DBusConnection.new_for_address_sync(
        Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None),
        Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)

    def flt(_c, msg, incoming):
        try:
            if incoming and msg.get_member() == "Notify" and msg.get_interface() == NAME and msg.get_body() is not None:
                a = msg.get_body().unpack()
                _add(a[0], a[2], a[3], a[4], a[6])
        except Exception:
            pass
        if incoming and msg.get_message_type() == Gio.DBusMessageType.METHOD_CALL:
            return None  # not for us: GDBus would answer "no such method", and dbus-daemon hangs up on a listener that talks
        return msg  # pass the rest on (dropping it would also drop the reply to BecomeMonitor)
    conn.add_filter(flt)
    conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.Monitoring", "BecomeMonitor",
                   GLib.Variant("(asu)", ([f"type='method_call',interface='{NAME}',member='Notify'"], 0)),
                   None, Gio.DBusCallFlags.NONE, 5000, None)
    _state.update(conn=conn, mode="listening")


# ---------- showing them ourselves (nothing else does) ----------
def _serve():
    node = Gio.DBusNodeInfo.new_for_xml(XML)
    ctxm = GLib.MainContext.new()
    ready = threading.Event()

    def run():
        ctxm.push_thread_default()
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

        def on_call(conn, sender, path, iface, method, params, inv):
            if method == "Notify":
                a = params.unpack()
                inv.return_value(GLib.Variant("(u)", (_add(a[0], a[2], a[3], a[4], a[6], a[1]),)))
            elif method == "CloseNotification":
                (nid,) = params.unpack()
                with _lock:
                    _items[:] = [x for x in _items if x["id"] != nid]
                conn.emit_signal(None, PATH, NAME, "NotificationClosed", GLib.Variant("(uu)", (nid, 3)))
                inv.return_value(None)
            elif method == "GetCapabilities":
                inv.return_value(GLib.Variant("(as)", (["body"],)))
            elif method == "GetServerInformation":
                inv.return_value(GLib.Variant("(ssss)", ("EdgeDeck", "EdgeDeck", "1.0", "1.2")))
        rid = bus.register_object(PATH, node.interfaces[0], on_call, None, None)
        loop = GLib.MainLoop.new(ctxm, False)

        def acquired(*_):
            _state.update(mode="showing", conn=bus); ready.set()

        def lost(*_):
            if _state["mode"] != "showing":
                _state["error"] = "another app shows notifications now"
            _state["mode"] = None; ready.set()
        owner = Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, acquired, lost)

        def release():  # let another app show them again
            Gio.bus_unown_name(owner)
            bus.unregister_object(rid)
            loop.quit()
        _state["release"] = release
        loop.run()
    threading.Thread(target=run, daemon=True).start()
    ready.wait(5)


def _someone_shows():
    try:
        r = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "NameHasOwner",
            GLib.Variant("(s)", (NAME,)), None, Gio.DBusCallFlags.NONE, 3000, None)
        return r.unpack()[0]
    except Exception:
        return True


def start(ctx):
    if _state["started"]:
        return
    _state["started"] = True
    if Gio is None:
        _state["error"] = "this computer lacks PyGObject (python3-gobject)"
        return
    try:
        if _conf(ctx)["server"] and not _someone_shows():
            _serve()
        if _state["mode"] != "showing":
            _monitor()
            if _conf(ctx)["server"]:
                threading.Thread(target=_take_over_later, args=(ctx,), daemon=True).start()
    except Exception as ex:
        _state["error"] = f"can't read notifications ({ex.__class__.__name__})"


def _take_over_later(ctx):
    """We should show them, but the name was busy (e.g. EdgeDeck restarting): take it once it's free."""
    while _state["mode"] == "listening" and _conf(ctx)["server"]:
        time.sleep(5)
        if not _someone_shows():
            c = _state.get("conn")
            try:
                if c:
                    c.close_sync(None)
            except Exception:
                pass
            _state.update(mode=None, conn=None)
            _serve()
            if _state["mode"] != "showing":
                _monitor()
            return


def _restart(ctx):
    """Switching between listening and showing them ourselves."""
    c = _state.get("conn")
    try:
        if c and _state["mode"] == "listening":
            c.close_sync(None)
    except Exception:
        pass
    _state.update(started=False, mode=None, error=None, conn=None)
    start(ctx)


def stop(ctx):
    """Removed from the panel: no more listening, and what it had heard is gone."""
    c, release, mode = _state["conn"], _state["release"], _state["mode"]
    _state.update(started=False, mode=None, error=None, conn=None, release=None)
    try:
        if release:
            release()
        elif c and mode == "listening":
            c.close_sync(None)
    finally:
        with _lock:
            _items.clear()


# ---------- panel ----------
def overview(ctx):
    start(ctx)
    c = _conf(ctx)
    with _lock:
        items = [dict(x, ago=round(time.time() - x["t"])) for x in _items]
    for x in items:
        x["pic"] = _pic(x)
    nobody = Gio is not None and _state["mode"] == "listening" and not _someone_shows()
    return {"items": items, "mode": _state["mode"], "error": _state["error"], "settings": c, "nobody_shows": nobody}


def alerts(ctx):
    start(ctx)
    c = _conf(ctx)
    if not c["popups"]:
        return []
    now = time.time()
    with _lock:
        for x in _items:
            if x.get("seen") or now - x["t"] > c["popup_secs"]:
                continue
            if x["app"] in c["muted"]:
                continue
            return [{"id": str(x["id"]), "app_icon": _pic(x), "accent": "#a5b4fc", "title": x["summary"] or x["app"],
                     "text": (x["app"] + " · " if x["summary"] else "") + x["body"], "actions": [{"id": "ok", "label": "OK"}]}]
    return []


def handle(action, payload, ctx):
    if action == "overview":
        return overview(ctx)
    if action == "clear":
        with _lock:
            gone = [x["id"] for x in _items] if payload.get("id") is None else [int(payload["id"])]
            _items[:] = [x for x in _items if x["id"] not in gone]
        if _state["mode"] == "showing" and _state.get("conn"):
            for nid in gone:
                try:
                    _state["conn"].emit_signal(None, PATH, NAME, "NotificationClosed", GLib.Variant("(uu)", (nid, 2)))
                except Exception:
                    pass
        return overview(ctx)
    if action == "settings":
        with store.lock(_conf_path(ctx)):
            c = _conf(ctx)
            if "popups" in payload:
                c["popups"] = bool(payload["popups"])
            if "mute" in payload:
                app = str(payload["mute"])[:80]
                c["muted"] = [a for a in c["muted"] if a != app] if app in c["muted"] else c["muted"] + [app]
            restart = "server" in payload and bool(payload["server"]) != c["server"]
            if "server" in payload:
                c["server"] = bool(payload["server"])
            _save_conf(ctx, c)
        if restart:
            if not c["server"] and _state["mode"] == "showing":
                return {**overview(ctx), "restart_needed": True}
            _restart(ctx)
        return overview(ctx)
    if action == "alert":
        with _lock:
            for x in _items:
                if str(x["id"]) == str(payload.get("alert")):
                    x["seen"] = True
        return {}
    raise ValueError("unknown action")
