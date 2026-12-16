"""
Export REAL market data for the Stock Boundaries page.

Writes data/all.json with, for every company listed in the page (web-page/engine.js):
  b : hourly candles  [unix_seconds, open, high, low, close]  (last ~60 days, Yahoo Finance)
  n : news headlines  {d, title, src, url, cat, s, imp, out}   (Yahoo + Google News, world news by sector, weather)

Run:  python export_data.py [path/to/engine.js]
"""
import json
import math
import os
import re
import sys
from datetime import datetime, timezone

import pandas as pd

import core

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "web-page", "engine.js")
OUT = os.path.join(HERE, "data", "all.json")
MAX_BARS = 520
MAX_M1 = 900
NEWS_DAYS = 30

# page sector -> sector topics used for world news (core.SECTOR_TOPICS)
SECTOR_MAP = {"Semiconductors": "Technology", "Technology": "Technology", "Consumer": "Consumer Cyclical",
              "Automotive": "Consumer Cyclical", "Media": "Communication Services", "Banks": "Financial Services",
              "Energy": "Energy", "Healthcare": "Healthcare", "Defense": "Industrials",
              "Materials": "Basic Materials", "Telecom": "Communication Services", "Real estate": "Real Estate"}


# Market-moving people: who, Google News query, which companies it concerns ("all", a page sector, or an exchange)
STATEMENT_SOURCES = [
    ("Trump", '"Trump" ("Truth Social" OR posted OR says) (tariffs OR stocks OR oil OR market OR economy OR chips OR Fed)', ["all"]),
    ("Federal Reserve", '"Fed chair" OR "Federal Reserve chair" says rates', ["all"]),
    ("US Treasury", '"Treasury Secretary" says economy OR tariffs OR markets', ["all"]),
    ("US Commerce Dept.", '"Commerce Secretary" chips OR tariffs OR export', ["Semiconductors", "Technology"]),
    ("OPEC / Saudi Arabia", 'OPEC OR "Saudi energy minister" says oil output', ["Energy"]),
    ("Bank of Israel", '"Bank of Israel" governor says', ["TASE"]),
    ("Israel government", 'Israel ("finance minister" OR "prime minister") says economy OR budget OR shekel', ["TASE"]),
    ("Elon Musk", '"Elon Musk" posts OR says', ["TSLA"]),
    ("Jensen Huang", '"Jensen Huang" says', ["NVDA", "Semiconductors"]),
]
SECTOR_WORDS = {"Semiconductors": ["chip", "semiconductor", "nvidia", "ai "], "Technology": ["tech", "ai ", "software", "chip"],
                "Energy": ["oil", "crude", "opec", "gas", "energy"], "Banks": ["bank", "rate", "fed", "lending"],
                "Healthcare": ["drug", "pharma", "fda", "health"], "Consumer": ["tariff", "consumer", "retail"],
                "Automotive": ["car", "auto", "ev ", "tariff"], "Defense": ["defense", "military", "war"],
                "Materials": ["fertilizer", "potash", "mining", "commodit"], "Media": ["media", "streaming"],
                "Telecom": ["telecom", "5g"]}


# whole-market words: a statement with these moves every stock, not only one sector
GENERAL_WORDS = ["stock market", "stocks", "economy", "recession", "inflation", "interest rate", "rates", "tariffs on all",
                 "dow", "s&p", "wall street", "war ", "shutdown", "jobs report", "fed "]


# policy words: what a statement means for stock prices (headline sentiment alone misses most of these)
POLICY_POS = ["export more", "willing to export", "lift ban", "lifts ban", "eases", "ease restrictions", "approve", "approves",
              "trade deal", "deal with", "agreement", "truce", "pause tariffs", "delay tariffs", "exempt", "exemption",
              "rate cut", "cut rates", "cuts rates", "lower rates", "lowering rates", "stimulus", "tax cut", "boost",
              "support", "invest", "investment", "record", "strong demand", "output cut", "cut output", "cuts output"]
POLICY_NEG = ["tariff", "ban ", "bans", "restrict", "curb", "sanction", "hike", "raise rates", "higher rates", "higher for longer", "no rush to cut", "probe",
              "investigat", "threat", "threaten", "halt", "block", "crackdown", "shutdown", "recession", "slowdown",
              "raise output", "boost output", "increase output", "weak demand", "warns", "warning", "fine "]
UNDO = ["pause", "delay", "exempt", "lift", "remove", "cut tariffs", "lower tariffs", "drop"]


def policy_tone(title, base):
    t = " " + title.lower() + " "
    p = sum(1 for w in POLICY_POS if w in t)
    n = sum(1 for w in POLICY_NEG if w in t)
    if n and any(u in t for u in UNDO) and "tariff" in t:
        p, n = p + 1, n - 1           # "pause tariffs", "cut tariffs" are good news for stocks
    return max(-1.0, min(1.0, base + 0.35 * (p - n)))


def statements():
    """Statements and posts by market-moving people, as reported in the news (minutes after they appear)."""
    rows = []
    for who, q, scope in STATEMENT_SOURCES:
        try:
            for it in core._google_news(q + " when:30d", 60):
                s_, imp, kw = core.sentiment(it["title"])
                s_ = policy_tone(it["title"], s_)
                rows.append({**it, "who": who, "scope": scope, "score": s_, "impact": max(imp, 2), "cat": "statement"})
        except Exception as e:
            print(f"statements {who}: {e}")
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
    df["source"] = df["who"] + " · " + df["source"].astype(str)
    return df.drop_duplicates("title").sort_values("time", ascending=False).reset_index(drop=True)


def statements_for(st, t, name, sec, ex):
    if st is None or st.empty:
        return []
    low = st["title"].str.lower()
    nm = (name or "").lower().split(" (")[0]
    mine = low.str.contains(t.split(".")[0].lower(), regex=False) | (low.str.contains(nm, regex=False) if len(nm) > 3 else False)
    words = SECTOR_WORDS.get(sec, [])
    topical = low.apply(lambda x: any(w in x for w in words)) if words else False
    scoped = st["scope"].apply(lambda sc: "all" in sc or t in sc or sec in sc or ("TASE" in sc and ex == "TASE"))
    general = low.apply(lambda x: any(w in x for w in GENERAL_WORDS))
    narrow = st["scope"].apply(lambda sc: "all" not in sc)          # e.g. OPEC -> energy, Bank of Israel -> TASE
    pick = st[mine | (scoped & topical) | (scoped & narrow) | (scoped & general)].copy()
    if pick.empty:
        return []
    # spread over the last weeks: at most 3 statements a day, so the chart shows how earlier statements moved the price
    pick["day"] = pd.to_datetime(pick["time"], utc=True, errors="coerce").dt.strftime("%Y-%m-%d")
    pick = pick.sort_values("time", ascending=False).groupby("day", sort=False).head(3)
    return news_rows(pick, "statement", 30)


def companies():
    src = open(ENGINE, encoding="utf-8").read()
    m = re.search(r"const COMPANIES=(\[.*?\]);", src, re.S)
    return json.loads(m.group(1))


def r4(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return float(f"{x:.5g}")


def official_closes(t):
    """Official daily closes (closing auction), keyed by exchange-local date."""
    import yfinance as yf
    try:
        d = yf.Ticker(t).history(period="3mo", interval="1d", auto_adjust=False)
    except Exception:
        return {}
    if d is None or d.empty:
        return {}
    out = {pd.Timestamp(ix).strftime("%Y-%m-%d"): float(r["Close"]) for ix, r in d.iterrows() if r["Close"] == r["Close"]}
    # the newest official close often reaches Yahoo's daily history late - take it from the quote
    try:
        q = yf.Ticker(t).info or {}
        p, ts = q.get("regularMarketPrice"), q.get("regularMarketTime")
        tz = q.get("exchangeTimezoneName") or "UTC"
        if p and ts and not core.market_open_hint(t):
            out[pd.Timestamp(ts, unit="s", tz="UTC").tz_convert(tz).strftime("%Y-%m-%d")] = float(p)
    except Exception as e:
        print(f"{t}: quote failed {e}")
    if t in ("NVDA", "LUMI.TA"):
        print(f"{t} official closes (last 3): {list(out.items())[-3:]}")
    return out


def bars_for(t):
    df = core.fetch_prices(t, "60d", "1h")
    if df is None or df.empty:
        return []
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).tail(MAX_BARS).copy()
    # last hourly candle of each finished day = the official close (like Yahoo / the exchange show)
    closes = official_closes(t)
    if closes:
        idx = pd.DatetimeIndex(df.index)
        local = idx if idx.tz is not None else idx.tz_localize("UTC")
        days = pd.Series(local.strftime("%Y-%m-%d"), index=df.index)
        today = local[-1].strftime("%Y-%m-%d")
        if t in ("NVDA", "LUMI.TA"):
            print(f"{t} hourly tz={idx.tz} last bars: {[(str(i), round(float(v),2)) for i, v in df['Close'].tail(2).items()]}")
        for day, grp in df.groupby(days.values):
            if day in closes and (day != today or not core.market_open_hint(t)):
                ix = grp.index[-1]
                c = closes[day]
                df.loc[ix, "Close"] = c
                df.loc[ix, "High"] = max(df.loc[ix, "High"], c)
                df.loc[ix, "Low"] = min(df.loc[ix, "Low"], c)
    out = []
    for ts, r in df.iterrows():
        ts = pd.Timestamp(ts)
        ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
        out.append([int(ts.timestamp()), r4(r["Open"]), r4(r["High"]), r4(r["Low"]), r4(r["Close"])])
    return out


def news_rows(df, cat=None, limit=30):
    if df is None or df.empty:
        return []
    df = df.copy()
    df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
    cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=NEWS_DAYS)
    df = df[df["time"] >= cutoff].sort_values("time", ascending=False).head(limit)
    rows = []
    for _, r in df.iterrows():
        url = str(r.get("url") or "")
        rows.append({"d": r["time"].strftime("%Y-%m-%dT%H"), "title": str(r["title"])[:240],
                     "src": str(r.get("source") or "")[:60], "url": url if url.startswith("https://") else "",
                     "cat": str(r.get("cat") or cat or "company"), "s": round(float(r.get("score") or 0), 3),
                     "imp": int(r.get("impact") or 1)})
    return rows


def main():
    cos = companies()
    world_cache, out, ok = {}, {}, 0
    ST = statements()
    print(f"statements: {0 if ST is None else len(ST)} from {len(STATEMENT_SOURCES)} sources")
    for t, name, sec, ex in cos:
        try:
            b = bars_for(t)
        except Exception as e:
            print(f"{t}: prices failed {e}")
            b = []
        n = []
        try:
            n += news_rows(core.fetch_news(t, name), "company", 25)
        except Exception as e:
            print(f"{t}: news failed {e}")
        try:
            n += statements_for(ST, t, name, sec, ex)
        except Exception as e:
            print(f"{t}: statements failed {e}")
        cs = SECTOR_MAP.get(sec, "")
        if cs not in world_cache:
            w = []
            try:
                w += news_rows(core.world_news(cs), "world", 15)
                w += news_rows(core.weather_items(cs), "weather", 6)
            except Exception as e:
                print(f"{cs}: world news failed {e}")
            world_cache[cs] = w
        n += world_cache[cs]
        # how widely each story spread: outlets that carried a similar headline
        if n:
            sp = core.news_spread(pd.DataFrame([{"title": x["title"], "source": x["src"]} for x in n]))
            for x, outs in zip(n, sp["outlets"]):
                x["out"] = [o for o in str(outs).split(", ") if o][:12]
        out[t] = {"b": b, "n": n}
        ok += bool(b)
        print(f"{t}: {len(b)} candles, {len(n)} news")
    # 1-minute candles, last 2 trading days (Yahoo keeps 1-minute data for about a week)
    m1 = {}
    for t, name, sec, ex in cos:
        try:
            df = core.fetch_prices(t, "2d", "1m")
            if df is None or df.empty:
                continue
            df = df.dropna(subset=["Open", "High", "Low", "Close"]).tail(MAX_M1)
            rows = []
            for ts, r in df.iterrows():
                ts = pd.Timestamp(ts)
                ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                rows.append([int(ts.timestamp()), r4(r["Open"]), r4(r["High"]), r4(r["Low"]), r4(r["Close"])])
            m1[t] = rows
        except Exception as e:
            print(f"{t}: 1-minute failed {e}")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(os.path.join(os.path.dirname(OUT), "m1.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tickers": m1}, f, separators=(",", ":"))
    print(f"1-minute candles: {len(m1)} companies")
    # daily candles, 2 years of history (official daily open / high / low / close)
    d1 = {}
    for t, name, sec, ex in cos:
        try:
            df = core.fetch_prices(t, "2y", "1d")
            if df is None or df.empty:
                continue
            rows = []
            for ts, r in df.dropna(subset=["Open", "High", "Low", "Close"]).iterrows():
                ts = pd.Timestamp(ts)
                ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
                rows.append([int(ts.timestamp()), r4(r["Open"]), r4(r["High"]), r4(r["Low"]), r4(r["Close"])])
            # Yahoo's daily history can lag a day: build the newest days from the hourly candles (last = official close)
            hb = (out.get(t) or {}).get("b") or []
            if rows and hb:
                last_day = datetime.fromtimestamp(rows[-1][0], timezone.utc).date()
                extra = {}
                for ts_, o, h, l, c in hb:
                    d = datetime.fromtimestamp(ts_, timezone.utc).date()
                    if d <= last_day:
                        continue
                    x = extra.get(d)
                    if x is None:
                        extra[d] = [rows[-1][0] + (d - last_day).days * 86400, o, h, l, c]
                    else:
                        x[2], x[3], x[4] = max(x[2], h), min(x[3], l), c
                rows += [extra[d] for d in sorted(extra)]
            d1[t] = rows
        except Exception as e:
            print(f"{t}: daily failed {e}")
    with open(os.path.join(os.path.dirname(OUT), "d1.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tickers": d1}, f, separators=(",", ":"))
    print(f"daily candles: {len(d1)} companies")
    # all large companies of several countries (prices + statements), only where SB_UNIVERSE is set (public website)
    if os.environ.get("SB_UNIVERSE"):
        try:
            import universe
            uni = universe.build_universe(cos)
            universe.hourly_chunks(uni, os.path.dirname(OUT), statements_for, ST)
            universe.daily_chunks(uni, os.path.dirname(OUT))
        except Exception as e:
            print("universe failed:", e)
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tickers": out}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {OUT}: {ok}/{len(cos)} companies with prices, {os.path.getsize(OUT)//1024} KB")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
