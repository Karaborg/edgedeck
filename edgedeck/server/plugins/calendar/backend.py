"""Calendar from iCal links (Google Calendar's "secret address in iCal format", Outlook, iCloud,
Nextcloud…). Read-only. Upcoming events for the screen and the clock, and a popup before each one.

Settings in the plugin folder (chmod 600, the links are private): {"calendars": [{"name", "url",
"color"}], "lead": 10}. Feeds are fetched every 15 minutes."""
import datetime as dt
import json
import os
import re
import threading
import time
import urllib.request

import store  # the service's own safe file saving (server/store.py)

try:
    from zoneinfo import ZoneInfo
except ImportError:  # very old Python: times without a zone are taken as local
    ZoneInfo = None

COLORS = ["#60a5fa", "#4ade80", "#fdba74", "#f472b6", "#a78bfa", "#facc15"]
_cache = {"key": None, "t": 0, "events": [], "errors": {}}
_lock = threading.Lock()
WINDOW_DAYS = 21


# ---------- settings ----------
def _path(ctx, name="calendar.json"):
    return os.path.join(ctx["data_dir"], name)


def _load(ctx):
    c = store.read(_path(ctx), {}, dict)
    c.setdefault("calendars", [])
    c.setdefault("lead", 10)
    return c


def _save(ctx, c):
    store.write(_path(ctx), c)


# ---------- iCal parsing ----------
def _lines(text):
    out = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]  # folded line
        elif raw:
            out.append(raw)
    return out


def _prop(line):
    head, _, value = line.partition(":")
    name, *params = head.split(";")
    p = {}
    for x in params:
        k, _, v = x.partition("=")
        p[k.upper()] = v.strip('"')
    return name.upper(), p, value


def _unescape(v):
    return v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def _when(value, params):
    """-> (aware datetime, all_day)"""
    v = value.strip()
    if params.get("VALUE") == "DATE" or re.fullmatch(r"\d{8}", v):
        d = dt.datetime.strptime(v[:8], "%Y%m%d")
        return d.astimezone(), True  # local midnight
    utc = v.endswith("Z")
    d = dt.datetime.strptime(v.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if utc:
        return d.replace(tzinfo=dt.timezone.utc), False
    tz = params.get("TZID")
    if tz and ZoneInfo:
        try:
            return d.replace(tzinfo=ZoneInfo(tz)), False
        except Exception:
            pass
    return d.astimezone(), False  # floating time: local


def _duration(v):
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        return dt.timedelta(hours=1)
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    return sign * dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _local(t):
    """A time without a zone of its own keeps its hour by this computer's clock, also when summer time starts
    in between (astimezone() alone gives a fixed offset, that of the first day)."""
    return t.replace(tzinfo=None).astimezone() if type(t.tzinfo) is dt.timezone and t.tzinfo is not dt.timezone.utc else t


def _length(e):
    if e["all_day"]:  # whole days, also when one of them has 23 or 25 hours
        return e["end"].replace(tzinfo=None) - e["start"].replace(tzinfo=None)
    return e["end"] - e["start"]


def _weekdays(y, m, byday):
    """The days of a month that a BYDAY list means: MO = every Monday, 2MO = the second, -1MO = the last."""
    out = set()
    for d in byday:
        mo = re.fullmatch(r"([+-]?\d+)?(MO|TU|WE|TH|FR|SA|SU)", d)
        if not mo:
            continue
        nth, wd = int(mo.group(1) or 0), DAYS.index(mo.group(2))
        days = [x for x in range(1, 32) if _valid(y, m, x) and dt.date(y, m, x).weekday() == wd]
        out.update(days if not nth else [days[nth - 1]] if 0 < nth <= len(days) else [days[nth]] if -len(days) <= nth < 0 else [])
    return sorted(out)


def _expand(start, rule, until_limit, exdates):
    """Occurrence starts of an RRULE (DAILY/WEEKLY/MONTHLY/YEARLY, INTERVAL, COUNT, UNTIL, WKST, BYDAY,
    BYMONTHDAY, BYMONTH, BYSETPOS), up to until_limit."""
    r = dict(x.split("=", 1) for x in rule.split(";") if "=" in x)
    freq, interval = r.get("FREQ", ""), max(1, int(r.get("INTERVAL", "1") or 1))
    count = int(r["COUNT"]) if r.get("COUNT") else None
    until = None
    if r.get("UNTIL"):
        until, whole_day = _when(r["UNTIL"], {})
        if whole_day:
            until += dt.timedelta(hours=23, minutes=59, seconds=59)
    byday = [d for d in r.get("BYDAY", "").split(",") if d]
    bymday = [int(x) for x in r.get("BYMONTHDAY", "").split(",") if x.lstrip("-").isdigit()]
    months = {int(x) for x in r.get("BYMONTH", "").split(",") if x.isdigit()}
    setpos = [int(x) for x in r.get("BYSETPOS", "").split(",") if x.lstrip("+-").isdigit()]
    wkst = DAYS.index(r["WKST"]) if r.get("WKST") in DAYS else 0
    out, n, i = [], 0, 0

    def in_month(y, m):
        if byday:
            days = [x for x in _weekdays(y, m, byday) if not bymday or x in bymday]
        else:
            days = [x if x > 0 else _last_day(y, m) + 1 + x for x in bymday or [start.day]]
        days = sorted(x for x in set(days) if _valid(y, m, x))
        if setpos:
            days = sorted({days[p - 1 if p > 0 else p] for p in setpos if p and abs(p) <= len(days)})
        return [start.replace(year=y, month=m, day=x) for x in days]

    def take(t):
        nonlocal n
        if t < start or (until and t > until):
            return
        n += 1
        if t.replace(microsecond=0) not in exdates:
            out.append(t)

    while i < 40000:  # (a hundred years of days)
        if freq == "DAILY":
            t = start + dt.timedelta(days=i * interval)
            if t > until_limit:
                return out
            cands = [t] if (not byday or DAYS[t.weekday()] in byday) and (not months or t.month in months) else []
        elif freq == "WEEKLY":
            week0 = start - dt.timedelta(days=(start.weekday() - wkst) % 7) + dt.timedelta(weeks=i * interval)
            if week0 > until_limit:
                return out
            days = [DAYS.index(d[-2:]) for d in byday if d[-2:] in DAYS] or [start.weekday()]
            cands = sorted(week0 + dt.timedelta(days=(d - wkst) % 7) for d in days)
            cands = [t for t in cands if not months or t.month in months]
        elif freq == "MONTHLY":
            y, m = start.year + (start.month - 1 + i * interval) // 12, (start.month - 1 + i * interval) % 12 + 1
            if (y, m) > (until_limit.year, until_limit.month):
                return out
            cands = in_month(y, m) if not months or m in months else []
        elif freq == "YEARLY":
            y = start.year + i * interval
            if y > until_limit.year:
                return out
            cands = [t for m in sorted(months or {start.month}) for t in in_month(y, m)]
        else:
            return [start]
        for t in map(_local, cands):
            if (count and n >= count) or t > until_limit:
                return out
            take(t)
        if until and cands and _local(cands[0]) > until:
            break
        i += 1
    return out


def _valid(y, m, d):
    try:
        dt.date(y, m, d)
        return True
    except ValueError:
        return False


def _last_day(y, m):
    return (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day


def parse(text, cal_index):
    now = dt.datetime.now().astimezone()
    # the month view can go one month back and two ahead
    first = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    lo = (first - dt.timedelta(days=1)).replace(day=1)
    hi = max(now + dt.timedelta(days=WINDOW_DAYS), (first + dt.timedelta(days=100)).replace(day=1))
    events, overrides, cur = [], {}, None
    for line in _lines(text):
        name, params, value = _prop(line)
        if name == "BEGIN" and value.upper() == "VEVENT":
            cur = {"ex": set()}
        elif name == "END" and value.upper() == "VEVENT" and cur is not None:
            if "start" in cur and ("rid" in cur or cur.get("status") != "CANCELLED"):
                (overrides.setdefault(cur.get("uid"), []) if "rid" in cur else events).append(cur)
            cur = None
        elif cur is not None:
            if name == "SUMMARY":
                cur["title"] = _unescape(value)
            elif name == "LOCATION":
                cur["location"] = _unescape(value)
            elif name == "UID":
                cur["uid"] = value
            elif name == "STATUS":
                cur["status"] = value.upper()
            elif name == "DTSTART":
                cur["start"], cur["all_day"] = _when(value, params)
            elif name == "DTEND":
                cur["end"], _ = _when(value, params)
            elif name == "DURATION":
                cur["dur"] = _duration(value)
            elif name == "RRULE":
                cur["rrule"] = value
            elif name == "EXDATE":
                for v in value.split(","):
                    cur["ex"].add(_when(v, params)[0].replace(microsecond=0))
            elif name == "RECURRENCE-ID":
                cur["rid"] = _when(value, params)[0].replace(microsecond=0)
    out = []
    for e in events:
        length = _length(e) if "end" in e else e.get("dur", dt.timedelta(days=1) if e["all_day"] else dt.timedelta(hours=1))
        starts = _expand(e["start"], e["rrule"], hi, e["ex"]) if e.get("rrule") else [e["start"]]
        moved = {o["rid"]: o for o in overrides.get(e.get("uid"), [])}
        for s in starts:
            o = moved.pop(s.replace(microsecond=0), None)
            if o and o.get("status") == "CANCELLED":  # just this one was called off
                continue
            ev = o or e
            st = o["start"] if o else s
            ln = _length(o) if o and "end" in o else length
            if st + ln < lo or st > hi:
                continue
            out.append({"uid": f"{e.get('uid', '')}@{int(st.timestamp())}", "title": ev.get("title", "(no title)"),
                        "location": ev.get("location", ""), "start": st.timestamp(), "end": _local(st + ln).timestamp(),
                        "all_day": e["all_day"], "cal": cal_index})
        for o in moved.values():  # a moved occurrence whose original date we didn't generate
            if lo <= o["start"] <= hi and o.get("status") != "CANCELLED":
                ln = _length(o) if "end" in o else length
                out.append({"uid": f"{e.get('uid', '')}@{int(o['start'].timestamp())}", "title": o.get("title", e.get("title", "")),
                            "location": o.get("location", ""), "start": o["start"].timestamp(), "end": _local(o["start"] + ln).timestamp(),
                            "all_day": o.get("all_day", False), "cal": cal_index})
    return out


# ---------- fetching ----------
def _fetch(url):
    url = re.sub(r"^webcal://", "https://", url.strip(), flags=re.I)
    req = urllib.request.Request(url, headers={"User-Agent": "EdgeDeck-calendar", "Accept": "text/calendar"})
    return urllib.request.urlopen(req, timeout=15).read().decode("utf-8", errors="replace")


def events(ctx, force=False):
    conf = _load(ctx)
    key = json.dumps(conf["calendars"])
    with _lock:
        if not force and _cache["key"] == key and time.time() - _cache["t"] < 900:
            return _cache["events"], _cache["errors"]
    evs, errors = [], {}
    for i, c in enumerate(conf["calendars"]):
        try:
            evs += parse(_fetch(c["url"]), i)
        except Exception as ex:
            errors[i] = f"couldn't load it ({ex.__class__.__name__})"
    evs.sort(key=lambda e: (e["start"], e["title"]))
    with _lock:
        _cache.update(key=key, t=time.time(), events=evs, errors=errors)
    return evs, errors


def _dismissed(ctx):
    return set(store.read(_path(ctx, "dismissed.json"), [], list))


def alerts(ctx):
    conf = _load(ctx)
    if not conf["calendars"]:
        return []
    evs, _ = events(ctx)
    now, lead, gone = time.time(), conf["lead"] * 60, _dismissed(ctx)
    for e in evs:
        if e["all_day"] or e["uid"] in gone:
            continue
        if e["start"] - lead <= now < e["start"] + 300:
            mins = round((e["start"] - now) / 60)
            when = "now" if mins <= 0 else f"in {mins} min"
            cal = conf["calendars"][e["cal"]] if e["cal"] < len(conf["calendars"]) else {}
            return [{"id": e["uid"], "icon": "📅", "accent": cal.get("color", "#60a5fa"), "title": e["title"],
                     "text": f"Starts {when} · {time.strftime('%H:%M', time.localtime(e['start']))}" + (f" · {e['location']}" if e["location"] else ""),
                     "actions": [{"id": "ok", "label": "OK"}]}]
    return []


def handle(action, payload, ctx):
    conf = _load(ctx)
    if action == "settings":
        return {"calendars": [{"name": c["name"], "color": c["color"], "host": re.sub(r"^\w+://([^/]+).*$", r"\1", c["url"])}
                              for c in conf["calendars"]], "lead": conf["lead"]}
    if action == "add":
        url = str(payload.get("url", "")).strip()
        if not re.match(r"^(https?|webcal)://", url, re.I):
            raise ValueError("paste a link that starts with https:// or webcal://")
        text = _fetch(url)
        if "BEGIN:VCALENDAR" not in text.upper():
            raise ValueError("that link doesn't return a calendar (iCal) file")
        with store.lock(_path(ctx)):
            conf = _load(ctx)
            conf["calendars"].append({"name": str(payload.get("name") or "Calendar")[:40], "url": url,
                                      "color": COLORS[len(conf["calendars"]) % len(COLORS)]})
            _save(ctx, conf)
        _cache["key"] = None
        return {"ok": True}
    if action == "remove":
        i = int(payload.get("index", -1))
        with store.lock(_path(ctx)):
            conf = _load(ctx)
            if 0 <= i < len(conf["calendars"]):
                conf["calendars"].pop(i)
                _save(ctx, conf)
                _cache["key"] = None
        return {"ok": True}
    if action == "lead":
        lead = max(0, min(120, int(payload.get("minutes", 10))))
        with store.lock(_path(ctx)):
            conf = _load(ctx)
            conf["lead"] = lead
            _save(ctx, conf)
        return {"ok": True}
    if action in ("events", "upcoming"):
        evs, errors = events(ctx, force=bool(payload.get("refresh")))
        now = time.time()
        if action == "upcoming":  # for the clock: what's still to come today and tomorrow
            evs = [e for e in evs if e["end"] > now and e["start"] < now + 36 * 3600 and not e["all_day"]][:3]
        cals = [{"name": c["name"], "color": c["color"]} for c in conf["calendars"]]
        out = {"events": [dict(e, left=round(e["start"] - now)) for e in evs if e["end"] > now], "calendars": cals,
               "errors": {str(k): v for k, v in errors.items()}, "synced": _cache["t"]}
        if action == "events":
            out["all"] = evs  # past ones too, for the month view
        return out
    if action == "alert":
        p = _path(ctx, "dismissed.json")
        with store.lock(p):
            gone = _dismissed(ctx)
            gone.add(str(payload.get("alert")))
            store.write(p, sorted(gone)[-500:])
        return {"ok": True}
    raise ValueError("unknown action")
