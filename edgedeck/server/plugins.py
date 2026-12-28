"""Plugins: tiles on the Apps page of the middle panel.

A plugin is a folder in plugins/ (built in) with:
  plugin.json   {"id", "name", "description", "version", "icon": "icon.svg", "permissions": ["network", ...]}
  index.html    its screen. It runs in a sandboxed frame: it can't see EdgeDeck's token or pages,
                and talks to EdgeDeck only through window.edgedeck.call() (see web/plugin-sdk.js).
  backend.py    optional, runs in the host service: handle(action, payload, ctx) -> JSON-able dict

The panel relays a plugin's calls to POST /api/plugin/<id>/<action>, and it decides <id> from
which frame sent the message, so one plugin can't call another plugin's backend.
"""
import importlib.util
import json
import os
import re
import threading

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
PERMISSIONS = {
    "network": "Uses the internet",
    "apps": "Starts and controls apps on this computer",
    "accounts": "Signs in to an online account you choose",
    "hooks": "Receives events from other programs on this computer",
    "notifications": "Reads the notifications apps show on your desktop",
    "hardware": "Changes the lighting or fan speeds of devices in this computer",
    "keyboard": "Presses keys and types text on this computer, as a keyboard would",
    "commands": "Runs commands you set up on this computer",
}

_backends, _lock = {}, threading.Lock()


def manifests():
    out = []
    for d in sorted(os.listdir(ROOT)) if os.path.isdir(ROOT) else []:
        try:
            with open(os.path.join(ROOT, d, "plugin.json")) as f:
                m = json.load(f)
        except (OSError, ValueError):
            continue
        if m.get("id") != d or not ID.match(d):
            continue
        out.append({"id": d, "name": m.get("name", d), "description": m.get("description", ""),
                    "version": m.get("version", ""), "icon": m.get("icon"),
                    "permissions": [{"id": p, "text": PERMISSIONS.get(p, p)} for p in m.get("permissions", [])],
                    "default_on": bool(m.get("default_on")),
                    # optional: use the real app's icon from the system (e.g. "com.obsproject.Studio.desktop"),
                    # with "icon" as the fallback when that app isn't installed
                    "icon_desktop": m.get("icon_desktop")})
    return out


def enabled(cfg):
    """Plugins switched on in the config (or on by default and never switched off)."""
    chosen = cfg.get("plugins") or {}
    return [m for m in manifests() if chosen.get(m["id"], {}).get("enabled", m["default_on"])]


def file_path(pid, rel):
    """A plugin's own file, never outside its folder."""
    if not ID.match(pid or ""):
        return None
    base = os.path.realpath(os.path.join(ROOT, pid))
    p = os.path.realpath(os.path.join(base, rel or "index.html"))
    return p if p.startswith(base + os.sep) and os.path.isfile(p) else None


def backend(pid):
    with _lock:
        if pid in _backends:
            return _backends[pid]
        path = file_path(pid, "backend.py")
        mod = None
        if path:
            spec = importlib.util.spec_from_file_location(f"edgedeck_plugin_{pid.replace('-', '_')}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        _backends[pid] = mod
        return mod


_made_private = set()


def _private(folder):
    """A plugin's own folder, readable by you only: what's inside (notification history, your macros, reminders)
    is yours, whatever each file's own permissions say."""
    if folder in _made_private:
        return
    _made_private.add(folder)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for d in (folder, os.path.dirname(folder)):
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass


def call(pid, action, payload, cfg, data_root):
    if not any(m["id"] == pid for m in enabled(cfg)):
        raise PermissionError("this plugin is turned off")
    mod = backend(pid)
    if not mod or not hasattr(mod, "handle"):
        raise LookupError("this plugin has no backend")
    data_dir = os.path.join(data_root, "plugins", pid)  # the plugin's own folder for saved data
    _private(data_dir)
    ctx = {"data_dir": data_dir, "settings": (cfg.get("plugins") or {}).get(pid, {})}
    return mod.handle(action, payload if isinstance(payload, dict) else {}, ctx)


def allows(pid, perm):
    return any(m["id"] == pid and any(p["id"] == perm for p in m["permissions"]) for m in manifests())


def start_all(cfg, data_root, hook="start"):
    """Backends that keep working in the background (start(ctx)) begin when the service starts."""
    for m in enabled(cfg):
        mod = backend(m["id"])
        if mod and hasattr(mod, hook):
            data_dir = os.path.join(data_root, "plugins", m["id"])
            _private(data_dir)
            try:
                getattr(mod, hook)({"data_dir": data_dir, "settings": (cfg.get("plugins") or {}).get(m["id"], {})})
            except Exception as ex:
                print(f"plugin {m['id']} {hook}:", ex, flush=True)


def resume_all(cfg, data_root):
    """The computer woke up: backends that hold a device open (resume(ctx)) set it up again."""
    start_all(cfg, data_root, "resume")


def alerts(cfg, data_root):
    """Popups plugins want on the panel now, even when their screen isn't open.
    A backend opts in with alerts(ctx) -> [{"id", "title", "text", "icon", "accent", "actions": [{"id", "label"}]}].
    Pressing a button calls handle("alert", {"alert": id, "action": action_id}, ctx)."""
    out = []
    for m in enabled(cfg):
        mod = backend(m["id"])
        if not mod or not hasattr(mod, "alerts"):
            continue
        data_dir = os.path.join(data_root, "plugins", m["id"])
        _private(data_dir)
        try:
            for a in mod.alerts({"data_dir": data_dir, "settings": (cfg.get("plugins") or {}).get(m["id"], {})}) or []:
                out.append({**a, "plugin": m["id"], "plugin_name": m["name"]})
        except Exception as ex:
            print(f"plugin {m['id']} alerts:", ex, flush=True)
    return out
