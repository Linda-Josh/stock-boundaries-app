"""
Stock Boundaries NEWS AGENT - runs every 15 minutes, day and night, weekends too (GitHub Actions).

Writes data/live.json:
  updated : when the agent ran (UTC)
  tickers : {ticker: [news rows]}  fresh company news + statements + world news + weather, for every core company
  general : [news rows]            market-wide posts and statements, shown on every other company
  posts   : [news rows]            latest posts / statements by important people (all of them, newest first)
  weather : [news rows]            latest weather items that move energy / utilities / farm prices
  sources : {name: count}          how many items each source gave this run (so a dead source is visible)

The page reads live.json every few minutes and merges it with the price data, so headlines keep coming
while the market is closed (night, weekends) and show up on the chart as soon as prices move again.
Row format is the same as all.json: {d, title, src, url, cat, s, imp, out}
"""
import json
import os
import sys
from datetime import datetime, timezone

import re

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
if len(sys.argv) < 2:
    sys.argv.append(os.path.join(HERE, "engine.js"))
import core  # noqa: E402
import export_data as ex  # noqa: E402

OUT = os.path.join(HERE, "data", "live.json")
UA = {"User-Agent": "StockBoundaries/1.0 (github.com/Linda-Josh/stock-boundaries-app)"}
SRC = {}


def count(name, n):
    SRC[name] = SRC.get(name, 0) + n


def rss(url, who, scope, limit=25, official=False):
    """Posts / press releases straight from the source's own feed."""
    import feedparser
    import requests
    from email.utils import parsedate_to_datetime
    try:
        r = requests.get(url, headers=UA, timeout=15)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
    except Exception as e:
        print(f"{who} feed failed: {e}")
        count(who, 0)
        return []
    rows = []
    for e in feed.entries[:limit]:
        try:
            ts = pd.Timestamp(parsedate_to_datetime(e.published))
        except Exception:
            continue
        title = (getattr(e, "title", "") or "").strip()
        body = re.sub(r"<[^>]+>", " ", getattr(e, "summary", "") or "")
        body = re.sub(r"\s+", " ", body).strip()
        # Truth Social posts have no title: the post text is the headline
        if not title or title.lower().startswith("[no title]") or len(title) < 12:
            title = body
        if not title or title.lower().startswith("rt @"):
            continue
        s_, imp, kw = core.sentiment(title + ". " + body[:300])
        s_ = ex.policy_tone(title, s_)
        rows.append({"time": ts, "title": title[:240], "source": f"{who} · {'official' if official else 'post'}",
                     "url": getattr(e, "link", ""), "who": who, "scope": scope, "score": s_,
                     "impact": max(imp, 2), "cat": "statement"})
    count(who, len(rows))
    return rows


# Posts straight from the people / institutions (their own feeds); the news-based search in export_data adds the rest.
DIRECT_FEEDS = [
    ("Trump", "https://trumpstruth.org/feed", ["all"], False),                           # archive of his Truth Social posts
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", ["all"], True),
    ("White House", "https://www.whitehouse.gov/news/feed/", ["all"], True),
]


def statements_now():
    rows = []
    for who, url, scope, off in DIRECT_FEEDS:
        rows += rss(url, who, scope, official=off)
    st = ex.statements()                                   # Google News reports of what important people said
    count("News reports of statements", 0 if st is None else len(st))
    df = pd.DataFrame(rows)
    if not df.empty:
        df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
        st = pd.concat([df, st], ignore_index=True) if st is not None and not st.empty else df
    if st is None or st.empty:
        return st
    st["key"] = st["title"].str.lower().str.replace(r"\W+", "", regex=True).str[:80]
    return st.drop_duplicates("key").sort_values("time", ascending=False).reset_index(drop=True)


# ---------- weather that moves prices ----------
def _om(lat, lon, daily, days=7):
    import requests
    r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=12, params={
        "latitude": lat, "longitude": lon, "daily": daily, "forecast_days": days, "timezone": "UTC"})
    r.raise_for_status()
    return r.json()["daily"]


def weather_rows():
    """Weather items for oil, gas, power and farm prices (Open-Meteo forecasts + US National Weather Service alerts)."""
    import requests
    now = pd.Timestamp.now(tz="UTC")
    rows = []
    base = core.weather_items("Energy")                    # US Northeast cold, Gulf coast wind
    if base is not None and not base.empty:
        rows += base.to_dict("records")
    try:   # Europe cold -> natural gas demand
        t = [v for v in _om(51.92, 4.48, "temperature_2m_mean")["temperature_2m_mean"] if v is not None]
        avg = sum(t) / len(t)
        normal = [3.5, 3.8, 6.5, 9.5, 13.5, 16, 18, 18, 15, 11, 7, 4.5][now.month - 1]
        d = avg - normal
        rows.append({"time": now, "title": f"Northwest Europe (Rotterdam) next 7 days: {avg:.1f}°C, {abs(d):.1f}°C "
                     f"{'colder' if d < 0 else 'warmer'} than normal ({'more' if d < 0 else 'less'} gas demand)",
                     "source": "Open-Meteo forecast", "url": "https://open-meteo.com/", "score": float(max(-1, min(1, -d / 6))),
                     "impact": 1.0, "cat": "weather", "sec": ["Energy"]})
    except Exception as e:
        print("weather Europe failed:", e)
    try:   # US Corn Belt: heat / drought or heavy rain -> grain prices
        w = _om(41.6, -93.6, "temperature_2m_max,precipitation_sum")
        tmax = max(v for v in w["temperature_2m_max"] if v is not None)
        rain = sum(v or 0 for v in w["precipitation_sum"])
        if 5 <= now.month <= 9:
            dry = tmax >= 33 and rain < 10
            rows.append({"time": now, "title": f"US Corn Belt next 7 days: max {tmax:.0f}°C, rain {rain:.0f} mm"
                         + (" - hot and dry, crop stress" if dry else " - normal growing weather"),
                         "source": "Open-Meteo forecast", "url": "https://open-meteo.com/", "score": 0.5 if dry else 0.0,
                         "impact": 2.0 if dry else 1.0, "cat": "weather", "sec": ["Agriculture"]})
    except Exception as e:
        print("weather Corn Belt failed:", e)
    try:   # official storm / hurricane / freeze alerts in the oil & gas states
        r = requests.get("https://api.weather.gov/alerts/active", headers=UA, timeout=15,
                         params={"area": "TX,LA,MS,AL,OK", "status": "actual"})
        r.raise_for_status()
        BIG = ("Hurricane", "Tropical Storm", "Storm Surge", "Winter Storm", "Ice Storm", "Hard Freeze", "Extreme Cold", "Blizzard")
        seen = set()
        for f in r.json().get("features", []):
            p = f.get("properties", {})
            ev = p.get("event", "")
            if not any(b in ev for b in BIG) or ev in seen:
                continue
            seen.add(ev)
            area = (p.get("areaDesc") or "")[:80]
            rows.append({"time": pd.Timestamp(p.get("sent") or now), "title": f"US weather alert: {ev} - {area}"
                         " (risk to oil & gas output, refineries)", "source": "US National Weather Service",
                         "url": "https://www.weather.gov/", "score": 0.6, "impact": 3.0, "cat": "weather", "sec": ["Energy"]})
    except Exception as e:
        print("weather alerts failed:", e)
    count("Weather", len(rows))
    df = pd.DataFrame(rows)
    if not df.empty:
        df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
    return df


def main():
    cos = ex.companies()
    ST = statements_now()
    WX = weather_rows()
    wx_rows = ex.news_rows(WX, "weather", 12)
    world, out = {}, {}
    for t, name, sec, exch in cos:
        n = []
        try:
            c = core.fetch_news(t, name)
            count("Company news (Yahoo + Google)", len(c))
            n += ex.news_rows(c, "company", 25)
        except Exception as e:
            print(f"{t}: news failed {e}")
        n += ex.statements_for(ST, t, name, sec, exch)
        cs = ex.SECTOR_MAP.get(sec, "")
        if cs not in world:
            try:
                world[cs] = ex.news_rows(core.world_news(cs), "world", 15)
            except Exception as e:
                print(f"{cs}: world news failed {e}")
                world[cs] = []
        n += world[cs]
        if cs in core.WEATHER_SECTORS or sec == "Energy":
            n += wx_rows
        if n:
            sp = core.news_spread(pd.DataFrame([{"title": x["title"], "source": x["src"]} for x in n]))
            for x, outs in zip(n, sp["outlets"]):
                x["out"] = [o for o in str(outs).split(", ") if o][:12]
        out[t] = n
    general = []
    if ST is not None and not ST.empty:
        low = ST["title"].str.lower()
        gen = ST[ST["scope"].apply(lambda sc: "all" in sc) & low.apply(lambda x: any(w in x for w in ex.GENERAL_WORDS))]
        general = ex.news_rows(gen, "statement", 25)
    data = {"updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "tickers": out, "general": general,
            "posts": ex.news_rows(ST, "statement", 40) if ST is not None else [], "weather": wx_rows, "sources": SRC}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"news agent: {sum(len(v) for v in out.values())} items for {len(out)} companies, {len(general)} market-wide, "
          f"{len(data['posts'])} posts, {len(wx_rows)} weather -> {OUT} ({os.path.getsize(OUT)//1024} KB)")
    print("sources:", SRC)


if __name__ == "__main__":
    main()
