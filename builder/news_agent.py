"""
Stock Boundaries NEWS AGENT - runs every 15 minutes, day and night, weekends too (GitHub Actions).

Writes data/live.json:
  updated : when the agent ran (UTC)
  tickers : {ticker: [news rows]}  fresh company news + statements + world news + weather, for every core company
  general : [news rows]            market-wide posts and statements, shown on every other company
  posts   : [news rows]            latest posts / statements by important people (all of them, newest first)
  weather : [news rows]            latest weather items that move energy / utilities / farm prices
  sources : {name: count}          how many items each source gave this run (so a dead source is visible)
Also keeps data/nu/<chunk>.json: news + SEC filings for EVERY company of the stock list (rotating ~300 a run).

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


# ---------- official company filings (US SEC EDGAR): every 8-K / 6-K of every US-listed company ----------
SEC_UA = {"User-Agent": "StockBoundaries/1.0 " + os.environ.get("SEC_CONTACT", "(+https://linda-josh.github.io/stock-boundaries-app/)"), "Accept-Encoding": "gzip, deflate"}
ITEM_TONE = {"1.01": .2, "1.02": -.2, "1.03": -1, "2.01": .1, "2.02": 0, "2.03": -.1, "2.04": -.5, "2.05": -.3, "2.06": -.5,
             "3.01": -.7, "3.02": -.1, "4.01": -.3, "4.02": -.8, "5.01": 0, "5.02": -.1, "7.01": 0, "8.01": 0}
BIG_ITEMS = {"1.03", "2.02", "2.04", "3.01", "4.02", "2.01"}


def sec_filings(known):
    """Newest 8-K (US companies) and 6-K (foreign companies) filings from the SEC, matched to our tickers."""
    import feedparser
    import requests
    try:
        r0 = requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_UA, timeout=20)
        if r0.status_code != 200 or not r0.text.lstrip().startswith("{"):
            print("SEC answered", r0.status_code, r0.headers.get("content-type"), r0.text[:300].replace("\n", " "))
        m = r0.json()
        cik2t = {}
        for v in m.values():
            t = str(v.get("ticker", "")).upper().replace("-", ".")
            if t in known:
                cik2t.setdefault(int(v["cik_str"]), t)
    except Exception as e:
        print("SEC ticker list failed:", e)
        count("SEC filings", 0)
        return {}
    out = {}
    for form in ("8-K", "6-K"):
        for start in (0, 100):
            try:
                r = requests.get("https://www.sec.gov/cgi-bin/browse-edgar", headers=SEC_UA, timeout=20, params={
                    "action": "getcurrent", "type": form, "count": 100, "start": start, "output": "atom"})
                r.raise_for_status()
                feed = feedparser.parse(r.content)
            except Exception as e:
                print(f"SEC {form} feed failed: {e}")
                continue
            for e in feed.entries:
                mm = re.search(r"\((\d{6,10})\)", e.get("title", ""))
                if not mm or "(Filer)" not in e.get("title", ""):
                    continue
                t = cik2t.get(int(mm.group(1)))
                if not t:
                    continue
                summ = re.sub(r"<[^>]+>", " ", e.get("summary", "") or "")
                items = re.findall(r"Item (\d\.\d\d):?\s*([^\n]*?)(?=\s*Item \d\.\d\d|$)", summ)
                items = [(i, d.strip()[:70]) for i, d in items if i != "9.01"]
                what = "; ".join(f"{d or 'Item'} (Item {i})" for i, d in items[:3]) or ("company report to investors" if form == "6-K" else "company announcement")
                tone = sum(ITEM_TONE.get(i, 0) for i, _ in items)
                imp = 3 if any(i in BIG_ITEMS for i, _ in items) else 2
                try:
                    ts = pd.Timestamp(e.get("updated") or e.get("published"))
                except Exception:
                    ts = pd.Timestamp.now(tz="UTC")
                url = e.get("link", "")
                out.setdefault(t, []).append({"time": ts, "title": f"SEC filing {form}: {what}"[:240],
                                              "source": "SEC EDGAR · official filing", "url": url if url.startswith("https://") else "",
                                              "score": max(-1, min(1, tone)), "impact": imp, "cat": "company"})
    n = sum(len(v) for v in out.values())
    count("SEC filings", n)
    print(f"SEC: {n} new filings for {len(out)} of our companies")
    return out


# ---------- news for EVERY company in the stock list (rotating, ~300 companies a run) ----------
PER_RUN = int(os.environ.get("SB_NEWS_PER_RUN", "300"))
JUNK = re.compile(r"acquisition corp|warrant|\bunits?\b|\brights?\b|blank check|spac", re.I)
SUFFIX = re.compile(r",?\s+(inc\.?|incorporated|corp\.?|corporation|ltd\.?|limited|plc|n\.v\.|s\.a\.|holdings?|group|co\.?|company)$", re.I)


def short_name(n):
    n = re.sub(r"\s*-\s*(class [a-z]|common stock|ordinary shares|american depositary shares).*$", "", n, flags=re.I).strip()
    for _ in range(3):
        n2 = SUFFIX.sub("", n).strip(" ,")
        if n2 == n:
            break
        n = n2
    return n


def one_company(t, name):
    q = f'"{short_name(name)}" stock OR shares' if name and name != t else f"{t} stock"
    items = core._google_news(q + " when:30d", 15)
    rows = []
    for it in items:
        s_, imp, kw = core.sentiment(it["title"])
        rows.append({**it, "score": s_, "impact": imp, "cat": "company"})
    return rows


ARCHIVE_DAYS = 60


def merge_rows(old, new, limit=60, days=ARCHIVE_DAYS):
    seen, out = set(), []
    for x in new + old:
        k = re.sub(r"\W+", "", str(x.get("title", "")).lower())[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    cut = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)).strftime("%Y-%m-%dT%H")
    out = [x for x in out if str(x.get("d", "")) >= cut]
    return sorted(out, key=lambda x: x.get("d", ""), reverse=True)[:limit]


def all_companies_news(ST, SEC, priority):
    """Keeps data/nu/<chunk>.json = {ticker: [news rows]} for every company of universe.json."""
    from concurrent.futures import ThreadPoolExecutor
    ddir = os.path.dirname(OUT)
    try:
        U = json.load(open(os.path.join(ddir, "universe.json"), encoding="utf-8"))
    except Exception as e:
        print("no universe.json - skipping all-companies news:", e)
        return
    U = [u for u in U if isinstance(u, dict) and u.get("k") and not u.get("core")]
    nud = os.path.join(ddir, "nu")
    os.makedirs(nud, exist_ok=True)
    store = {}
    for k in {u["k"] for u in U}:
        try:
            store[k] = json.load(open(os.path.join(nud, k + ".json"), encoding="utf-8")).get("tickers", {})
        except Exception:
            store[k] = {}
    try:
        pos = json.load(open(os.path.join(nud, "_pos.json"))).get("pos", 0)
    except Exception:
        pos = 0
    real = [u for u in U if not JUNK.search(u.get("n", ""))]
    pos %= max(1, len(real))
    batch = real[pos:pos + PER_RUN]
    if len(batch) < PER_RUN:
        batch += real[:PER_RUN - len(batch)]
    pri = [u for u in U if u["t"] in priority and u not in batch]
    todo = pri + batch
    got, fails = {}, 0
    with ThreadPoolExecutor(6) as pool:
        def safe(u):
            try:
                return one_company(u["t"], u.get("n", ""))
            except Exception:
                return []
        for u, rows in zip(todo, pool.map(safe, todo)):
            if rows:
                got[u["t"]] = rows
    for u in todo:
        if u["t"] not in got:
            fails += 1
    count("All-companies news", sum(len(v) for v in got.values()))
    kmap = {u["t"]: u["k"] for u in U}
    for t, rows in got.items():
        df = pd.DataFrame(rows)
        df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
        new = ex.news_rows(df, "company", 15)
        try:
            new += ex.statements_for(ST, t, next((u.get("n", "") for u in U if u["t"] == t), ""), "", "")[:5]
        except Exception:
            pass
        k = kmap[t]
        store[k][t] = merge_rows(store[k].get(t, []), new)
    for t, rows in SEC.items():
        if t in kmap:
            k = kmap[t]
            df = pd.DataFrame(rows)
            df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
            store[k][t] = merge_rows(store[k].get(t, []), ex.news_rows(df, "company", 10))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for k, v in store.items():
        with open(os.path.join(nud, k + ".json"), "w", encoding="utf-8") as f:
            json.dump({"updated": now, "tickers": v}, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(nud, "_pos.json"), "w") as f:
        json.dump({"pos": (pos + PER_RUN) % max(1, len(real)), "of": len(real), "updated": now}, f)
    have = sum(1 for v in store.values() for x in v.values() if x)
    print(f"all-companies news: {len(got)} of {len(todo)} companies updated this run ({fails} with nothing new), "
          f"{have} of {len(U)} companies have news, next start {pos + PER_RUN} of {len(real)}")


def main():
    cos = ex.companies()
    ST = statements_now()
    WX = weather_rows()
    wx_rows = ex.news_rows(WX, "weather", 12)
    world, out = {}, {}
    try:
        uni = json.load(open(os.path.join(os.path.dirname(OUT), "universe.json"), encoding="utf-8"))
        known = {u["t"] for u in uni if isinstance(u, dict) and u.get("t")}
    except Exception:
        known = set()
    known |= {c[0] for c in cos}
    SEC = sec_filings({t for t in known if "." not in t and "=" not in t})
    for t, name, sec, exch in cos:
        n = []
        try:
            c = core.fetch_news(t, name)
            count("Company news (Yahoo + Google)", len(c))
            n += ex.news_rows(c, "company", 25)
        except Exception as e:
            print(f"{t}: news failed {e}")
        n += ex.statements_for(ST, t, name, sec, exch)
        if SEC.get(t):
            d_ = pd.DataFrame(SEC[t]); d_["time"] = pd.to_datetime(d_["time"], utc=True, errors="coerce")
            n = ex.news_rows(d_, "company", 10) + n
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
    try:
        pri = set()
        if os.path.exists(os.path.join(HERE, "watch.json")):
            pri = set(json.load(open(os.path.join(HERE, "watch.json"))))
        all_companies_news(ST, SEC, pri)
    except Exception as e:
        print("all-companies news failed:", e)
    general = []
    if ST is not None and not ST.empty:
        low = ST["title"].str.lower()
        gen = ST[ST["scope"].apply(lambda sc: "all" in sc) & low.apply(lambda x: any(w in x for w in ex.GENERAL_WORDS))]
        general = ex.news_rows(gen, "statement", 25)
    # keep a news history (60 days) so the page can check old projections against what really happened
    try:
        prev = json.load(open(OUT, encoding="utf-8")).get("tickers", {})
    except Exception:
        prev = {}
    for t in out:
        out[t] = merge_rows(prev.get(t, []), out[t], limit=150)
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
