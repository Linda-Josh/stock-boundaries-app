"""
Build the company universe for the Stock Boundaries page: the largest companies of several countries
(Yahoo Finance screener, sorted by market value), with hourly prices split into chunk files.

Writes (next to OUT given by export_data):
  data/universe.json        [{t, n, s, c, x, k, p, ch}]  ticker, name, sector, country, exchange, chunk, price, change %
  data/u/<chunk>.json       {"tickers": {T: {"b": [[ts,o,h,l,c],...], "n": [...statements...]}}}
"""
import json
import math
import os
import time

import pandas as pd

# Official exchange sources (no encyclopedias):
#   US     - Nasdaq Trader symbol directory: every company listed on Nasdaq, NYSE, NYSE American (updated daily by Nasdaq)
#   Israel - Tel Aviv Stock Exchange "Market Data - Shares" list (tase_official.json, exported from market.tase.co.il)
#   India  - National Stock Exchange of India, NIFTY 500 constituents
US_FILES = ["https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
            "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"]
NSE_FILE = "https://archives.nseindia.com/content/indices/ind_nifty500list.csv"
SKIP_WORDS = (" warrant", " right", " unit", " units", "preferred", " notes", "debenture", "% ", " depositary share")
CHUNK = 100
MAX_U_BARS = 200


def r4(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return float(f"{x:.5g}")


def _get(url):
    import requests
    return requests.get(url, headers={"User-Agent": "Mozilla/5.0 (StockBoundaries)", "Accept": "*/*"}, timeout=40).text


def us_companies():
    out = []
    for url in US_FILES:
        try:
            lines = _get(url).splitlines()
        except Exception as e:
            print(f"US list {url} failed: {e}")
            continue
        head = lines[0].split("|")
        ix = {h.strip(): i for i, h in enumerate(head)}
        sym = ix.get("Symbol", ix.get("ACT Symbol"))
        exch = ix.get("Exchange")
        for ln in lines[1:]:
            p = ln.split("|")
            if len(p) < len(head) or ln.startswith("File Creation Time"):
                continue
            name = p[ix["Security Name"]]
            if p[ix["ETF"]] == "Y" or p[ix["Test Issue"]] == "Y" or any(w in name.lower() for w in SKIP_WORDS):
                continue
            t = p[sym].strip().replace(".", "-").replace("$", "-P")
            if not t or "-P" in t:
                continue
            x = {"A": "NYSE American", "N": "NYSE", "P": "NYSE Arca", "Z": "Cboe", "V": "IEX"}.get(p[exch], p[exch]) if exch is not None else "Nasdaq"
            import re
            nm = re.sub(r"\s+(New\s+)?(Common Stock|Ordinary Shares?|Class [A-C] (Common Stock|Ordinary Shares?)|Common Shares?)\b.*$", "", name.split(" - ")[0]).strip()
            out.append({"t": t, "n": (nm or name)[:60], "s": "", "c": "US", "x": x})
    return out


def tase_companies():
    here = os.path.dirname(os.path.abspath(__file__))
    d = json.load(open(os.path.join(here, "tase_official.json"), encoding="utf-8"))
    return [{"t": r["s"] + ".TA", "n": r["n"].title(), "s": "", "c": "IL", "x": "TASE"} for r in d["shares"]]


def nse_companies():
    import csv
    import io
    try:
        rows = list(csv.DictReader(io.StringIO(_get(NSE_FILE))))
    except Exception as e:
        print(f"NSE list failed: {e}")
        return []
    return [{"t": r["Symbol"].strip() + ".NS", "n": r["Company Name"].strip()[:60], "s": r.get("Industry", "").strip(),
             "c": "IN", "x": "NSE"} for r in rows if r.get("Symbol")]


CORE_X: dict = {}


def build_universe(core: list) -> list[dict]:
    """core: page COMPANIES [t, name, sector, ex]. They stay first and keep their own data (all.json)."""
    seen = {c[0] for c in core}
    CORE_X.clear()
    uni = []
    for label, fn in (("US (Nasdaq Trader)", us_companies), ("Israel (TASE)", tase_companies), ("India (NSE)", nse_companies)):
        n0 = len(uni)
        try:
            for u in fn():
                if u["t"] in seen and u["t"] not in CORE_X and any(c[0] == u["t"] for c in core):
                    CORE_X[u["t"]] = u["x"]  # the exchange of the app's main companies (e.g. NVDA -> Nasdaq)
                if u["t"] not in seen:
                    seen.add(u["t"])
                    uni.append({**u, "p": None, "ch": None})
        except Exception as e:
            print(f"{label} failed: {e}")
        print(f"universe {label}: {len(uni) - n0} companies")
    return uni


def hourly_chunks(uni: list[dict], outdir: str, statements_for=None, st=None):
    import yfinance as yf
    os.makedirs(os.path.join(outdir, "u"), exist_ok=True)
    by_c = {}
    for u in uni:
        by_c.setdefault(u["c"], []).append(u)
    files = 0
    for cc, items in by_c.items():
        for i in range(0, len(items), CHUNK):
            part = items[i:i + CHUNK]
            k = f"{cc}{i // CHUNK + 1}"
            syms = [u["t"] for u in part]
            data = {}
            try:
                df = yf.download(syms, period="60d", interval="1h", group_by="ticker", auto_adjust=False,
                                 threads=True, progress=False)
            except Exception as e:
                print(f"download {k} failed: {e}")
                df = None
            for u in part:
                u["k"] = k
                bars = []
                try:
                    d = df[u["t"]] if df is not None and len(syms) > 1 else df
                    d = d.dropna(subset=["Open", "High", "Low", "Close"]).tail(MAX_U_BARS)
                    for ts, r in d.iterrows():
                        ts = pd.Timestamp(ts)
                        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                        bars.append([int(ts.timestamp()), r4(r["Open"]), r4(r["High"]), r4(r["Low"]), r4(r["Close"])])
                except Exception:
                    pass
                news = []
                if statements_for and st is not None:
                    try:
                        ex = "TASE" if u["t"].endswith(".TA") else u["c"]
                        news = statements_for(st, u["t"], u["n"], u["s"], ex)
                    except Exception:
                        news = []
                if bars:
                    data[u["t"]] = {"b": bars, "n": news}
                    if len(bars) > 1:
                        u["p"] = bars[-1][4]
                        day = [b for b in bars if b[0] <= bars[-1][0] - 20 * 3600]
                        ref = (day[-1] if day else bars[0])[4]
                        u["ch"] = round((bars[-1][4] / ref - 1) * 100, 2) if ref else None
            with open(os.path.join(outdir, "u", f"{k}.json"), "w", encoding="utf-8") as f:
                json.dump({"tickers": data}, f, ensure_ascii=False, separators=(",", ":"))
            files += 1
            print(f"chunk {k}: {len(data)}/{len(part)} with prices")
    uni[:] = [u for u in uni if u.get("k")]
    with open(os.path.join(outdir, "universe.json"), "w", encoding="utf-8") as f:
        json.dump(uni + [{"t": t, "x": x, "core": 1} for t, x in CORE_X.items()], f, ensure_ascii=False, separators=(",", ":"))
    print(f"universe: {len(uni)} companies in {files} chunk files")


def daily_chunks(uni: list[dict], outdir: str, max_age_h: float = 20):
    """1 year of daily candles for every company, in the same chunks as the hourly prices (data/u1d/<chunk>.json).
    Rebuilt at most once a day (daily candles change once a day)."""
    import time
    import yfinance as yf
    d1dir = os.path.join(outdir, "u1d")
    os.makedirs(d1dir, exist_ok=True)
    stamp = os.path.join(d1dir, "built.txt")
    try:
        if time.time() - float(open(stamp).read().strip()) < max_age_h * 3600 and os.path.exists(os.path.join(d1dir, "US1.json")):
            # between the daily rebuilds: redo the last few days from the hourly candles, so today is always there
            n = 0
            for f in os.listdir(d1dir):
                if not f.endswith(".json"):
                    continue
                fp = os.path.join(d1dir, f)
                try:
                    data = json.load(open(fp, encoding="utf-8"))["tickers"]
                except Exception:
                    continue
                _refresh_recent(data, os.path.join(outdir, "u", f))
                with open(fp, "w", encoding="utf-8") as fh:
                    json.dump({"tickers": data}, fh, separators=(",", ":"))
                n += 1
            print(f"daily chunks: kept, newest days refreshed from the hourly candles in {n} files")
            return
    except Exception:
        pass
    by_k = {}
    for u in uni:
        if u.get("k") and not u.get("core"):
            by_k.setdefault(u["k"], []).append(u["t"])
    for k, syms in by_k.items():
        data = {}
        try:
            df = yf.download(syms, period="1y", interval="1d", group_by="ticker", auto_adjust=False, threads=True, progress=False)
        except Exception as e:
            print(f"daily {k} failed: {e}")
            df = None
        for t in syms:
            try:
                d = df[t] if df is not None and len(syms) > 1 else df
                d = d.dropna(subset=["Open", "High", "Low", "Close"])
                rows = []
                for ts, r in d.iterrows():
                    ts = pd.Timestamp(ts)
                    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                    rows.append([int(ts.timestamp()), r4(r["Open"]), r4(r["High"]), r4(r["Low"]), r4(r["Close"])])
                if len(rows) >= 20:
                    data[t] = rows
            except Exception:
                pass
        _add_recent_days(data, os.path.join(outdir, "u", f"{k}.json"))
        with open(os.path.join(d1dir, f"{k}.json"), "w", encoding="utf-8") as f:
            json.dump({"tickers": data}, f, separators=(",", ":"))
        print(f"daily {k}: {len(data)}/{len(syms)}")
    with open(stamp, "w") as f:
        f.write(str(time.time()))


def tz_hours(t: str) -> float:
    """Exchange time zone (standard time) - daily candles are stamped at the exchange's local midnight."""
    t = t.upper()
    if t.endswith(".TA"):
        return 2.0
    if t.endswith(".NS") or t.endswith(".BO"):
        return 5.5
    return -5.0


def local_day(ts: int, t: str):
    """Trading day of a candle in the exchange's own time zone (+1 h covers summer time)."""
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts + (tz_hours(t) + 1) * 3600, timezone.utc).date()


def day_stamp(d, t: str) -> int:
    """Local midnight of trading day d, as a unix time (how Yahoo stamps daily candles)."""
    from datetime import datetime, timezone
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() - tz_hours(t) * 3600)


def _refresh_recent(data: dict, hourly_file: str, days: int = 4):
    """Drop the last few days and rebuild them from the hourly candles (only where hourly candles exist)."""
    import time
    try:
        hourly = json.load(open(hourly_file, encoding="utf-8"))["tickers"]
    except Exception:
        return
    cut = time.time() - days * 86400
    for t, rows in data.items():
        hb = (hourly.get(t) or {}).get("b") or []
        if not hb or not rows or hb[0][0] > cut:
            continue
        while len(rows) > 20 and rows[-1][0] >= cut:
            rows.pop()
    _add_recent_days(data, hourly_file)


def _add_recent_days(data: dict, hourly_file: str):
    """Yahoo's daily history can lag a day or two: build the newest days from the hourly candles.
    Days are counted in the exchange's own time zone (a Tel Aviv day starts at 22:00 UTC the evening before)."""
    try:
        hourly = json.load(open(hourly_file, encoding="utf-8"))["tickers"]
    except Exception:
        return
    for t, rows in data.items():
        hb = (hourly.get(t) or {}).get("b") or []
        if not rows or not hb:
            continue
        last_day = local_day(rows[-1][0], t)
        extra = {}
        for ts, o, h, l, c in hb:
            d = local_day(ts, t)
            if d <= last_day:
                continue
            x = extra.get(d)
            if x is None:
                extra[d] = [day_stamp(d, t), o, h, l, c]
            else:
                x[2], x[3], x[4] = max(x[2], h), min(x[3], l), c
        rows += [extra[d] for d in sorted(extra)]
