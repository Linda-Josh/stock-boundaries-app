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

# Main stock indexes of each country (Wikipedia lists), Yahoo Finance symbols for prices
INDEXES = [
    ("US", "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "", ["Symbol"], ["Security"]),
    ("US", "https://en.wikipedia.org/wiki/Nasdaq-100", "", ["Ticker", "Symbol"], ["Company", "Security"]),
    ("IL", "https://en.wikipedia.org/wiki/TA-125_Index", ".TA", ["Symbol"], ["Name"]),
    ("GB", "https://en.wikipedia.org/wiki/FTSE_100_Index", ".L", ["Ticker", "EPIC"], ["Company"]),
    ("DE", "https://en.wikipedia.org/wiki/DAX", ".DE", ["Ticker"], ["Company"]),
    ("FR", "https://en.wikipedia.org/wiki/CAC_40", ".PA", ["Ticker"], ["Company"]),
    ("IN", "https://en.wikipedia.org/wiki/NIFTY_50", ".NS", ["Symbol"], ["Company name", "Company Name", "Company"]),
    ("CA", "https://en.wikipedia.org/wiki/S%26P/TSX_60", ".TO", ["Symbol"], ["Company"]),
    ("HK", "https://en.wikipedia.org/wiki/Hang_Seng_Index", ".HK", ["Ticker", "Stock code", "Code"], ["Name", "Company"]),
]
CHUNK = 100
MAX_U_BARS = 300


def r4(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return float(f"{x:.5g}")


def _tables(url):
    import io
    import requests
    html = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (StockBoundaries; +https://github.com/Linda-Josh)"}, timeout=30).text
    return pd.read_html(io.StringIO(html))


def _col(df, names):
    cols = {str(c).split("[")[0].strip().lower(): c for c in df.columns}
    for n in names:
        if n.lower() in cols:
            return cols[n.lower()]
    return None


def _sym(raw, cc, suffix):
    t = str(raw).strip().upper()
    if ":" in t:
        t = t.split(":")[-1].strip()
    t = t.replace(" ", "")
    if cc == "HK":
        d = "".join(ch for ch in t if ch.isdigit())
        return (d.zfill(4) + ".HK") if d else None
    if cc == "US":
        return t.replace(".", "-") or None
    t = t.rstrip(".")
    if suffix and t.endswith(suffix.upper()):
        return t
    if cc in ("GB", "CA"):
        t = t.replace(".", "-")
    return (t + suffix) if t else None


def build_universe(core: list) -> list[dict]:
    """core: page COMPANIES [t, name, sector, ex]. They stay first and keep their own data (all.json)."""
    seen = {c[0] for c in core}
    uni = []
    for cc, url, suffix, sym_cols, name_cols in INDEXES:
        n0 = len(uni)
        try:
            tables = _tables(url)
        except Exception as e:
            print(f"list {url} failed: {e}")
            continue
        best = None
        for df in tables:
            sc, nc = _col(df, sym_cols), _col(df, name_cols)
            if sc is not None and nc is not None and len(df) >= 20 and (best is None or len(df) > len(best[0])):
                best = (df, sc, nc)
        if not best:
            print(f"list {url}: no constituents table")
            continue
        df, sc, nc = best
        secc = next((c for c in df.columns if any(w in str(c).lower() for w in ("sector", "industry"))), None)
        for _, r in df.iterrows():
            t = _sym(r[sc], cc, suffix)
            if not t or t in seen or t.startswith("NAN"):
                continue
            seen.add(t)
            uni.append({"t": t, "n": str(r[nc])[:60], "s": (str(r[secc])[:40] if secc is not None and str(r[secc]) != "nan" else ""),
                        "c": cc, "x": "", "p": None, "ch": None})
        print(f"universe {cc} from {url.split('/')[-1]}: {len(uni) - n0} companies")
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
        json.dump(uni, f, ensure_ascii=False, separators=(",", ":"))
    print(f"universe: {len(uni)} companies in {files} chunk files")
