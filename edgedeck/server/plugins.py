"""Plugins: tiles on the Apps page of the middle panel.

A plugin is a folder in plugins/. All of them come with EdgeDeck (they are small, and one you haven't added is never
loaded), but the panel only has the ones you add in Settings. A plugin's folder has:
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
import queue
import re
import shutil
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

# On for everyone until 0.24, before plugins were added one by one: settings from then keep them (see carry_over)
ON_BEFORE_ADDING = ("audio", "aws", "calendar", "claude", "dnsleak", "finance", "leagues", "notifications",
                    "obs", "pihole", "reminders", "servers", "speedtest", "steam", "water")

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
                    "category": m.get("category") or "Other",
                    "default_on": bool(m.get("default_on")),  # there from the first start
                    "on_remove": m.get("on_remove"),  # what else removing it does, for the question before it
                    # optional: use the real app's icon from the system (e.g. "com.obsproject.Studio.desktop"),
                    # with "icon" as the fallback when that app isn't installed
                    "icon_desktop": m.get("icon_desktop")})
    return out


def enabled(cfg):
    """The plugins you added (or that are there from the first start and you never removed)."""
    chosen = cfg.get("plugins") if isinstance(cfg.get("plugins"), dict) else {}
    mine = lambda m: chosen[m["id"]] if isinstance(chosen.get(m["id"]), dict) else {}
    return [m for m in manifests() if mine(m).get("enabled", m["default_on"])]


def carry_over(user):
    """Settings saved before plugins were added one by one: the ones that were on by default stay."""
    plugs = user.get("plugins") if isinstance(user.get("plugins"), dict) else {}
    plugs = {k: v for k, v in plugs.items() if isinstance(v, dict)}
    for pid in ON_BEFORE_ADDING:
        plugs[pid] = {"enabled": True, **plugs.get(pid, {})}
    return {**user, "plugins": plugs, "plugins_added": True}


def suggested():
    """Plugins for apps this computer has: "goes_with" in plugin.json lists desktop files, or "cmd:<program>"."""
    import apps
    have, out = apps.desktop_files(), []
    for m in manifests():
        try:
            with open(os.path.join(ROOT, m["id"], "plugin.json")) as f:
                goes = json.load(f).get("goes_with") or []
        except (OSError, ValueError):
            continue
        if any(shutil.which(g[4:]) if g.startswith("cmd:") else g in have for g in goes):
            out.append(m["id"])
    return out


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


# ---------- adding and removing while EdgeDeck runs ----------
_jobs, _worker = queue.Queue(), []


def _work():
    while True:
        job, done = _jobs.get()
        try:
            job()
        except Exception as ex:
            print("plugin add/remove:", ex, flush=True)
        done.set()


def _in_turn(job):
    """One after the other, so adding a plugin again waits until removing it is finished."""
    with _lock:
        if not _worker:
            _worker.append(threading.Thread(target=_work, name="plugins", daemon=True))
            _worker[0].start()
    done = threading.Event()
    _jobs.put((job, done))
    return done


def ready(pid, seconds=15):
    """Wait until a plugin that was just added has started; raises when its code doesn't load."""
    if not _in_turn(lambda: None).wait(seconds):
        raise TimeoutError("it's taking long to start")
    backend(pid)


def _folder(pid, data_root):
    if not ID.match(pid or ""):
        raise ValueError("no such plugin")
    return os.path.join(data_root, "plugins", pid)


def _tell(pid, hook, data_root):
    """start(ctx) or stop(ctx) in a plugin's backend, if it has one."""
    mod, folder = backend(pid), _folder(pid, data_root)
    if mod and hasattr(mod, hook):
        _private(folder)
        getattr(mod, hook)({"data_dir": folder, "settings": {}})


def changed(before, after, data_root):
    """The plugins that are on changed: end the removed ones' background work, begin the new ones'."""
    for pid in before - after:
        _in_turn(lambda pid=pid: _tell(pid, "stop", data_root))
    for pid in after - before:
        _in_turn(lambda pid=pid: _tell(pid, "start", data_root))


def has_data(pid, data_root):
    try:
        return any(not f.endswith(".lock") for f in os.listdir(_folder(pid, data_root)))
    except OSError:
        return False


def forget(pid, data_root):
    """Delete what a removed plugin saved. Returns an event that's set when it's done (has_data tells how it went).
    It stops first, also when it was removed long ago: Claude Code's settings may still point at a file in here,
    and if that can't be undone the file has to stay."""
    folder = _folder(pid, data_root)

    def job():
        _tell(pid, "stop", data_root)
        with _lock:
            _backends.pop(pid, None)  # what it remembers in memory goes too
            _made_private.discard(folder)
        if os.path.islink(folder):
            os.remove(folder)
        elif os.path.isdir(folder):
            shutil.rmtree(folder)
    return _in_turn(job)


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
