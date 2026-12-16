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

REGIONS = [("us", "US", 500), ("il", "IL", 300), ("gb", "GB", 120), ("de", "DE", 100), ("fr", "FR", 100),
           ("jp", "JP", 150), ("hk", "HK", 100), ("in", "IN", 100), ("ca", "CA", 100)]
CHUNK = 100
MAX_U_BARS = 300


def r4(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return float(f"{x:.5g}")


def screen_region(region: str, want: int) -> list[dict]:
    import yfinance as yf
    from yfinance import EquityQuery
    q = EquityQuery("and", [EquityQuery("eq", ["region", region]), EquityQuery("gt", ["intradaymarketcap", 2e8])])
    out, off = [], 0
    while len(out) < want:
        size = min(250, want - len(out))
        try:
            res = yf.screen(q, sortField="intradaymarketcap", sortAsc=False, size=size, offset=off)
        except Exception as e:
            print(f"screen {region} failed at {off}: {e}")
            break
        quotes = (res or {}).get("quotes", [])
        if not quotes:
            break
        out += quotes
        off += len(quotes)
        if len(quotes) < size:
            break
        time.sleep(0.5)
    return out


def build_universe(core: list) -> list[dict]:
    """core: page COMPANIES [t, name, sector, ex]. They stay first and keep their own data (all.json)."""
    seen = {c[0] for c in core}
    uni = []
    for region, cc, want in REGIONS:
        rows = screen_region(region, want)
        n0 = len(uni)
        for q in rows:
            t = q.get("symbol")
            if not t or t in seen or q.get("quoteType", "EQUITY") != "EQUITY":
                continue
            seen.add(t)
            uni.append({"t": t, "n": (q.get("longName") or q.get("shortName") or t)[:60], "s": q.get("sector") or "",
                        "c": cc, "x": q.get("fullExchangeName") or q.get("exchange") or "",
                        "p": r4(q.get("regularMarketPrice")), "ch": r4(q.get("regularMarketChangePercent"))})
        print(f"universe {cc}: {len(uni) - n0} companies")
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
            with open(os.path.join(outdir, "u", f"{k}.json"), "w", encoding="utf-8") as f:
                json.dump({"tickers": data}, f, ensure_ascii=False, separators=(",", ":"))
            files += 1
            print(f"chunk {k}: {len(data)}/{len(part)} with prices")
    uni[:] = [u for u in uni if u.get("k")]
    with open(os.path.join(outdir, "universe.json"), "w", encoding="utf-8") as f:
        json.dump(uni, f, ensure_ascii=False, separators=(",", ":"))
    print(f"universe: {len(uni)} companies in {files} chunk files")
