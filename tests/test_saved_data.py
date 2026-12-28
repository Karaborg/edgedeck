#!/usr/bin/env python3
"""What plugins save must survive two requests at once and a damaged file. Also: when reminders are due.

No network, no desktop, temporary folders only. Run from the repository root: python3 tests/test_saved_data.py"""
import datetime
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
sys.path.insert(0, SERVER)
failures = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""), flush=True)
    if not ok:
        failures.append(name)


def plugin(pid):
    spec = importlib.util.spec_from_file_location("t_" + pid, os.path.join(SERVER, "plugins", pid, "backend.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def new_ctx():
    return {"data_dir": tempfile.mkdtemp(prefix="edgedeck-data-"), "settings": {}}


def together(*jobs):
    """Run these at the same moment; the errors they raised."""
    gate, errors = threading.Barrier(len(jobs)), []

    def go(job):
        gate.wait()
        try:
            job()
        except Exception as ex:
            errors.append(repr(ex))
    ts = [threading.Thread(target=go, args=(j,)) for j in jobs]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return errors


def repeat(name, once, times=40):
    bad = [x for x in (once() for _ in range(times)) if x]
    check(name, not bad, f"{len(bad)} of {times}: {bad[:1]}")


def files(ctx, word):
    return [f for f in os.listdir(ctx["data_dir"]) if word in f]


def at_once():
    rem, water, cal, srv, lg = (plugin(p) for p in ("reminders", "water", "calendar", "servers", "leagues"))

    def two_adds():
        c = new_ctx()
        e = together(*[lambda t=t: rem.handle("add", {"text": t, "minutes": 30}, c) for t in "abcd"])
        got = sorted(r["text"] for r in rem.handle("list", {}, c))
        return "" if not e and got == list("abcd") else f"{got} {e[:1]}"
    repeat("reminders: four added at once are all kept", two_adds)

    def delete_while_listing():
        c = new_ctx()
        rid = rem.handle("add", {"text": "x", "minutes": 30}, c)[0]["id"]
        e = together(lambda: rem.handle("delete", {"id": rid}, c), *[lambda: rem.handle("list", {}, c)] * 6)
        left = rem.handle("list", {}, c)
        return "" if not e and not left else f"{len(left)} left {e[:1]}"
    repeat("reminders: a deleted one stays deleted while the panel reads the list", delete_while_listing)

    def glasses():
        c = new_ctx()
        e = together(*[lambda: water.handle("drank", {}, c)] * 4)
        n = water.handle("status", {}, c)["glasses"]
        return "" if not e and n == 4 else f"{n} glasses {e[:1]}"
    repeat("water: four glasses at once count as four", glasses)

    cal._fetch = lambda url: "BEGIN:VCALENDAR"

    def calendars():
        c = new_ctx()
        e = together(*[lambda i=i: cal.handle("add", {"url": f"https://x.test/{i}", "name": str(i)}, c) for i in range(3)],
                     lambda: cal.handle("lead", {"minutes": 25}, c))
        s = cal.handle("settings", {}, c)
        return "" if not e and len(s["calendars"]) == 3 and s["lead"] == 25 else f"{s} {e[:1]}"
    repeat("calendar: adding three and changing the warning at once keeps all", calendars)

    srv._node_exporter = lambda d, first=True: {}

    def servers():
        c = new_ctx()
        e = together(*[lambda i=i: srv.handle("add", {"kind": "node_exporter", "url": f"h{i}"}, c) for i in range(3)])
        n = len(srv._load(c))
        return "" if not e and n == 3 else f"{n} {e[:1]}"
    repeat("servers: three added at once are all kept", servers)

    for name, mod in (("calendar", cal), ("servers", srv), ("leagues", lg)):
        fn = "seen.json" if mod is lg else "dismissed.json"

        def seen(mod=mod, fn=fn):
            c = new_ctx()
            e = together(*[lambda i=i: mod.handle("alert", {"alert": f"a{i}"}, c) for i in range(4)])
            try:
                with open(os.path.join(c["data_dir"], fn)) as f:
                    n = len(json.load(f))
            except ValueError:
                n = "a damaged file, not"
            return "" if not e and n == 4 else f"{n} {e[:1]}"
        repeat(f"{name}: popups closed at once all stay closed", seen)


def spotify():
    """Spotify accepts each refresh token once: a second refresh with the old one must not sign you out."""
    sp = plugin("spotify")

    def once():
        c, used = new_ctx(), []

        def answer(url, fields):
            time.sleep(0.01)
            if fields["refresh_token"] in used:
                raise urllib.error.HTTPError(url, 400, "invalid_grant", {}, io.BytesIO(b""))
            used.append(fields["refresh_token"])
            return {"access_token": f"access{len(used)}", "refresh_token": f"refresh{len(used)}", "expires_in": 3600}
        sp._post_form = answer
        sp._save(c, {"client_id": "id", "access": "old", "refresh": "refresh0", "expires": 1})
        e = together(*[lambda: sp._token(c)] * 3)
        a = sp._load(c)
        return "" if not e and a.get("refresh") and len(used) == 1 else f"{len(used)} refreshes, signed in: {bool(a.get('refresh'))} {e[:1]}"
    repeat("spotify: refreshing at once keeps you signed in", once, 15)


def damaged():
    rem, cases = plugin("reminders"), []
    for pid, fn, change in (("reminders", "reminders.json", lambda m, c: m.handle("add", {"text": "new", "minutes": 5}, c)),
                            ("water", "state.json", lambda m, c: m.handle("drank", {}, c)),
                            ("calendar", "calendar.json", lambda m, c: m.handle("lead", {"minutes": 5}, c)),
                            ("macros", "macros.json", lambda m, c: m.handle("load", {}, c)),
                            ("finance", "finance.json", lambda m, c: m._load(c)),
                            ("leagues", "leagues.json", lambda m, c: m.handle("save", {}, c)),
                            ("spotify", "account.json", lambda m, c: m._save(c, m._load(c))),
                            ("servers", "servers.json", lambda m, c: m._load(c)),
                            ("cooling", "cooling.json", lambda m, c: m._load(c))):
        m, c = plugin(pid), new_ctx()
        path = m._path(c) if hasattr(m, "_path") else os.path.join(c["data_dir"], fn)
        with open(path, "w") as f:
            f.write('[{"id": "a", "te')
        change(m, c)
        kept = files(c, ".broken-")
        ok = len(kept) == 1
        if ok:
            with open(os.path.join(c["data_dir"], kept[0])) as f:
                ok = f.read() == '[{"id": "a", "te'
        check(f"{pid}: a damaged file is put aside, not overwritten", ok, str(os.listdir(c["data_dir"])))
    c = new_ctx()
    rem.handle("add", {"text": "x", "minutes": 5}, c)
    check("saved files are private and nothing temporary is left", os.listdir(c["data_dir"]) == ["reminders.json"]
          and os.stat(rem._path(c)).st_mode & 0o777 == 0o600, str(os.listdir(c["data_dir"])))


def due_times():
    nxt = plugin("reminders")._next
    ts = lambda s: datetime.datetime.strptime(s, "%Y-%m-%d %H:%M").timestamp()
    for what, r, after, want in (
            ("once, later today", {"time": "18:00"}, "2026-05-10 09:00", "2026-05-10 18:00"),
            ("once, already past: tomorrow", {"time": "08:00"}, "2026-12-31 09:00", "2027-01-01 08:00"),
            ("daily, right at its time: the next day", {"time": "09:00", "repeat": "daily", "date": "2026-05-01"}, "2026-05-10 09:00", "2026-05-11 09:00"),
            ("weekly keeps its weekday", {"time": "09:00", "repeat": "weekly", "date": "2026-05-04"}, "2026-05-12 10:00", "2026-05-18 09:00"),
            ("weekly, before its first day", {"time": "09:00", "repeat": "weekly", "date": "2026-06-01"}, "2026-05-12 10:00", "2026-06-01 09:00"),
            ("monthly on the 31st: the last day of short months", {"time": "09:00", "repeat": "monthly", "date": "2026-01-31"}, "2026-02-01 00:00", "2026-02-28 09:00"),
            ("monthly on the 31st: back to the 31st after", {"time": "09:00", "repeat": "monthly", "date": "2026-01-31"}, "2026-02-28 10:00", "2026-03-31 09:00"),
            ("monthly over new year", {"time": "09:00", "repeat": "monthly", "date": "2026-01-15"}, "2026-12-15 10:00", "2027-01-15 09:00"),
            ("yearly on 29 February", {"time": "09:00", "repeat": "yearly", "date": "2024-02-29"}, "2026-03-01 00:00", "2027-02-28 09:00"),
            ("older files with daily: true", {"time": "07:00", "daily": True}, "2026-05-10 09:00", "2026-05-11 07:00")):
        got = nxt(dict({"kind": "time"}, **r), ts(after))
        check("reminder due: " + what, got == ts(want), str(datetime.datetime.fromtimestamp(got)))


for part in (at_once, spotify, damaged, due_times):
    part()
print("All checks passed" if not failures else f"{len(failures)} check(s) failed")
sys.exit(1 if failures else 0)
