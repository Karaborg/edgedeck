"""Reminders: popups after a countdown, or at a clock time: once, or every day, week, month or year.
Each reminder: {id, text, kind: "timer"|"time", due (epoch s), time ("HH:MM", for kind=time),
repeat (""|"daily"|"weekly"|"monthly"|"yearly"), date ("YYYY-MM-DD", the first day; for kind=time),
early (minutes before to warn, 0 = no warning), early_for (the due time the warning was already shown for), done (bool)}.
Older files may have daily: true instead of repeat: "daily"."""
import calendar
import datetime
import os
import time
import uuid

import store  # the service's own safe file saving (server/store.py)

REPEATS = ("", "daily", "weekly", "monthly", "yearly")
MAX_EARLY = 7 * 24 * 60  # a week, in minutes


def _path(ctx):
    return os.path.join(ctx["data_dir"], "reminders.json")


def _load(ctx):
    return store.read(_path(ctx), [], list)


def _save(ctx, items):
    store.write(_path(ctx), items)


def _at(day, hhmm):
    """Epoch seconds of a local date at hh:mm (daylight saving handled by mktime)."""
    h, m = map(int, hhmm.split(":"))
    return time.mktime((day.year, day.month, day.day, h, m, 0, 0, 0, -1))


def _clamp(y, mo, d):
    """y-mo-d, or the month's last day when it has no day d (31 -> 30, 29 Feb -> 28 Feb)."""
    return datetime.date(y, mo, min(d, calendar.monthrange(y, mo)[1]))


def _repeat(r):
    return r.get("repeat") or ("daily" if r.get("daily") else "")


def _next(r, after):
    """The first time after `after` this reminder is due: its start date at its time, then every day/week/month/year.
    Without a start date (and for older reminders) it starts at the next time the clock shows its time."""
    hhmm, rep = r["time"], _repeat(r)
    today = datetime.date.fromtimestamp(after)
    try:
        start = datetime.date.fromisoformat(r["date"]) if r.get("date") else None
    except ValueError:
        start = None
    if start is None:  # the next time the clock shows hh:mm
        start = today if _at(today, hhmm) > after else today + datetime.timedelta(days=1)
        if rep in ("", "daily"):
            return _at(start, hhmm)
    if _at(start, hhmm) > after or rep == "":
        return _at(start, hhmm)
    if rep == "daily":
        d = max(start, today)
        return _at(d, hhmm) if _at(d, hhmm) > after else _at(d + datetime.timedelta(days=1), hhmm)
    if rep == "weekly":
        d = start + datetime.timedelta(days=(max(0, (today - start).days) // 7) * 7)
        while _at(d, hhmm) <= after:
            d += datetime.timedelta(days=7)
        return _at(d, hhmm)
    if rep == "monthly":
        y, mo = today.year, today.month
        while True:
            d = _clamp(y, mo, start.day)
            if d >= start and _at(d, hhmm) > after:
                return _at(d, hhmm)
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    y = today.year  # yearly
    while True:
        d = _clamp(y, start.month, start.day)
        if d >= start and _at(d, hhmm) > after:
            return _at(d, hhmm)
        y += 1


def _in(secs):
    m = max(1, round(secs / 60))
    if m < 60:
        return f"{m} min"
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if m else f"{h} h"


def _early_due(r, now):
    """True while this reminder's warning should show: inside the warning window, not shown yet for this time."""
    early = r.get("early") or 0
    return bool(early) and r.get("early_for") != r["due"] and r["due"] - early * 60 <= now < r["due"] - 30


def alerts(ctx):
    now = time.time()
    due, early = [], []
    for r in _load(ctx):
        if r.get("done"):
            continue
        if r["due"] <= now:
            when = "Countdown finished" if r["kind"] == "timer" else f"It's {r.get('time', '')}"
            due.append({"id": r["id"], "icon": "⏰", "accent": "#fdba74", "title": r["text"] or "Reminder", "text": when,
                        "actions": [{"id": "done", "label": "Done"}, {"id": "snooze", "label": "In 5 min"}]})
        elif _early_due(r, now):
            at = time.strftime("%H:%M", time.localtime(r["due"]))
            early.append({"id": r["id"] + ":early", "icon": "⏳", "accent": "#fdba74", "title": r["text"] or "Reminder",
                          "text": f"In {_in(r['due'] - now)} · at {at}", "actions": [{"id": "ok", "label": "OK"}]})
    return (due + early)[:1]  # a reminder that's due goes before a warning


def _public(items):
    now = time.time()
    return sorted([dict(r, left=round(r["due"] - now), repeat=_repeat(r) if r["kind"] == "time" else "")
                   for r in items if not r.get("done")], key=lambda r: r["due"])


def handle(action, payload, ctx):
    if action == "list":  # only reads: the panel asks often, and must not write back what was just deleted
        return _public(_load(ctx))
    with store.lock(_path(ctx)):
        return _change(action, payload, ctx)


def _change(action, payload, ctx):
    items = _load(ctx)
    if action == "add":
        text = str(payload.get("text", "")).strip()[:120] or "Reminder"
        try:
            early = max(0, min(int(payload.get("early") or 0), MAX_EARLY))
        except (TypeError, ValueError):
            raise ValueError("warn me: pick how many minutes before")
        if payload.get("minutes"):
            mins = max(1, min(int(payload["minutes"]), 7 * 24 * 60))
            items.append({"id": uuid.uuid4().hex[:10], "text": text, "kind": "timer", "due": time.time() + mins * 60,
                          "early": early if early < mins else 0})
        else:
            hhmm = str(payload.get("time", ""))
            if not (len(hhmm) == 5 and hhmm[2] == ":" and hhmm.replace(":", "").isdigit()
                    and int(hhmm[:2]) < 24 and int(hhmm[3:]) < 60):
                raise ValueError("pick a time")
            rep = payload.get("repeat", "daily" if payload.get("daily") else "")
            if rep not in REPEATS:
                raise ValueError("unknown repeat")
            date = str(payload.get("date") or "")
            if date:
                try:
                    datetime.date.fromisoformat(date)
                except ValueError:
                    raise ValueError("pick a date")
            r = {"id": uuid.uuid4().hex[:10], "text": text, "kind": "time", "time": hhmm, "repeat": rep, "date": date,
                 "early": early}
            r["due"] = _next(r, time.time())
            r["date"] = r["date"] or datetime.date.fromtimestamp(r["due"]).isoformat()  # repeats count from here
            if not rep and date and r["due"] <= time.time():
                raise ValueError("that time has already passed")
            items.append(r)
    elif action in ("delete", "alert"):
        rid = str(payload.get("id") or payload.get("alert") or "")
        act = payload.get("action", "delete")
        if action == "alert" and rid.endswith(":early"):  # the warning was seen: the reminder itself still comes
            for r in items:
                if r["id"] == rid[:-6]:
                    r["early_for"] = r["due"]
            _save(ctx, items)
            return _public(items)
        for r in items:
            if r["id"] != rid:
                continue
            if act == "snooze":                   # In 5 min: popup again later, but off the clock list
                r["due"] = time.time() + 5 * 60
                r["snoozed"] = True
                r["early_for"] = r["due"]  # no warning before a snoozed one
            elif r["kind"] == "time" and _repeat(r) and act in ("done", "close"):  # repeating: on to the next one
                r["due"] = _next(r, max(time.time(), r["due"]) + 60)
                r.pop("snoozed", None)
            else:
                r["done"] = True
        items = [r for r in items if not r.get("done")]
    else:
        raise ValueError("unknown action")
    _save(ctx, items)
    return _public(items)
