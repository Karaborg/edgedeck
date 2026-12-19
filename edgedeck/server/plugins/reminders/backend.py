"""Reminders: popups after a countdown, or at a clock time (once, or every day).
Each reminder: {id, text, kind: "timer"|"time", due (epoch s), time ("HH:MM", for kind=time),
daily (bool), done (bool)}."""
import json
import os
import time
import uuid


def _path(ctx):
    return os.path.join(ctx["data_dir"], "reminders.json")


def _load(ctx):
    try:
        return json.load(open(_path(ctx)))
    except (OSError, ValueError):
        return []


def _save(ctx, items):
    tmp = _path(ctx) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(items, f)
    os.replace(tmp, _path(ctx))


def _next_at(hhmm, after=None):
    """Next time the clock shows hh:mm (today, or tomorrow if that's past)."""
    now = after or time.time()
    lt = time.localtime(now)
    h, m = map(int, hhmm.split(":"))
    t = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, h, m, 0, 0, 0, -1))
    return t if t > now else t + 86400


def alerts(ctx):
    now = time.time()
    out = []
    for r in _load(ctx):
        if not r.get("done") and r["due"] <= now:
            when = "Countdown finished" if r["kind"] == "timer" else f"It's {r.get('time', '')}"
            out.append({"id": r["id"], "icon": "⏰", "accent": "#fdba74", "title": r["text"] or "Reminder", "text": when,
                        "actions": [{"id": "done", "label": "Done"}, {"id": "snooze", "label": "In 5 min"}]})
    return out[:1]


def _public(items):
    now = time.time()
    return sorted([dict(r, left=round(r["due"] - now)) for r in items if not r.get("done")], key=lambda r: r["due"])


def handle(action, payload, ctx):
    items = _load(ctx)
    if action == "add":
        text = str(payload.get("text", "")).strip()[:120] or "Reminder"
        if payload.get("minutes"):
            mins = max(1, min(int(payload["minutes"]), 7 * 24 * 60))
            items.append({"id": uuid.uuid4().hex[:10], "text": text, "kind": "timer", "due": time.time() + mins * 60})
        else:
            hhmm = str(payload.get("time", ""))
            if not (len(hhmm) == 5 and hhmm[2] == ":" and hhmm.replace(":", "").isdigit()):
                raise ValueError("pick a time")
            items.append({"id": uuid.uuid4().hex[:10], "text": text, "kind": "time", "time": hhmm,
                          "daily": bool(payload.get("daily")), "due": _next_at(hhmm)})
    elif action in ("delete", "alert"):
        rid = payload.get("id") or payload.get("alert")
        act = payload.get("action", "delete")
        for r in items:
            if r["id"] != rid:
                continue
            if act == "snooze":                   # In 5 min: popup again later, but off the clock list
                r["due"] = time.time() + 5 * 60
                r["snoozed"] = True
            elif r.get("daily") and act in ("done", "close"):  # every day: move to tomorrow
                r["due"] = _next_at(r["time"], time.time() + 60)
                r.pop("snoozed", None)
            else:
                r["done"] = True
        items = [r for r in items if not r.get("done")]
    elif action != "list":
        raise ValueError("unknown action")
    _save(ctx, items)
    return _public(items)
