#!/usr/bin/env python3
"""Repeating calendar events land on the right days. No network. Run: python3 tests/test_calendar.py"""
import datetime as dt
import importlib.util
import os
import sys
import time

os.environ["TZ"] = "CET-1CEST,M3.5.0,M10.5.0/3"  # a zone with summer time, written out: minimal systems have no zone files
time.tzset()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "edgedeck", "server")
sys.path.insert(0, SERVER)
spec = importlib.util.spec_from_file_location("t_calendar", os.path.join(SERVER, "plugins", "calendar", "backend.py"))
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)
failures = []


def check(name, got, want):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n       got  {got}\n       want {want}"), flush=True)
    if not ok:
        failures.append(name)


def days(start, rule, limit, ex=(), fmt="%m-%d"):
    """The days a rule gives, as the computer's own clock shows them."""
    s = cal._when(start, {})[0]
    got = cal._expand(s, rule, dt.datetime.strptime(limit, "%Y%m%d").astimezone(), {cal._when(x, {})[0] for x in ex})
    return [dt.datetime.fromtimestamp(t.timestamp()).strftime(fmt) for t in got]


check("every day", days("20260105T090000", "FREQ=DAILY;COUNT=3", "20260201"), ["01-05", "01-06", "01-07"])
check("every weekday (daily rule with days)", days("20260108T090000", "FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR;COUNT=4", "20260201"),
      ["01-08", "01-09", "01-12", "01-13"])
check("two days a week", days("20260105T090000", "FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4", "20260201"), ["01-05", "01-07", "01-12", "01-14"])
check("every other week", days("20260105T090000", "FREQ=WEEKLY;INTERVAL=2;COUNT=3", "20260301"), ["01-05", "01-19", "02-02"])
check("every other week, weeks starting on Sunday",
      days("20260106T090000", "FREQ=WEEKLY;INTERVAL=2;WKST=SU;BYDAY=SU,TU;COUNT=4", "20260301"), ["01-06", "01-18", "01-20", "02-01"])
check("the 31st skips short months", days("20260131T090000", "FREQ=MONTHLY;COUNT=3", "20260801"), ["01-31", "03-31", "05-31"])
check("last day of the month", days("20260131T090000", "FREQ=MONTHLY;BYMONTHDAY=-1;COUNT=3", "20260801"), ["01-31", "02-28", "03-31"])
check("second Tuesday", days("20260113T090000", "FREQ=MONTHLY;BYDAY=2TU;COUNT=3", "20260801"), ["01-13", "02-10", "03-10"])
check("last Friday", days("20260130T090000", "FREQ=MONTHLY;BYDAY=-1FR;COUNT=3", "20260801"), ["01-30", "02-27", "03-27"])
check("last working day (Outlook)", days("20260130T090000", "FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1;COUNT=3", "20260801"),
      ["01-30", "02-27", "03-31"])
check("first Monday (Outlook)", days("20260105T090000", "FREQ=MONTHLY;BYDAY=MO;BYSETPOS=1;COUNT=3", "20260801"), ["01-05", "02-02", "03-02"])
check("every year", days("20240310T090000", "FREQ=YEARLY", "20270101", fmt="%Y-%m-%d"), ["2024-03-10", "2025-03-10", "2026-03-10"])
check("29 February", days("20240229T090000", "FREQ=YEARLY", "20290101", fmt="%Y-%m-%d"), ["2024-02-29", "2028-02-29"])
check("fourth Thursday of November", days("20241128T090000", "FREQ=YEARLY;BYMONTH=11;BYDAY=4TH", "20270101", fmt="%Y-%m-%d"),
      ["2024-11-28", "2025-11-27", "2026-11-26"])
check("until a day includes that day", days("20260105T090000", "FREQ=DAILY;UNTIL=20260107", "20260201"), ["01-05", "01-06", "01-07"])
check("until a moment", days("20260105T090000", "FREQ=DAILY;UNTIL=20260106T080000Z", "20260201"), ["01-05", "01-06"])
check("skipped days still count", days("20260105T090000", "FREQ=DAILY;COUNT=3", "20260201", ex=["20260106T090000"]), ["01-05", "01-07"])
check("a daily event from years ago is still there", days("20100101T090000", "FREQ=DAILY", "20260103", fmt="%Y-%m-%d")[-1:], ["2026-01-02"])
check("INTERVAL=0 doesn't repeat the same day", len(days("20260105T090000", "FREQ=DAILY;INTERVAL=0;COUNT=3", "20260201")), 3)
check("an all-day event keeps its day over summer time", days("20260327", "FREQ=DAILY;COUNT=4", "20260501", fmt="%m-%d %H:%M"),
      ["03-27 00:00", "03-28 00:00", "03-29 00:00", "03-30 00:00"])
check("9 o'clock stays 9 o'clock over summer time", days("20260328T090000", "FREQ=DAILY;COUNT=3", "20260501", fmt="%m-%d %H:%M"),
      ["03-28 09:00", "03-29 09:00", "03-30 09:00"])

now = dt.datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
d = lambda n: (now + dt.timedelta(days=n)).strftime("%Y%m%dT%H%M%S")
ics = f"""BEGIN:VCALENDAR
BEGIN:VEVENT
UID:a
SUMMARY:Stand-up
DTSTART:{d(1)}
DTEND:{d(1)[:9]}093000
RRULE:FREQ=DAILY;COUNT=4
END:VEVENT
BEGIN:VEVENT
UID:a
RECURRENCE-ID:{d(2)}
SUMMARY:Stand-up
STATUS:CANCELLED
DTSTART:{d(2)}
END:VEVENT
BEGIN:VEVENT
UID:a
RECURRENCE-ID:{d(3)}
SUMMARY:Moved
DTSTART:{d(3)[:9]}150000
DTEND:{d(3)[:9]}153000
END:VEVENT
END:VCALENDAR"""
got = [(e["title"], dt.datetime.fromtimestamp(e["start"]).strftime("%Y%m%dT%H%M%S")) for e in sorted(cal.parse(ics, 0), key=lambda e: e["start"])]
check("one cancelled and one moved occurrence", got, [("Stand-up", d(1)), ("Moved", d(3)[:9] + "150000"), ("Stand-up", d(4))])

print(f"\n{'All checks passed' if not failures else str(len(failures)) + ' check(s) failed'}")
sys.exit(1 if failures else 0)
