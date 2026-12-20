"""Finance: currencies, gold, crypto and Borsa Istanbul. No account or key.
Sources: Truncgil (Turkish lira rates, gold, BIST 100), Binance (crypto, live) and
Frankfurter (the European Central Bank's daily reference rates). Read-only."""
import json
import os
import re
import threading
import time
import urllib.request

UA = {"User-Agent": "EdgeDeck-finance"}
TRUNCGIL = "https://finans.truncgil.com/v4/today.json"
BINANCE = "https://api.binance.com/api/v3"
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


def _get(url, timeout=10):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read())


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
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _tr_all():
    return _cached("tr", 60, lambda: _get(TRUNCGIL))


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
        with open(path + ".tmp", "w") as f:
            json.dump(h, f)
        os.replace(path + ".tmp", path)
    return [p[1] for p in pts if now - p[0] < 24 * 3600]


def _tr(ctx, key):
    d = _tr_all().get(key)
    if not isinstance(d, dict):
        raise LookupError(f"{key} isn't listed by the source")
    price = _num(d.get("Selling")) or _num(d.get("Buying"))
    if not price:
        raise LookupError("no price right now")
    spark, span = _history(ctx, key, price), "today"
    if re.fullmatch(r"[A-Z]{3}", key):  # currencies: the ECB's last 30 days draw a better line than our own samples
        try:
            spark, span = _fx(f"{key}/TRY")["spark"] + [price], "30 days"
        except Exception:
            pass
    return {"price": price, "change": _num(d.get("Change")), "spark": spark, "span": span, "change_when": "today"}


def _bn(symbol):
    def fetch():
        t = _get(f"{BINANCE}/ticker/24hr?symbol={symbol}")
        k = _get(f"{BINANCE}/klines?symbol={symbol}&interval=1h&limit=24")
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


def quotes(ctx):
    items, out = _load(ctx), []
    for i in items:
        name, detail, src, key, unit, group = _info(i)
        row = {"id": i, "name": name, "detail": detail, "unit": unit, "source": src}
        try:
            row.update(_tr(ctx, key) if src == "tr" else _bn(key) if src == "bn" else _fx(key))
        except Exception as ex:
            row["error"] = str(ex) if isinstance(ex, LookupError) else "can't reach the price source"
        out.append(row)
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
