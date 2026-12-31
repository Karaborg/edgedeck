"""Claude Code: your sessions, usage limits and permission requests on the panel.
Connect adds EdgeDeck's hook to ~/.claude/settings.json (after a backup); Disconnect removes it.
A permission request is only ever answered by a tap on the panel; otherwise Claude Code asks as usual."""
import json
import os
import secrets
import shutil
import threading
import time

import store  # the service's own safe file saving (server/store.py)

SETTINGS = os.environ.get("EDGEDECK_CLAUDE_SETTINGS") or os.path.expanduser("~/.claude/settings.json")  # override: tests only
EVENTS = ("SessionStart", "UserPromptSubmit", "Stop", "Notification", "SessionEnd")
MARK = "edgedeck"  # our hook commands contain the plugin folder path, which contains this
_lock = threading.Lock()
_sessions, _pending, _usage = {}, {}, {}
_loaded = False


# ---------- files ----------
def _conf_path(ctx):
    return os.path.join(ctx["data_dir"], "claude.json")


def _conf(ctx):
    c = store.read(_conf_path(ctx), {}, dict)
    return {"wait": 30, "popup_waiting": True, "popup_done": False, **c}


def _save_conf(ctx, c):
    store.write(_conf_path(ctx), c)


def _load_state(ctx):
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        with open(os.path.join(ctx["data_dir"], "sessions.json")) as f:
            d = json.load(f)
        _sessions.update(d.get("sessions", d) if isinstance(d, dict) else {})
        _usage.update(d.get("usage") or {} if "sessions" in d else {})
    except (OSError, ValueError, AttributeError):
        pass


def _save_state(ctx):
    cut = time.time() - 3 * 86400
    keep = {k: v for k, v in _sessions.items() if v.get("updated", 0) > cut}
    _sessions.clear(); _sessions.update(keep)
    path = os.path.join(ctx["data_dir"], "sessions.json")
    store.write(path, {"sessions": _sessions, "usage": _usage}, sync=False)  # written on every event


def _read_settings():
    try:
        with open(SETTINGS) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def _write_settings(s):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    tmp = SETTINGS + ".edgedeck-tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, SETTINGS)


def _ours(cmd):
    return isinstance(cmd, str) and MARK in cmd and "hook.py" in cmd


def _strip(s):
    """Settings without any EdgeDeck hook (and with the user's own status line back)."""
    hooks = s.get("hooks") or {}
    for ev in list(hooks):
        groups = []
        for g in hooks[ev] if isinstance(hooks[ev], list) else []:
            hs = [h for h in g.get("hooks", []) if not _ours(h.get("command"))]
            if hs:
                groups.append({**g, "hooks": hs})
        if groups:
            hooks[ev] = groups
        else:
            del hooks[ev]
    if "hooks" in s:
        if hooks:
            s["hooks"] = hooks
        else:
            del s["hooks"]
    return s


def connected():
    s = _read_settings()
    return any(_ours(h.get("command")) for gs in (s.get("hooks") or {}).values() if isinstance(gs, list)
               for g in gs for h in g.get("hooks", []))


def connect(ctx, usage):
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook.py")
    dst = os.path.join(ctx["data_dir"], "hook.py")
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o700)
    s = _read_settings()
    if os.path.exists(SETTINGS):
        shutil.copyfile(SETTINGS, SETTINGS + ".edgedeck-backup")
    s = _strip(s)
    cmd = f'python3 "{dst}"'
    hooks = s.setdefault("hooks", {})
    for ev in EVENTS:
        hooks.setdefault(ev, []).append({"hooks": [{"type": "command", "command": cmd, "async": True, "timeout": 10}]})
    wait = _conf(ctx)["wait"]
    hooks.setdefault("PermissionRequest", []).append({"hooks": [{"type": "command", "command": cmd, "timeout": int(wait) + 10}]})
    own = os.path.join(ctx["data_dir"], "statusline-own.json")
    sl = s.get("statusLine")
    if usage and not (isinstance(sl, dict) and _ours(sl.get("command"))):
        with open(own, "w") as f:  # keep the user's own status line: ours runs it and shows its output
            json.dump({"command": sl.get("command") if isinstance(sl, dict) and sl.get("type") == "command" else None,
                       "original": sl}, f)
        s["statusLine"] = {"type": "command", "command": f'python3 "{dst}" --statusline'}
    _write_settings(s)


def disconnect(ctx):
    s = _strip(_read_settings())
    sl = s.get("statusLine")
    if isinstance(sl, dict) and _ours(sl.get("command")):
        try:
            with open(os.path.join(ctx["data_dir"], "statusline-own.json")) as f:
                orig = json.load(f).get("original")
        except (OSError, ValueError):
            orig = None
        if orig:
            s["statusLine"] = orig
        else:
            del s["statusLine"]
    _write_settings(s)


def stop(ctx):
    """Removed from the panel: Claude Code's settings go back to how they were, so nothing points at our files."""
    s = _read_settings()
    sl = s.get("statusLine")
    if connected() or (isinstance(sl, dict) and _ours(sl.get("command"))):
        disconnect(ctx)


# ---------- events from the hook ----------
def _short(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _what(tool, inp):
    inp = inp if isinstance(inp, dict) else {}
    for k in ("command", "file_path", "url", "pattern", "path", "query", "description", "prompt"):
        if inp.get(k):
            return _short(inp[k], 220)
    return _short(json.dumps(inp, ensure_ascii=False), 220) if inp else ""


def hook(ctx, d):
    _load_state(ctx)
    ev, sid = d.get("hook_event_name") or d.get("event"), str(d.get("session_id") or "")
    now = time.time()
    with _lock:
        if ev == "PermissionPoll":
            p = _pending.get(str(d.get("id")))
            if not p:
                return {"decision": None}
            if d.get("gave_up"):
                p["state"] = "asked_on_computer"
                return {}
            p["seen"] = now
            return {"decision": p.get("decision")}
        if ev == "Usage":
            if isinstance(d.get("rate_limits"), dict):
                _usage.update(rate_limits=d["rate_limits"], t=now)
            if d.get("model"):
                _usage["model"] = d["model"]
            _save_state(ctx)
            return {}
        s = _sessions.setdefault(sid, {"started": now, "state": "idle"})
        s["updated"] = now
        if d.get("cwd"):
            s["cwd"] = d["cwd"]; s["project"] = os.path.basename(d["cwd"].rstrip("/")) or d["cwd"]
        if d.get("session_title"):
            s["title"] = _short(d["session_title"], 80)
        if ev == "SessionStart":
            s["state"] = "idle"
        elif ev == "UserPromptSubmit":
            s["state"] = "working"; s["prompt"] = _short(d.get("prompt"), 140); s.pop("done_seen", None)
        elif ev == "Stop":
            s["state"] = "done"; s["reply"] = _short(d.get("last_assistant_message"), 200); s["done_at"] = now
        elif ev == "Notification":
            nt = d.get("notification_type")
            if nt in ("idle_prompt", "permission_prompt", "elicitation_dialog", "agent_needs_input"):
                s["state"] = "waiting"; s["waiting_at"] = now; s["note"] = _short(d.get("message"), 160); s.pop("waiting_seen", None)
        elif ev == "SessionEnd":
            s["state"] = "ended"
        elif ev == "PermissionRequest":
            rid = secrets.token_hex(6)
            wait = _conf(ctx)["wait"]
            _pending[rid] = {"id": rid, "session": sid, "tool": d.get("tool_name", ""), "what": _what(d.get("tool_name"), d.get("tool_input")),
                             "t": now, "seen": now, "decision": None, "state": "asking", "wait": wait}
            s["state"] = "permission"
            for k, p in list(_pending.items()):  # forget old ones
                if now - p["t"] > 900:
                    del _pending[k]
            _save_state(ctx)
            return {"id": rid, "wait": wait}
        _save_state(ctx)
    return {}


def _live(p):
    return p["state"] == "asking" and p.get("decision") is None and time.time() - p["seen"] < 6


def decide(rid, decision):
    with _lock:
        p = _pending.get(str(rid))
        if not p or not _live(p):
            raise ValueError("that request is already answered (or Claude Code stopped waiting)")
        if decision not in ("allow", "deny"):
            raise ValueError("bad answer")
        p["decision"] = decision; p["state"] = decision
        s = _sessions.get(p["session"])
        if s:
            s["state"] = "working"


# ---------- panel ----------
def overview(ctx):
    _load_state(ctx)
    now = time.time()
    with _lock:
        pend = [p for p in _pending.values() if _live(p)]
        sess = []
        for sid, s in sorted(_sessions.items(), key=lambda kv: -kv[1].get("updated", 0)):
            st = s.get("state")
            perm = next((p for p in pend if p["session"] == sid), None)
            if st == "permission" and not perm:
                st = "working"  # answered on the computer
            if st in ("working", "permission") and now - s.get("updated", 0) > 1800:
                st = "idle"  # a session that went quiet (closed without telling us)
            sess.append({**s, "id": sid, "state": st, "ago": round(now - s.get("updated", now)),
                         "permission": perm})
        rl = _usage.get("rate_limits") or {}
        usage = {k: rl[k] for k in ("five_hour", "seven_day") if isinstance(rl.get(k), dict) and (rl[k].get("resets_at") or 0) > now}
    c = _conf(ctx)
    sl = _read_settings().get("statusLine")
    return {"connected": connected(), "sessions": sess[:12], "usage": usage, "usage_age": round(now - _usage["t"]) if _usage.get("t") else None,
            "model": _usage.get("model"), "usage_on": isinstance(sl, dict) and _ours(sl.get("command")), "settings": c}


def alerts(ctx):
    out, now = [], time.time()
    c = _conf(ctx)
    with _lock:
        for p in _pending.values():
            if _live(p) and not p.get("closed"):
                s = _sessions.get(p["session"], {})
                out.append({"id": "perm:" + p["id"], "accent": "#f0886a",
                            "title": f"Claude wants to use {p['tool']}" + (f" in {s['project']}" if s.get("project") else ""),
                            "text": p["what"], "actions": [{"id": "deny", "label": "Deny"}, {"id": "allow", "label": "Allow"}]})
        for sid, s in _sessions.items():
            if c["popup_waiting"] and s.get("state") == "waiting" and not s.get("waiting_seen") and now - s.get("waiting_at", 0) < 600:
                out.append({"id": "wait:" + sid, "accent": "#f0886a", "title": f"Claude is waiting for you in {s.get('project', 'a session')}",
                            "text": s.get("note") or "", "actions": [{"id": "ok", "label": "OK"}]})
            if c["popup_done"] and s.get("state") == "done" and not s.get("done_seen") and now - s.get("done_at", 0) < 600:
                out.append({"id": "done:" + sid, "accent": "#4ade80", "title": f"Claude finished in {s.get('project', 'a session')}",
                            "text": s.get("reply") or "", "actions": [{"id": "ok", "label": "OK"}]})
    return out[:1]


def handle(action, payload, ctx):
    if action == "hook":
        return hook(ctx, payload)
    if action == "overview":
        return overview(ctx)
    if action == "decide":
        decide(payload.get("id"), payload.get("decision"))
        return overview(ctx)
    if action == "connect":
        connect(ctx, bool(payload.get("usage", True)))
        return overview(ctx)
    if action == "disconnect":
        disconnect(ctx)
        return overview(ctx)
    if action == "settings":
        with store.lock(_conf_path(ctx)):
            c = _conf(ctx)
            if payload.get("wait") in (0, 15, 30, 60, 120):
                c["wait"] = payload["wait"]
            for k in ("popup_waiting", "popup_done"):
                if k in payload:
                    c[k] = bool(payload[k])
            _save_conf(ctx, c)
        if connected() and "wait" in payload:  # the hook's own time limit follows the waiting time
            connect(ctx, overview(ctx)["usage_on"])
        return overview(ctx)
    if action == "forget":
        with _lock:
            _sessions.pop(str(payload.get("id")), None)
            _save_state(ctx)
        return overview(ctx)
    if action == "alert":
        kind, _, key = str(payload.get("alert", "")).partition(":")
        act = payload.get("action")
        with _lock:
            if kind == "wait" and key in _sessions:
                _sessions[key]["waiting_seen"] = True
            elif kind == "done" and key in _sessions:
                _sessions[key]["done_seen"] = True
            elif kind == "perm" and key in _pending:
                if act not in ("allow", "deny"):
                    _pending[key]["closed"] = True  # closed with ✕: answer on the computer
        if kind == "perm" and act in ("allow", "deny"):
            decide(key, act)
        return {}
    raise ValueError("unknown action")
