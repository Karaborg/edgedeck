"""Water reminder: a popup every `interval` minutes during active hours, and a glass counter."""
import os
import time

import store  # the service's own safe file saving (server/store.py)

DEFAULTS = {"interval": 120, "start": "09:00", "end": "23:00", "goal": 8, "on": True}
FRESH_GAP = 10 * 60  # no popup check for this long: the computer was off or asleep, or EdgeDeck just started
_last_check = 0      # when the panel last asked for popups (it asks every few seconds while it runs)


def _path(ctx):
    return os.path.join(ctx["data_dir"], "state.json")


def _load(ctx):
    st = store.read(_path(ctx), {}, dict)
    st.setdefault("settings", dict(DEFAULTS))
    for k, v in DEFAULTS.items():
        st["settings"].setdefault(k, v)
    st.setdefault("last", time.time())   # count from when the plugin was turned on
    today = time.strftime("%Y-%m-%d")
    if st.get("day") != today:           # new day: start counting again
        st.update(day=today, glasses=0)
    return st


def _save(ctx, st):
    store.write(_path(ctx), st)


def _active(s):
    now = time.strftime("%H:%M")
    return s["start"] <= now < s["end"] if s["start"] <= s["end"] else (now >= s["start"] or now < s["end"])


def _due(st):
    s = st["settings"]
    return s["on"] and _active(s) and time.time() - st["last"] >= s["interval"] * 60


def alerts(ctx):
    global _last_check
    now = time.time()
    fresh, _last_check = now - _last_check > FRESH_GAP, now
    with store.lock(_path(ctx)):
        st = _load(ctx)
        if fresh and _due(st):  # don't greet a fresh start with "it's been 2 hours": count from now instead
            st["last"] = now
            _save(ctx, st)
            return []
    if not _due(st):
        return []
    hours = st["settings"]["interval"] / 60
    since = f"{hours:g} hour{'s' if hours != 1 else ''}" if hours >= 1 else f"{st['settings']['interval']} minutes"
    return [{"id": "drink", "icon": "💧", "accent": "#60a5fa", "title": "Time for some water",
             "text": f"It's been {since}. Glasses today: {st['glasses']} of {st['settings']['goal']}.",
             "actions": [{"id": "drank", "label": "I drank"}, {"id": "snooze", "label": "In 15 min"}]}]


def handle(action, payload, ctx):
    with store.lock(_path(ctx)):
        return _change(action, payload, ctx)


def _change(action, payload, ctx):
    st = _load(ctx)
    s = st["settings"]
    if action == "alert":
        act = payload.get("action")
        if act == "drank":
            action = "drank"
        else:
            if act == "snooze":  # "In 15 min": ask again in 15 minutes
                st["last"] = time.time() - s["interval"] * 60 + 15 * 60
            else:  # ✕: leave me alone until the next reminder (a full interval from now)
                st["last"] = time.time()
            _save(ctx, st)
            return {"ok": True}
    if action == "drank":
        st["glasses"] += 1
        st["last"] = time.time()
    elif action == "undo":
        st["glasses"] = max(0, st["glasses"] - 1)
    elif action == "settings":
        for k in ("interval", "goal"):
            if isinstance(payload.get(k), (int, float)) and 1 <= payload[k] <= 1440:
                s[k] = int(payload[k])
        for k in ("start", "end"):
            v = str(payload.get(k, ""))
            if len(v) == 5 and v[2] == ":" and v.replace(":", "").isdigit():
                s[k] = v
        if "on" in payload:
            s["on"] = bool(payload["on"])
        st["last"] = time.time() if payload.get("restart") else st["last"]
    elif action != "status":
        raise ValueError("unknown action")
    _save(ctx, st)
    nxt = max(0, st["last"] + s["interval"] * 60 - time.time())
    return {"glasses": st["glasses"], "settings": s, "next_in": round(nxt), "active": _active(s)}
