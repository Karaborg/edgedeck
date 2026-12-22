"""Finance: currencies, gold, crypto and Borsa Istanbul. No account or key.
Sources: Truncgil (Turkish lira rates, gold, BIST 100), Binance (crypto, live) and
Frankfurter (the European Central Bank's daily reference rates). Read-only."""
import json
import os
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait

UA = {"User-Agent": "EdgeDeck-finance"}
# Truncgil rewrites these files every minute (an empty answer meanwhile) and they don't always share a format:
# try each one, and read both the English/number and the Turkish/text styles.
TRUNCGIL = ("https://finans.truncgil.com/v4/today.json", "https://finans.truncgil.com/today.json",
            "https://finans.truncgil.com/v3/today.json")
TR_ALIAS = {"GRA": "gram-altin", "CEYREKALTIN": "ceyrek-altin", "YARIMALTIN": "yarim-altin", "TAMALTIN": "tam-altin",
            "CUMHURIYETALTINI": "cumhuriyet-altini", "GUMUS": "gumus", "HAS": "gram-has-altin"}
BINANCES = ("https://api.binance.com/api/v3", "https://data-api.binance.vision/api/v3")  # the second: Binance's public mirror, reachable where the first is blocked
FRANKFURTER = "https://api.frankfurter.dev/v1"

# id -> (name, detail, source, source key, unit, group)
CATALOG = {
    "usdtry": ("Dollar", "USD → TRY", "tr", "USD", "₺", "Turkey"),
    "eurtry": ("Euro", "EUR → TRY", "tr", "EUR", "₺", "Turkey"),
    "gbptry": ("Pound", "GBP → TRY", "tr", "GBP", "₺", "Turkey"),
    "chftry": ("Swiss franc", "CHF → TRY", "tr", "CHF", "₺", "Turkey"),
    "gram": ("Gram gold", "Gram altın", "tr", "GRA", "₺", "Turkey"),
    "ceyrek": ("Quarter gold", "Çeyrek altın", "tr", "CEYREKALTIN", "₺", "Turkey"),
    "yarim": ("Half gold", "Yarım altın", "tr", "YARIMALTIN", "₺", "Turkey"),
    "tam": ("Full gold", "Tam altın", "tr", "TAMALTIN", "₺", "Turkey"),
    "cumhuriyet": ("Republic gold", "Cumhuriyet altını", "tr", "CUMHURIYETALTINI", "₺", "Turkey"),
    "gumus": ("Silver", "Gram gümüş", "tr", "GUMUS", "₺", "Turkey"),
    "xu100": ("BIST 100", "Borsa Istanbul", "tr", "XU100", "", "Turkey"),
    "btc": ("Bitcoin", "BTC → USD", "bn", "BTCUSDT", "$", "Crypto"),
    "eth": ("Ethereum", "ETH → USD", "bn", "ETHUSDT", "$", "Crypto"),
    "sol": ("Solana", "SOL → USD", "bn", "SOLUSDT", "$", "Crypto"),
    "xrp": ("XRP", "XRP → USD", "bn", "XRPUSDT", "$", "Crypto"),
    "bnb": ("BNB", "BNB → USD", "bn", "BNBUSDT", "$", "Crypto"),
    "doge": ("Dogecoin", "DOGE → USD", "bn", "DOGEUSDT", "$", "Crypto"),
    "btctry": ("Bitcoin", "BTC → TRY", "bn", "BTCTRY", "₺", "Crypto"),
    "goldoz": ("Gold", "1 ounce, in USD (PAX Gold)", "bn", "PAXGUSDT", "$", "World"),
    "eurusd": ("Euro", "EUR → USD", "fx", "EUR/USD", "$", "World"),
    "gbpusd": ("Pound", "GBP → USD", "fx", "GBP/USD", "$", "World"),
    "usdjpy": ("Dollar", "USD → JPY", "fx", "USD/JPY", "¥", "World"),
    "usdchf": ("Dollar", "USD → CHF", "fx", "USD/CHF", "", "World"),
    "eurgbp": ("Euro", "EUR → GBP", "fx", "EUR/GBP", "£", "World"),
}
_cache, _lock = {}, threading.Lock()
_good = None  # item id -> last good reading, shown (marked as old) when a source has a bad moment; kept on disk
_keylocks = {}  # one fetch per cache key at a time: items sharing a source wait for it instead of asking again
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="finance")
DEADLINE = 6      # seconds the panel waits for a refresh; slower items show their last reading and catch up next time
FAIL_TTL = 45     # a source that just failed isn't asked again for this long


def _get(url, timeout=5):
    for attempt in (0, 1):  # one quick retry: a blip (just woke up, Wi-Fi roaming) shouldn't show as an error
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read())
        except Exception:
            if attempt:
                raise
            time.sleep(0.7)


def _cached(key, ttl, fn):
    """fn()'s answer for ttl seconds. A failure is remembered too (for FAIL_TTL), so a source that's down
    costs one timeout, not one per item and per refresh."""
    with _lock:
        kl = _keylocks.setdefault(key, threading.Lock())
    with kl:
        now = time.time()
        with _lock:
            hit = _cache.get(key)
        if hit and now - hit[0] < (ttl if hit[2] is None else FAIL_TTL):
            if hit[2] is not None:
                raise hit[2]
            return hit[1]
        try:
            val = fn()
        except Exception as ex:
            with _lock:
                _cache[key] = (time.time(), None, ex)
            raise
        with _lock:
            _cache[key] = (time.time(), val, None)
        return val


# ---------- settings ----------
def _path(ctx):
    return os.path.join(ctx["data_dir"], "finance.json")


def _default_list():
    lang = (os.environ.get("LC_ALL") or os.environ.get("LC_MONETARY") or os.environ.get("LANG") or "").lower()
    if lang.startswith("tr"):
        return ["usdtry", "eurtry", "gram", "ceyrek", "xu100", "btc", "goldoz", "eth"]
    return ["eurusd", "gbpusd", "usdjpy", "goldoz", "btc", "eth", "sol", "eurgbp"]


def _load(ctx):
    try:
        with open(_path(ctx)) as f:
            items = json.load(f).get("items")
        if isinstance(items, list):
            return [i for i in items if _info(i)]
    except (OSError, ValueError):
        pass
    return _default_list()


def _save(ctx, items):
    os.makedirs(ctx["data_dir"], exist_ok=True)
    tmp = _path(ctx) + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"items": items}, f)
    os.replace(tmp, _path(ctx))


def _good_map(ctx):
    global _good
    if _good is None:
        try:
            with open(os.path.join(ctx["data_dir"], "last.json")) as f:
                _good = json.load(f)
        except (OSError, ValueError):
            _good = {}
        if not isinstance(_good, dict):
            _good = {}
    return _good


def _save_good(ctx):
    os.makedirs(ctx["data_dir"], exist_ok=True)
    path = os.path.join(ctx["data_dir"], "last.json")
    tmp = f"{path}.{threading.get_ident()}.tmp"
    with _lock:
        data = json.dumps(_good)
    with open(tmp, "w") as f:
        f.write(data)
    os.replace(tmp, path)


def _info(item):
    """Catalog entry, or a custom pick: "fx:AAA/BBB" (currency pair) or "bn:XXXUSDT" (crypto pair)."""
    if item in CATALOG:
        return CATALOG[item]
    m = re.fullmatch(r"fx:([A-Z]{3})/([A-Z]{3})", item or "")
    if m:
        a, b = m.groups()
        if b == "TRY":
            return (a, f"{a} → TRY", "tr", a, "₺", "Custom")
        return (a, f"{a} → {b}", "fx", f"{a}/{b}", "", "Custom")
    m = re.fullmatch(r"bn:([A-Z0-9]{2,12})(USDT|TRY|EUR|BTC)", item or "")
    if m:
        a, q = m.groups()
        return (a, f"{a} → {'USD' if q == 'USDT' else q}", "bn", a + q, {"USDT": "$", "TRY": "₺", "EUR": "€"}.get(q, ""), "Custom")
    return None


# ---------- sources ----------
def _num(v):
    """51.42, "51,4239", "6.029,72", "$3.647,49", "%-1,34" -> float."""
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^0-9,.\-]", "", str(v or ""))
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _tr_file(url):
    def fetch():
        d = _get(url)
        if not (isinstance(d, dict) and isinstance(d.get("USD"), dict)):
            raise LookupError("no prices from Truncgil right now")
        return d
    return _cached("tr:" + url, 60, fetch)


def _tr_entry(key):
    """The first of Truncgil's files that lists this item."""
    last = None
    for url in TRUNCGIL:
        try:
            d = _tr_file(url)
        except Exception as ex:
            last = ex
            continue
        e = d.get(key) if isinstance(d.get(key), dict) else d.get(TR_ALIAS.get(key, ""))
        if isinstance(e, dict):
            return e
    if last and not isinstance(last, LookupError):
        raise last
    raise LookupError(f"{key} isn't listed by the source right now")


def _history(ctx, key, value):
    """Truncgil has no history: keep our own samples (one per 10 minutes, two days)."""
    path = os.path.join(ctx["data_dir"], "history.json")
    with _lock:
        try:
            with open(path) as f:
                h = json.load(f)
        except (OSError, ValueError):
            h = {}
        pts = h.get(key, [])
        now = time.time()
        if value is not None and (not pts or now - pts[-1][0] >= 600):
            pts.append([now, value])
        pts = [p for p in pts if now - p[0] < 48 * 3600]
        h[key] = pts
        os.makedirs(ctx["data_dir"], exist_ok=True)
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w") as f:
            json.dump(h, f)
        os.replace(tmp, path)
    return [p[1] for p in pts if now - p[0] < 24 * 3600]


def _tr(ctx, key):
    d = _tr_entry(key)
    price = _num(d.get("Selling", d.get("Satış"))) or _num(d.get("Buying", d.get("Alış")))
    if not price:
        raise LookupError("no price right now")
    change = _num(d.get("Change", d.get("Değişim")))
    spark, span = _history(ctx, key, price), "today"
    if re.fullmatch(r"[A-Z]{3}", key):  # currencies: the ECB's last 30 days draw a better line than our own samples
        try:
            spark, span = _fx(f"{key}/TRY")["spark"] + [price], "30 days"
        except Exception:
            pass
    return {"price": price, "change": change, "spark": spark, "span": span, "change_when": "today"}


def _bn(symbol):
    def fetch():
        for n, base in enumerate(BINANCES):
            try:
                t = _get(f"{base}/ticker/24hr?symbol={symbol}")
                k = _get(f"{base}/klines?symbol={symbol}&interval=1h&limit=24")
                break
            except Exception as ex:
                if getattr(ex, "code", None) == 400 or n == len(BINANCES) - 1:  # 400: no such pair
                    raise
        return {"price": float(t["lastPrice"]), "change": float(t["priceChangePercent"]),
                "spark": [float(x[4]) for x in k], "span": "24 h", "change_when": "in 24 h"}
    return _cached("bn:" + symbol, 30, fetch)


def _fx(pair):
    a, b = pair.split("/")

    def fetch():
        start = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 35 * 86400))
        d = _get(f"{FRANKFURTER}/{start}..?base={a}&symbols={b}")
        days = sorted(d.get("rates", {}).items())
        vals = [v[b] for _, v in days if b in v]
        if not vals:
            raise LookupError("no rate for this pair")
        ch = (vals[-1] / vals[-2] - 1) * 100 if len(vals) > 1 else None
        return {"price": vals[-1], "change": ch, "spark": vals[-30:], "span": "30 days", "date": days[-1][0], "change_when": "since the day before"}
    return _cached("fx:" + pair, 1800, fetch)


def _why(ex, src):
    name = {"tr": "Truncgil", "bn": "Binance", "fx": "the ECB"}[src]
    code = getattr(ex, "code", None)
    if code == 451 or code == 403:
        return f"{name} isn't available from your country"
    if code == 429:
        return f"{name} asked us to slow down; trying again soon"
    if code:
        return f"{name} answered with an error ({code})"
    if "timed out" in str(ex):
        return f"{name} didn't answer in time"
    return f"can't reach {name}"


def _quote(ctx, i):
    name, detail, src, key, unit, group = _info(i)
    row = {"id": i, "name": name, "detail": detail, "unit": unit, "source": src}
    row.update(_tr(ctx, key) if src == "tr" else _bn(key) if src == "bn" else _fx(key))
    return row


def quotes(ctx):
    """Every item at once, in parallel. Whatever isn't back within DEADLINE seconds shows its last reading
    (kept on disk, so even right after a restart) and is filled in by the next refresh."""
    items, good = _load(ctx), _good_map(ctx)
    jobs = {i: _pool.submit(_quote, ctx, i) for i in items}
    wait(jobs.values(), timeout=DEADLINE)
    out, changed = [], False
    for i in items:
        name, detail, src, key, unit, group = _info(i)
        f = jobs[i]
        if f.done() and f.exception() is None:
            row = f.result()
            with _lock:
                good[i] = {**row, "at": time.strftime("%H:%M")}
            changed = True
        else:
            ex = f.exception() if f.done() else None
            why = ("still loading" if ex is None else str(ex) if isinstance(ex, LookupError) else _why(ex, src))
            old = good.get(i)
            row = ({**old, "stale": True, "why": why} if old else
                   {"id": i, "name": name, "detail": detail, "unit": unit, "source": src,
                    **({"loading": True} if ex is None else {"error": why})})
        out.append(row)
    if changed:
        try:
            _save_good(ctx)
        except OSError:
            pass
    return {"items": out, "time": time.strftime("%H:%M")}


def handle(action, payload, ctx):
    if action == "quotes":
        return quotes(ctx)
    if action == "catalog":
        mine = _load(ctx)
        return {"groups": [{"name": g, "items": [{"id": k, "name": v[0], "detail": v[1], "on": k in mine}
                                                for k, v in CATALOG.items() if v[5] == g]}
                           for g in ("Turkey", "World", "Crypto")], "mine": mine}
    if action == "set":
        items = [i for i in (payload.get("items") or []) if isinstance(i, str) and _info(i)]
        _save(ctx, list(dict.fromkeys(items))[:16])
        return quotes(ctx)
    if action == "add_custom":
        kind, code = payload.get("kind"), str(payload.get("code") or "").upper().replace(" ", "")
        if kind == "fx":
            m = re.fullmatch(r"([A-Z]{3})[/\-]?([A-Z]{3})", code)
            if not m:
                raise ValueError("write two currency codes, like USD/TRY or EUR/JPY")
            item = f"fx:{m.group(1)}/{m.group(2)}"
            name, detail, src, key, *_ = _info(item)
            try:
                _tr(ctx, key) if src == "tr" else _fx(key)
            except Exception:
                raise ValueError(f"no rate found for {m.group(1)}/{m.group(2)}")
        else:
            m = re.fullmatch(r"([A-Z0-9]{2,12})", code)
            if not m:
                raise ValueError("write a coin's short code, like BTC or AVAX")
            item = f"bn:{m.group(1)}USDT"
            try:
                _bn(m.group(1) + "USDT")
            except Exception:
                raise ValueError(f"Binance doesn't list {m.group(1)} against the dollar")
        mine = _load(ctx)
        if item not in mine:
            mine.append(item)
        _save(ctx, mine[:16])
        return quotes(ctx)
    raise ValueError("unknown action")
