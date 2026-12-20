"""Leagues: tables, matches and live scores from ESPN's public scoreboard data (no account or key).
Follow teams to see their next match and last results, with a popup when their match starts. Read-only."""
import base64
import concurrent.futures
import gzip
import hashlib
import json
import os
import threading
import time
import urllib.parse
import urllib.request

SITE = "https://site.api.espn.com/apis/site/v2/sports"
TABLES = "https://site.api.espn.com/apis/v2/sports"
UA = {"User-Agent": "EdgeDeck-leagues", "Accept-Encoding": "gzip"}

# id -> (name, sport path, has a table)
LEAGUES = {
    "tur.1": ("Süper Lig", "soccer/tur.1", True),
    "tur.2": ("1. Lig (Turkey)", "soccer/tur.2", True),
    "eng.1": ("Premier League", "soccer/eng.1", True),
    "esp.1": ("LaLiga", "soccer/esp.1", True),
    "ita.1": ("Serie A", "soccer/ita.1", True),
    "ger.1": ("Bundesliga", "soccer/ger.1", True),
    "fra.1": ("Ligue 1", "soccer/fra.1", True),
    "ned.1": ("Eredivisie", "soccer/ned.1", True),
    "por.1": ("Primeira Liga", "soccer/por.1", True),
    "usa.1": ("MLS", "soccer/usa.1", True),
    "uefa.champions": ("Champions League", "soccer/uefa.champions", True),
    "uefa.europa": ("Europa League", "soccer/uefa.europa", True),
    "uefa.europa.conf": ("Conference League", "soccer/uefa.europa.conf", True),
    "nba": ("NBA", "basketball/nba", True),
    "wnba": ("WNBA", "basketball/wnba", True),
    "nfl": ("NFL", "football/nfl", True),
    "nhl": ("NHL", "hockey/nhl", True),
}
_cache, _lock = {}, threading.Lock()


def _get(url, timeout=10):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)
    raw = r.read()
    if r.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw)


def _cached(key, ttl, fn):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _lock:
        _cache[key] = (now, val)
    return val


# ---------- settings ----------
def _path(ctx):
    return os.path.join(ctx["data_dir"], "leagues.json")


def _load(ctx):
    try:
        with open(_path(ctx)) as f:
            s = json.load(f)
    except (OSError, ValueError):
        lang = (os.environ.get("LC_ALL") or os.environ.get("LANG") or "").lower()
        s = {"leagues": ["tur.1", "uefa.champions"] if lang.startswith("tr") else ["eng.1", "uefa.champions"], "teams": []}
    s["leagues"] = [l for l in s.get("leagues", []) if l in LEAGUES]
    s["teams"] = [t for t in s.get("teams", []) if isinstance(t, dict) and t.get("league") in LEAGUES and t.get("id")]
    return s


def _save(ctx, s):
    os.makedirs(ctx["data_dir"], exist_ok=True)
    with open(_path(ctx) + ".tmp", "w") as f:
        json.dump(s, f)
    os.replace(_path(ctx) + ".tmp", _path(ctx))


# ---------- data ----------
def _team(t):
    logo = t.get("logo") or ((t.get("logos") or [{}])[0].get("href"))
    return {"id": str(t.get("id", "")), "name": t.get("shortDisplayName") or t.get("displayName") or t.get("name", ""),
            "full": t.get("displayName", ""), "abbr": t.get("abbreviation", ""), "logo": logo or ""}


def _score(c):
    s = c.get("score")
    if isinstance(s, dict):
        s = s.get("displayValue")
    return s if s not in (None, "") else None


def _match(e, league):
    c = (e.get("competitions") or [{}])[0]
    st = (c.get("status") or e.get("status") or {}).get("type", {})
    comp = sorted(c.get("competitors", []), key=lambda x: x.get("homeAway") != "home")
    teams = [{**_team(x.get("team", {})), "score": _score(x), "winner": x.get("winner")} for x in comp]
    return {"id": e.get("id"), "league": league, "date": e.get("date"), "state": st.get("state"),  # pre / in / post
            "detail": st.get("shortDetail") or st.get("detail") or "", "completed": st.get("completed", False),
            "home": teams[0] if teams else None, "away": teams[1] if len(teams) > 1 else None,
            "venue": (c.get("venue") or {}).get("fullName", "")}


def _day(league, day):
    """Matches of one league on one day (YYYYMMDD). Today's change often, the past barely."""
    today = time.strftime("%Y%m%d")
    ttl = 45 if day == today else 900 if day > today else 3 * 3600

    def fetch():
        d = _get(f"{SITE}/{LEAGUES[league][1]}/scoreboard?dates={day}")
        return [_match(e, league) for e in d.get("events", [])]
    return _cached(f"day:{league}:{day}", ttl, fetch)


def matches(league, back=3, ahead=7):
    days = [time.strftime("%Y%m%d", time.localtime(time.time() + n * 86400)) for n in range(-back, ahead + 1)]
    out = []
    with concurrent.futures.ThreadPoolExecutor(6) as ex:
        for res in ex.map(lambda d: _safe(_day, league, d), days):
            out += res or []
    seen, uniq = set(), []
    for m in sorted(out, key=lambda m: m["date"] or ""):
        if m["id"] not in seen:
            seen.add(m["id"]); uniq.append(m)
    return uniq


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


def _stat(e, *names):
    for s in e.get("stats", []):
        if s.get("name") in names or s.get("abbreviation") in names:
            return s.get("displayValue")
    return None


def table(league):
    if not LEAGUES[league][2]:
        return []

    def fetch():
        d = _get(f"{TABLES}/{LEAGUES[league][1]}/standings")
        groups = d.get("children") or ([d] if d.get("standings") else [])
        out = []
        for g in groups:
            rows = []
            for e in (g.get("standings") or {}).get("entries", []):
                rank = _stat(e, "rank", "playoffSeed")
                rows.append({**_team(e.get("team", {})), "rank": int(float(rank)) if rank and rank.replace(".", "").isdigit() else None,
                             "played": _stat(e, "gamesPlayed"), "won": _stat(e, "wins"), "drawn": _stat(e, "ties"),
                             "lost": _stat(e, "losses"), "diff": _stat(e, "pointDifferential", "differential"),
                             "points": _stat(e, "points") if league.split(".")[0] not in ("nba", "wnba", "nfl", "nhl") or league == "nhl" else None,
                             "pct": _stat(e, "winPercent"), "record": _stat(e, "overall")})
            rows.sort(key=lambda r: r["rank"] if r["rank"] is not None else 999)
            for i, r in enumerate(rows):
                r["rank"] = r["rank"] or i + 1
            if rows:
                out.append({"name": g.get("name", ""), "rows": rows})
        return out
    return _cached(f"table:{league}", 600, fetch)


def team_games(league, team):
    def fetch():
        base = f"{SITE}/{LEAGUES[league][1]}/teams/{urllib.parse.quote(team)}/schedule"
        evs = {}
        for url in (base, base + "?fixture=true"):
            d = _safe(_get, url) or {}
            for e in d.get("events", []):
                evs[e.get("id")] = _match(e, league)
        ms = sorted(evs.values(), key=lambda m: m["date"] or "")
        return {"last": [m for m in ms if m["state"] == "post"][-5:],
                "live": next((m for m in ms if m["state"] == "in"), None),
                "next": next((m for m in ms if m["state"] == "pre"), None)}
    return _cached(f"team:{league}:{team}", 120, fetch)


def logo(ctx, url):
    """Team badges as data URLs (the plugin screen can't load pictures from the web itself)."""
    p = urllib.parse.urlparse(url or "")
    if p.scheme != "https" or not p.netloc.endswith(".espncdn.com"):
        raise ValueError("not a team badge")
    url = url.replace("/500/", "/100/") if "/teamlogos/" in url and "/500/" in url else url
    folder = os.path.join(ctx["data_dir"], "logos")
    f = os.path.join(folder, hashlib.sha1(url.encode()).hexdigest() + ".png")
    if not os.path.exists(f):
        os.makedirs(folder, exist_ok=True)
        src = "https://a.espncdn.com/combiner/i?img=" + urllib.parse.quote(p.path) + "&w=96&h=96" if p.netloc == "a.espncdn.com" else url
        data = urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": "EdgeDeck-leagues"}), timeout=10).read()
        if len(data) > 400_000:
            raise ValueError("badge too big")
        with open(f + ".tmp", "wb") as out:
            out.write(data)
        os.replace(f + ".tmp", f)
    with open(f, "rb") as fh:
        return "data:image/png;base64," + base64.b64encode(fh.read()).decode()


# ---------- popups: a followed team's match starts ----------
def alerts(ctx):
    s = _load(ctx)
    if not s["teams"]:
        return []
    seen_path = os.path.join(ctx["data_dir"], "seen.json")
    try:
        with open(seen_path) as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    out = []
    for t in s["teams"]:
        g = _safe(team_games, t["league"], t["id"])
        m = (g or {}).get("live")
        if m and not seen.get(str(m["id"])):
            out.append({"id": str(m["id"]), "icon": "⚽" if LEAGUES[t["league"]][1].startswith("soccer") else "🏆",
                        "accent": "#60a5fa", "title": f"{m['home']['name']} – {m['away']['name']} has started",
                        "text": LEAGUES[t["league"]][0] + (f" · {m['venue']}" if m.get("venue") else ""),
                        "actions": [{"id": "open", "label": "OK"}]})
    return out[:1]


def handle(action, payload, ctx):
    s = _load(ctx)
    if action == "setup":
        return {**s, "catalog": [{"id": k, "name": v[0], "sport": v[1].split("/")[0]} for k, v in LEAGUES.items()]}
    if action == "league":
        lg = payload.get("league")
        if lg not in LEAGUES:
            raise ValueError("unknown league")
        return {"league": lg, "name": LEAGUES[lg][0], "table": _safe(table, lg) or [], "matches": matches(lg),
                "has_table": LEAGUES[lg][2], "time": time.strftime("%H:%M")}
    if action == "teams":
        lg = payload.get("league")
        if lg not in LEAGUES:
            raise ValueError("unknown league")
        d = _cached(f"teams:{lg}", 86400, lambda: _get(f"{SITE}/{LEAGUES[lg][1]}/teams"))
        ts = [_team(x.get("team", {})) for x in ((d.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams", [])]
        return {"teams": sorted(ts, key=lambda t: t["full"])}
    if action == "followed":
        out = []
        for t in s["teams"]:
            g = _safe(team_games, t["league"], t["id"]) or {"last": [], "next": None, "live": None}
            out.append({**t, "league_name": LEAGUES[t["league"]][0], **g})
        return {"teams": out}
    if action == "save":
        lgs = [l for l in payload.get("leagues", s["leagues"]) if l in LEAGUES]
        teams = [{k: str(t.get(k, ""))[:80] for k in ("league", "id", "name", "logo")} for t in payload.get("teams", s["teams"])
                 if isinstance(t, dict) and t.get("league") in LEAGUES and t.get("id")]
        _save(ctx, {"leagues": list(dict.fromkeys(lgs))[:12], "teams": teams[:8]})
        return handle("setup", {}, ctx)
    if action == "logo":
        return {"data": logo(ctx, payload.get("url"))}
    if action == "alert":
        if payload.get("alert"):
            seen_path = os.path.join(ctx["data_dir"], "seen.json")
            try:
                with open(seen_path) as f:
                    seen = json.load(f)
            except (OSError, ValueError):
                seen = {}
            seen[str(payload["alert"])] = time.time()
            seen = {k: v for k, v in seen.items() if time.time() - v < 7 * 86400}
            with open(seen_path, "w") as f:
                json.dump(seen, f)
        return {}
    raise ValueError("unknown action")
