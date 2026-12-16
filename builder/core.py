"""
Core engine for the Stock Boundaries app.

- Price data from Yahoo Finance (via yfinance) - free, no API key.
- Pivot (swing) highs / lows detection.
- Parallel channel: BLUE upper line on the recent max points and RED lower line
  on the recent min points, both with the same slope.
- Breakout detection with a percentage threshold (default 0.001%).
- Company news (Yahoo Finance + Google News RSS) with sentiment scoring,
  the actual price reaction to each headline, and a rough impact estimate.
- Notifications: desktop pop-up + optional Telegram message.
"""
from __future__ import annotations

import json
import math
import os
import platform
import re
import subprocess
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")

DEFAULT_CONFIG = {
    "watchlist": ["CL=F", "BZ=F", "NVDA", "AAPL", "TEVA.TA"],
    "interval": "1h",          # 1m 5m 15m 30m 1h 1d 1wk
    "period": "3mo",           # 1d 5d 1mo 3mo 6mo 1y 2y 5y max
    "pivot_window": 5,         # bars on each side that must be lower/higher
    "pivots_used": 3,
    "line_mode": "swing",      # "swing" = channel per swing, "one" = one channel for the whole chart
    "min_swing_pct": 2.0,
    "signal_filter": "fewer",  # all | fewer | strong
    "entry_rule": "breakout",  # breakout | swinglow | bounce
    "exit_rule": "swingmin",   # swingmin | peak | target          # how many recent pivots define each line (2 = classic trend line)
    "threshold_pct": 15.0,     # breakout ALERT when price is this % beyond a line (signals use the exact line)
    "refresh_sec": 60,
    "news_alert_score": 0.5,   # notify on headlines with |sentiment| >= this
    "desktop_notifications": True,
    "telegram_bot_token": "",
    # WhatsApp through Meta (Cloud API). Test number +1 555 144 7852 of the "Stock Boundaries" business.
    # The access token is secret: paste it in the app (Customers page), never in this file or on GitHub.
    "meta_wa_phone_id": "1506048139265685",
    "meta_wa_token": "",
    "meta_template": "stock_alert",
    "meta_template_lang": "en",
    "telegram_chat_id": "",
}

# yfinance limits on how far back intraday data goes
SIGNAL_TOLERANCE_PCT = 0.001  # entry/exit signals react to the exact lines
# Signal filter presets: % beyond line, candles that must confirm, candles to wait after an exit
SIGNAL_FILTERS = {"all": (0.001, 1, 0), "fewer": (0.1, 2, 24), "strong": (0.4, 3, 48)}

MAX_PERIOD_FOR_INTERVAL = {
    "1m": "7d", "2m": "60d", "5m": "60d", "15m": "60d", "30m": "60d",
    "60m": "730d", "90m": "60d", "1h": "730d",
}


# --------------------------------------------------------------------------- config
def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    # Cloud runs (GitHub Actions): secrets come from environment variables, never from files
    for env, key in (("META_WA_TOKEN", "meta_wa_token"), ("META_WA_PHONE_ID", "meta_wa_phone_id"),
                     ("META_TEMPLATE", "meta_template"), ("TELEGRAM_BOT_TOKEN", "telegram_bot_token"),
                     ("TWILIO_SID", "twilio_sid"), ("TWILIO_TOKEN", "twilio_token"),
                     ("TWILIO_WHATSAPP_FROM", "twilio_whatsapp_from"), ("WA_PROVIDER", "wa_provider"),
                     ("CALLMEBOT_APIKEY", "callmebot_apikey")):
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    if os.environ.get("SB_HEADLESS"):
        cfg["desktop_notifications"] = False
    return cfg


def save_config(cfg: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


# --------------------------------------------------------------------------- prices
def fetch_prices(ticker: str, period: str = "3mo", interval: str = "1h") -> pd.DataFrame:
    """OHLCV candles. Index = timestamps. Columns Open High Low Close Volume."""
    import yfinance as yf

    df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
    if df is None or df.empty:
        return pd.DataFrame()
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    return df


def fetch_last_price(ticker: str) -> float | None:
    """Most recent traded price (falls back to last 1-minute close)."""
    import yfinance as yf

    t = yf.Ticker(ticker)
    try:
        p = t.fast_info.get("lastPrice") or t.fast_info.get("last_price")
        if p and not math.isnan(p):
            return float(p)
    except Exception:
        pass
    try:
        d = t.history(period="1d", interval="1m")
        if not d.empty:
            return float(d["Close"].iloc[-1])
    except Exception:
        pass
    return None


def company_info(ticker: str) -> dict:
    """Name, sector, industry and exchange for a ticker."""
    import yfinance as yf

    try:
        i = yf.Ticker(ticker).info or {}
    except Exception:
        i = {}
    return {"ticker": ticker, "name": i.get("shortName") or i.get("longName") or ticker,
            "sector": i.get("sector") or "", "industry": i.get("industry") or "",
            "exchange": i.get("fullExchangeName") or i.get("exchange") or ""}


def search_companies(query: str, limit: int = 10) -> list[dict]:
    """Find tickers by company name, e.g. 'leumi', 'nvidia', 'bank hapoalim'."""
    import yfinance as yf

    if not query.strip():
        return []
    try:
        quotes = yf.Search(query, max_results=limit, news_count=0).quotes
    except Exception:
        return []
    out = []
    for q in quotes:
        if q.get("quoteType") not in ("EQUITY", "ETF", "INDEX"):
            continue
        out.append({"ticker": q.get("symbol"), "name": q.get("shortname") or q.get("longname") or q.get("symbol"),
                    "exchange": q.get("exchDisp") or q.get("exchange") or "", "sector": q.get("sectorDisp") or q.get("sector") or ""})
    return out


def company_name(ticker: str) -> str:
    import yfinance as yf

    try:
        info = yf.Ticker(ticker).info
        return info.get("shortName") or info.get("longName") or ticker
    except Exception:
        return ticker


# --------------------------------------------------------------------------- pivots + lines
def find_pivots(df: pd.DataFrame, window: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """Positions of swing highs and swing lows.

    A bar is a pivot high if its High is the highest of the `window` bars
    before and after it (ties allowed once). Same for lows.
    """
    highs = df["High"].to_numpy()
    lows = df["Low"].to_numpy()
    n = len(df)
    ph, pl = [], []
    for i in range(window, n - window):
        seg_h = highs[i - window : i + window + 1]
        seg_l = lows[i - window : i + window + 1]
        if highs[i] == seg_h.max() and (not ph or i - ph[-1] > 1):
            ph.append(i)
        if lows[i] == seg_l.min() and (not pl or i - pl[-1] > 1):
            pl.append(i)
    return np.array(ph, dtype=int), np.array(pl, dtype=int)


@dataclass
class Line:
    slope: float
    intercept: float
    pivots: list            # bar positions used

    def at(self, x: float) -> float:
        return self.slope * x + self.intercept


def _fit(xs: np.ndarray, ys: np.ndarray) -> tuple[float, float]:
    if len(xs) == 1:
        return 0.0, float(ys[0])
    slope, intercept = np.polyfit(xs.astype(float), ys.astype(float), 1)
    return float(slope), float(intercept)


def channel(df: pd.DataFrame, hx: np.ndarray, lx: np.ndarray) -> tuple[Line, Line]:
    """Parallel channel. One shared slope, fitted to the max and min points
    together (pooled regression). The blue line is shifted up to touch the
    highest max point, the red line down to touch the lowest min point."""
    H, L = df["High"].to_numpy(), df["Low"].to_numpy()
    hx, lx = np.asarray(hx), np.asarray(lx)
    num = ((hx - hx.mean()) * (H[hx] - H[hx].mean())).sum() + ((lx - lx.mean()) * (L[lx] - L[lx].mean())).sum()
    den = ((hx - hx.mean()) ** 2).sum() + ((lx - lx.mean()) ** 2).sum()
    s = float(num / den) if den else 0.0
    ub = float((H[hx] - s * hx).max())
    lb = float((L[lx] - s * lx).min())
    return Line(s, ub, hx.tolist()), Line(s, lb, lx.tolist())


def boundaries(df: pd.DataFrame, window: int = 5, used: int = 3):
    """Return (upper_line, lower_line, pivot_highs, pivot_lows).

    Parallel channel through the last `used` max points (BLUE, upper) and the
    last `used` min points (RED, lower). Both lines have the same slope.
    """
    ph, pl = find_pivots(df, window)
    if len(ph) == 0 or len(pl) == 0:
        return None, None, ph, pl
    up, lo = channel(df, ph[-used:], pl[-used:])
    return up, lo, ph, pl


@dataclass
class BreakoutStatus:
    ticker: str
    price: float
    upper: float
    lower: float
    state: str          # "above" | "below" | "inside"
    pct_beyond: float   # % beyond the crossed line (0 when inside)
    time: str
    crossed: bool = False   # blue and red lines have crossed each other

    def message(self) -> str:
        if self.state == "above":
            return (f"{self.ticker} broke ABOVE the blue line: {self.price:.4f} "
                    f"is {self.pct_beyond:.4f}% over {self.upper:.4f}")
        if self.state == "below":
            return (f"{self.ticker} broke BELOW the red line: {self.price:.4f} "
                    f"is {self.pct_beyond:.4f}% under {self.lower:.4f}")
        return f"{self.ticker} inside the channel ({self.lower:.4f} - {self.upper:.4f})"


def check_breakout(ticker: str, df: pd.DataFrame, upper: Line, lower: Line,
                   price: float | None = None, threshold_pct: float = 0.001,
                   now_values: tuple[float, float] | None = None) -> BreakoutStatus:
    """Compare the current price with both lines at the current bar.
    now_values overrides the line values (e.g. the current swing channel)."""
    x = len(df) - 1
    if price is None:
        price = float(df["Close"].iloc[-1])
    u, l = upper.at(x), lower.at(x)
    if now_values and not any(np.isnan(v) for v in now_values):
        u, l = now_values
    crossed = u < l          # lines met (triangle apex passed) - use the outer envelope
    if crossed:
        u, l = l, u
    state, beyond = "inside", 0.0
    if price > u * (1 + threshold_pct / 100):
        state, beyond = "above", (price - u) / u * 100
    elif price < l * (1 - threshold_pct / 100):
        state, beyond = "below", (l - price) / l * 100
    return BreakoutStatus(ticker, price, u, l, state, beyond,
                          datetime.now().strftime("%Y-%m-%d %H:%M:%S"), crossed)


def bar_step(df: pd.DataFrame) -> pd.Timedelta:
    d = pd.Series(df.index).diff().dropna()
    return d.median() if len(d) else pd.Timedelta(days=1)


def find_crossings(df: pd.DataFrame, upper: Line, lower: Line,
                   threshold_pct: float, since: int) -> list[dict]:
    """Historical bars (from position `since`) where Close left the channel."""
    out = []
    closes = df["Close"].to_numpy()
    prev = "inside"
    for i in range(since, len(df)):
        u, l = upper.at(i), lower.at(i)
        s = "inside"
        if closes[i] > u * (1 + threshold_pct / 100):
            s = "above"
        elif closes[i] < l * (1 - threshold_pct / 100):
            s = "below"
        if s != "inside" and s != prev:
            out.append({"pos": i, "time": df.index[i], "price": closes[i], "state": s})
        prev = s
    return out


# --------------------------------------------------------------------------- entry / exit
def rolling_boundaries(df: pd.DataFrame, window: int = 5, used: int = 3):
    """Blue/red line values at every bar using ONLY pivots that were already
    confirmed at that bar (a pivot is confirmed `window` bars after it forms).
    No look-ahead, so historical entry/exit signals don't repaint."""
    ph, pl = find_pivots(df, window)
    H, L = df["High"].to_numpy(), df["Low"].to_numpy()
    n = len(df)
    up, lo = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        hx = ph[ph + window <= i][-used:]
        lx = pl[pl + window <= i][-used:]
        if len(hx) and len(lx):
            u, d = channel(df, hx, lx)
            up[i], lo[i] = u.at(i), d.at(i)
    return up, lo


# ---- swing channels: one parallel channel per leg (peak -> low, low -> peak)
def zigzag(df: pd.DataFrame, ph, pl, min_swing_pct: float = 2.0) -> list[tuple[int, str, float]]:
    """Alternating peaks/lows; consecutive same-type points keep the more extreme;
    a reversal must move at least min_swing_pct %."""
    H, L = df["High"].to_numpy(), df["Low"].to_numpy()
    pts = sorted([(int(i), "H", H[i]) for i in ph] + [(int(i), "L", L[i]) for i in pl])
    z = []
    for p in pts:
        if not z:
            z.append(p); continue
        q = z[-1]
        if p[1] == q[1]:
            if (p[2] > q[2]) if p[1] == "H" else (p[2] < q[2]):
                z[-1] = p
            continue
        if p[0] > q[0] and abs(p[2] / q[2] - 1) * 100 >= min_swing_pct:
            z.append(p)
    return z


def leg_channel(df: pd.DataFrame, a: int, e: int) -> tuple[Line, Line]:
    """Parallel channel over bars a..e: slope from the mid-price trend,
    blue touches the highest candle top, red the lowest candle bottom."""
    H, L = df["High"].to_numpy()[a:e + 1], df["Low"].to_numpy()[a:e + 1]
    x = np.arange(a, e + 1, dtype=float)
    mid = (H + L) / 2
    s = float(np.polyfit(x, mid, 1)[0]) if len(x) > 1 else 0.0
    return Line(s, float((H - s * x).max()), [a, e]), Line(s, float((L - s * x).min()), [a, e])


def swing_rolling(df: pd.DataFrame, window: int = 5, min_swing_pct: float = 2.0):
    """Blue/red values at each bar from the CURRENT swing's channel, built from the
    last confirmed peak/low up to the previous bar (no look-ahead)."""
    ph, pl = find_pivots(df, window)
    n = len(df)
    up, lo = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(n):
        z = zigzag(df, ph[ph + window <= i], pl[pl + window <= i], min_swing_pct)
        if not z or i - 1 - z[-1][0] < 3:
            continue
        u, d = leg_channel(df, z[-1][0], i - 1)
        up[i], lo[i] = u.at(i), d.at(i)
    return up, lo


def swing_segments(df: pd.DataFrame, window: int = 5, min_swing_pct: float = 2.0):
    """For drawing: list of (a, e, upper, lower) for every completed swing, plus the
    current swing (a, None, upper, lower) fitted up to the previous bar."""
    ph, pl = find_pivots(df, window)
    z = zigzag(df, ph, pl, min_swing_pct)
    out = [(z[k][0], z[k + 1][0], *leg_channel(df, z[k][0], z[k + 1][0])) for k in range(len(z) - 1)]
    x = len(df) - 1
    if z and x - 1 - z[-1][0] >= 3:
        out.append((z[-1][0], None, *leg_channel(df, z[-1][0], x - 1)))
    return out


def lines_now(df, cfg_window, cfg_used, line_mode="swing", min_swing_pct=2.0):
    """(upper_series, lower_series) used for alerts and signals."""
    if line_mode == "swing":
        return swing_rolling(df, cfg_window, min_swing_pct)
    return rolling_boundaries(df, cfg_window, cfg_used)


def trade_channel(df: pd.DataFrame, entry_pos: int, upto: int) -> tuple[Line, Line] | None:
    """Channel from the entry bar to bar `upto` (needs 3+ bars)."""
    if upto - entry_pos < 2:
        return None
    return leg_channel(df, entry_pos, upto)


ENTRY_RULES = {
    "breakout": "Close above the blue line",
    "swinglow": "At each swing minimum (confirmed when price closes min-swing % above it)",
    "bounce": "Bounce off the red line",
}
EXIT_RULES = {
    "swingmin": "Close below the last swing minimum (steps up to each higher minimum)",
    "peak": "At each swing peak (confirmed when price closes min-swing % below it)",
    "target": "At the trade channel's blue line",
}
STRATEGIES = {**{f"entry:{k}": v for k, v in ENTRY_RULES.items()}, **{f"exit:{k}": v for k, v in EXIT_RULES.items()}}


def entry_exit_signals(df: pd.DataFrame, up: np.ndarray, lo: np.ndarray,
                       entry: str = "breakout", exit_rule: str = "swingmin",
                       threshold_pct: float = 0.001, window: int = 5, min_swing_pct: float = 2.0,
                       confirm: int = 1, cooldown: int = 0):
    """Return (signals, trades, open_trade, turns).

    The exit level (stop) always starts at the minimum point of the current swing
    and steps up to each newly confirmed, higher swing minimum.
    turns: live-confirmed swing lows/peaks as {"kind", "pos", "price", "confirmed"}.
    """
    t = threshold_pct / 100
    mp = min_swing_pct / 100
    C, H, L = df["Close"].to_numpy(), df["High"].to_numpy(), df["Low"].to_numpy()
    ph, pl = find_pivots(df, window)
    sig, trades, turns, pos = [], [], [], None
    last_exit = -10 ** 9

    def above(i):  # `confirm` closes in a row above the blue line
        return all(j >= 0 and not np.isnan(up[j]) and C[j] > up[j] * (1 + t) for j in range(i - confirm + 1, i + 1))
    direction, ext, exti = -1, L[0], 0
    for i in range(1, len(df)):
        u, l = up[i], lo[i]
        ev = None
        if direction == 1:
            if H[i] >= ext:
                ext, exti = H[i], i
            elif C[i] <= ext * (1 - mp):
                ev = {"kind": "peak", "pos": exti, "price": ext, "confirmed": i}
                direction, ext, exti = -1, L[i], i
        else:
            if L[i] <= ext:
                ext, exti = L[i], i
            elif C[i] >= ext * (1 + mp):
                ev = {"kind": "low", "pos": exti, "price": ext, "confirmed": i}
                direction, ext, exti = 1, H[i], i
        if ev:
            turns.append(ev)

        if pos is None:
            why = None
            if i - last_exit < cooldown:
                pass
            elif entry == "breakout" and not np.isnan(u) and above(i) and not above(i - 1):
                why = "close above blue line"
            elif entry == "bounce" and not np.isnan(l) and L[i] <= l * (1 + t) and C[i] > l:
                why = "bounce off red line"
            elif entry == "swinglow" and ev and ev["kind"] == "low":
                why = f"swing minimum {ev['price']:.4f} confirmed"
            if why:
                z = zigzag(df, ph[ph + window <= i], pl[pl + window <= i], min_swing_pct)
                st = z[-1][0] if z else max(0, i - 20)
                m = ev["pos"] if ev and ev["kind"] == "low" else st + int(np.argmin(L[st:i + 1]))
                pos = {"pos": i, "time": df.index[i], "price": C[i], "kind": "entry", "reason": why,
                       "stop": float(L[m]), "low_pos": m, "mins": [m], "path": [(i, float(L[m]))]}
                sig.append(pos)
        else:
            for q in pl:
                if q + window == i and q > pos["mins"][-1] and L[q] > pos["stop"]:
                    pos["stop"] = float(L[q]); pos["mins"].append(int(q)); pos["path"].append((i, float(L[q])))
            reason, px, peak = None, C[i], None
            if all(j > pos["pos"] and C[j] < pos["stop"] * (1 - t) for j in range(i - confirm + 1, i + 1)):
                reason = "closed below the last swing minimum"
            elif exit_rule == "peak" and ev and ev["kind"] == "peak" and ev["pos"] >= pos["pos"]:
                reason, peak = f"swing peak {ev['price']:.4f} confirmed", ev["pos"]
            elif exit_rule == "target":
                tc = trade_channel(df, pos["pos"], i - 1)
                if tc and H[i] >= tc[0].at(i):
                    reason, px = "reached the trade's blue line", tc[0].at(i)
            if reason:
                if peak is None:
                    peak = pos["pos"] + int(np.argmax(H[pos["pos"]:i + 1]))
                last_exit = i
                ex = {"pos": i, "time": df.index[i], "price": px, "kind": "exit", "reason": reason}
                sig.append(ex)
                trades.append({"entry_time": pos["time"], "entry_price": pos["price"],
                               "exit_time": ex["time"], "exit_price": px,
                               "pnl_pct": (px / pos["price"] - 1) * 100, "bars": i - pos["pos"],
                               "exit_reason": reason, "low_pos": pos["low_pos"], "peak_pos": peak,
                               "path": pos["path"], "mins": pos["mins"]})
                pos = None
    return sig, trades, pos, turns


def current_levels(mode: str, upper_now: float, lower_now: float, threshold_pct: float) -> dict:
    """Price levels to watch on the latest bar."""
    t = threshold_pct / 100
    if mode == "breakout":
        return {"entry_trigger": upper_now * (1 + t), "exit_stop": lower_now * (1 - t),
                "note": "Entry if price closes above the blue line; exit if it closes below the red line."}
    return {"entry_zone": lower_now, "exit_target": upper_now, "exit_stop": lower_now * (1 - t),
            "note": "Entry near the red line if it holds; take profit at the blue line; stop below the red line."}


# --------------------------------------------------------------------------- news
POS_WORDS = {
    "beat": 1.0, "beats": 1.0, "record": 0.8, "surge": 1.0, "soar": 1.0, "soars": 1.0,
    "jump": 0.8, "jumps": 0.8, "rally": 0.8, "upgrade": 1.0, "upgraded": 1.0,
    "raises guidance": 1.2, "raised guidance": 1.2, "buyback": 0.7, "approval": 0.8,
    "approved": 0.8, "partnership": 0.6, "contract": 0.5, "wins": 0.6, "strong demand": 0.9,
    "outperform": 0.8, "dividend": 0.4, "profit": 0.5, "growth": 0.4, "breakthrough": 0.8,
}
NEG_WORDS = {
    "miss": 1.0, "misses": 1.0, "plunge": 1.2, "plunges": 1.2, "tumble": 1.0, "tumbles": 1.0,
    "crash": 1.3, "sinks": 1.0, "falls": 0.6, "drop": 0.6, "drops": 0.6, "downgrade": 1.0,
    "downgraded": 1.0, "lawsuit": 0.9, "sued": 0.9, "probe": 1.0, "investigation": 1.0,
    "subpoena": 1.1, "fraud": 1.5, "scandal": 1.3, "recall": 1.0, "resign": 1.3,
    "resigns": 1.3, "resigned": 1.3, "steps down": 1.2, "ousted": 1.4, "fired": 1.1,
    "layoffs": 0.8, "cuts guidance": 1.2, "lowers guidance": 1.2, "warning": 0.8,
    "ban": 1.0, "export controls": 1.0, "sanctions": 1.0, "tariff": 0.6, "bankruptcy": 2.0,
    "default": 1.3, "hack": 1.0, "breach": 1.0, "short seller": 1.0, "delay": 0.6,
}
# Headlines about these subjects historically move stocks much more than average.
HIGH_IMPACT = [
    "ceo", "chief executive", "founder", "resign", "steps down", "fraud", "sec ",
    "doj", "earnings", "guidance", "acquisition", "merger", "bankruptcy", "fda",
    "export", "ban", "investigation", "scandal", "takeover", "short seller",
]

_vader = None


def _vader_score(text: str) -> float:
    global _vader
    try:
        if _vader is None:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
            _vader = SentimentIntensityAnalyzer()
        return _vader.polarity_scores(text)["compound"]
    except Exception:
        return 0.0


def sentiment(text: str) -> tuple[float, float, list[str]]:
    """Return (score in -1..1, impact multiplier, matched keywords)."""
    t = " " + text.lower() + " "
    hits, kw = 0.0, []
    for w, v in POS_WORDS.items():
        if re.search(r"\b" + re.escape(w) + r"\b", t):
            hits += v
            kw.append("+" + w)
    for w, v in NEG_WORDS.items():
        if re.search(r"\b" + re.escape(w) + r"\b", t):
            hits -= v
            kw.append("-" + w)
    lex = math.tanh(hits / 1.5)
    vad = _vader_score(text)
    score = 0.65 * lex + 0.35 * vad if kw else vad
    impact = 1.0
    for h in HIGH_IMPACT:
        if h in t:
            impact = 3.0
            kw.append("!" + h.strip())
            break
    return float(max(-1, min(1, score))), impact, kw


def _yahoo_news(ticker: str) -> list[dict]:
    import yfinance as yf

    out = []
    try:
        raw = yf.Ticker(ticker).news or []
    except Exception:
        raw = []
    for it in raw:
        c = it.get("content", it)  # new and old yfinance formats
        title = c.get("title") or ""
        if not title:
            continue
        ts = None
        if c.get("pubDate"):
            ts = pd.Timestamp(c["pubDate"])
        elif it.get("providerPublishTime"):
            ts = pd.Timestamp(it["providerPublishTime"], unit="s", tz="UTC")
        prov = c.get("provider")
        source = prov.get("displayName") if isinstance(prov, dict) else it.get("publisher", "Yahoo")
        link = (c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) else it.get("link")
        out.append({"time": ts, "title": title, "source": source or "Yahoo Finance",
                    "url": link or "", "summary": c.get("summary") or ""})
    return out


def _google_news(query: str, limit: int = 40) -> list[dict]:
    try:
        import feedparser
    except ImportError:
        return []
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)
    out = []
    for e in feed.entries[:limit]:
        try:
            ts = pd.Timestamp(parsedate_to_datetime(e.published))
        except Exception:
            ts = None
        src = getattr(getattr(e, "source", None), "title", None) or "Google News"
        title = re.sub(r"\s+-\s+[^-]+$", "", e.title)  # strip " - Publisher"
        out.append({"time": ts, "title": title, "source": src, "url": e.link, "summary": ""})
    return out


def _yahoo_rss(ticker: str, limit: int = 30) -> list[dict]:
    """Yahoo Finance headline feed for one ticker."""
    try:
        import feedparser
    except ImportError:
        return []
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={quote_plus(ticker)}&region=US&lang=en-US"
    try:
        feed = feedparser.parse(url)
    except Exception:
        return []
    out = []
    for e in feed.entries[:limit]:
        try:
            ts = pd.Timestamp(parsedate_to_datetime(e.published))
        except Exception:
            ts = None
        out.append({"time": ts, "title": e.title, "source": "Yahoo Finance", "url": e.link,
                    "summary": re.sub(r"<[^>]+>", "", getattr(e, "summary", "") or "")[:300]})
    return out


def fetch_news(ticker: str, name: str | None = None) -> pd.DataFrame:
    items = _yahoo_news(ticker) + _yahoo_rss(ticker)
    q = f'"{name}" stock' if name and name != ticker else f"{ticker} stock"
    items += _google_news(q)
    seen, rows = set(), []
    for it in items:
        key = re.sub(r"\W+", "", it["title"].lower())[:80]
        if key in seen:
            continue
        seen.add(key)
        s, imp, kw = sentiment(it["title"] + ". " + it.get("summary", ""))
        rows.append({**it, "score": s, "impact": imp, "keywords": ", ".join(kw)})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
    return df.sort_values("time", ascending=False).reset_index(drop=True)


def daily_volatility(daily: pd.DataFrame, lookback: int = 60) -> float:
    r = daily["Close"].pct_change().dropna().tail(lookback)
    return float(r.std()) if len(r) > 5 else 0.02


def news_reactions(news: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    """For each headline: actual close-to-close move and worst/best intraday
    move on the first trading day at/after publication, versus prior close."""
    if news.empty or daily.empty:
        return news
    d = daily.copy()
    d.index = pd.to_datetime(d.index)
    if d.index.tz is None:
        d.index = d.index.tz_localize("UTC")
    dates = d.index.normalize()
    close_mv, low_mv, high_mv = [], [], []
    for ts in news["time"]:
        if pd.isna(ts):
            close_mv.append(np.nan); low_mv.append(np.nan); high_mv.append(np.nan); continue
        day = ts.tz_convert(d.index.tz).normalize()
        after = np.where(dates >= day)[0]
        if len(after) == 0 or after[0] == 0:
            close_mv.append(np.nan); low_mv.append(np.nan); high_mv.append(np.nan); continue
        i = after[0]
        prev = d["Close"].iloc[i - 1]
        close_mv.append((d["Close"].iloc[i] / prev - 1) * 100)
        low_mv.append((d["Low"].iloc[i] / prev - 1) * 100)
        high_mv.append((d["High"].iloc[i] / prev - 1) * 100)
    out = news.copy()
    out["move_close_pct"] = close_mv
    out["move_low_pct"] = low_mv
    out["move_high_pct"] = high_mv
    return out


def estimate_impact(news: pd.DataFrame, daily: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Rough expected next-day move per headline.

    expected % = sensitivity * score * impact * daily_vol
    The sensitivity starts at 1.0 and is calibrated with this stock's own past
    headline reactions when enough of them exist (simple regression through 0).
    This is a heuristic, not a forecast.
    """
    vol = daily_volatility(daily) * 100
    info = {"daily_vol_pct": vol, "sensitivity": 1.0, "calibrated_on": 0}
    if news.empty:
        return news, info
    out = news.copy()
    x = out["score"] * out["impact"] * vol
    if "move_close_pct" in out:
        m = out["move_close_pct"].notna() & (x.abs() > 1e-9)
        if m.sum() >= 8:
            xs, ys = x[m].to_numpy(), out.loc[m, "move_close_pct"].to_numpy()
            k = float(np.dot(xs, ys) / np.dot(xs, xs))
            info["sensitivity"] = float(np.clip(k, 0.1, 3.0))
            info["calibrated_on"] = int(m.sum())
    out["expected_pct"] = info["sensitivity"] * x
    return out, info


def shock_days(daily: pd.DataFrame, sigmas: float = 3.0, lookback: int = 60) -> pd.DataFrame:
    """Days where the move was unusually large vs. the stock's own volatility."""
    r = daily["Close"].pct_change()
    vol = r.rolling(lookback, min_periods=20).std().shift(1)
    z = r / vol
    m = z.abs() >= sigmas
    return pd.DataFrame({"return_pct": r[m] * 100, "z": z[m]}).dropna()


# --------------------------------------------------------------------------- notifications
def notify(title: str, message: str, cfg: dict | None = None) -> None:
    cfg = cfg or load_config()
    if cfg.get("desktop_notifications", True):
        _desktop_notify(title, message)
    tok, chat = cfg.get("telegram_bot_token"), cfg.get("telegram_chat_id")
    if tok and chat:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": f"{title}\n{message}"}, timeout=10)
        except Exception as e:
            print("Telegram failed:", e)


def _desktop_notify(title: str, message: str) -> None:
    system = platform.system()
    try:
        if system == "Darwin":
            safe = lambda s: s.replace('"', "'")
            subprocess.run(["osascript", "-e",
                            f'display notification "{safe(message)}" with title "{safe(title)}" sound name "Glass"'],
                           check=False)
            return
        from plyer import notification
        notification.notify(title=title, message=message[:250], app_name="Stock Boundaries", timeout=10)
    except Exception as e:
        print(f"[ALERT] {title}: {message}  (desktop notification failed: {e})")


# --------------------------------------------------------------------------- world news, weather, projection
COMMODITY_SECTOR = {"CL=F": "Energy", "BZ=F": "Energy", "HO=F": "Energy", "NG=F": "Energy", "RB=F": "Energy",
                    "GC=F": "Basic Materials", "SI=F": "Basic Materials", "ZW=F": "Agriculture", "ZC=F": "Agriculture"}
# World topics that move each sector (searched in Google News)
SECTOR_TOPICS = {
    "Energy": ["oil prices", "OPEC+ output", "Strait of Hormuz shipping", "EIA crude inventories"],
    "Technology": ["chip export controls", "AI data center spending"],
    "Communication Services": ["digital advertising market", "tech regulation"],
    "Financial Services": ["Federal Reserve interest rates", "Bank of Israel interest rate"],
    "Healthcare": ["FDA approval", "drug pricing policy"],
    "Consumer Cyclical": ["consumer spending", "tariffs"],
    "Consumer Defensive": ["consumer prices inflation"],
    "Industrials": ["defense spending", "manufacturing PMI"],
    "Basic Materials": ["commodity prices", "China demand metals"],
    "Real Estate": ["mortgage rates"],
    "Utilities": ["power demand heatwave cold snap"],
    "Agriculture": ["crop weather", "grain exports"],
}
# Sectors where the weather matters, and how: +1 means colder / stormier is bullish
WEATHER_SECTORS = {"Energy", "Utilities", "Agriculture"}
NYC_NORMAL_C = [0.5, 1.5, 5.5, 11.5, 17, 22, 25, 24.5, 20.5, 14.5, 9, 3.5]  # monthly normal mean temp


def sector_of(ticker: str, info_sector: str = "") -> str:
    return COMMODITY_SECTOR.get(ticker.upper(), info_sector or "")


def world_news(sector: str, per_topic: int = 6) -> pd.DataFrame:
    rows = []
    for topic in SECTOR_TOPICS.get(sector, []):
        for it in _google_news(topic, per_topic):
            s, imp, kw = sentiment(it["title"])
            rows.append({**it, "score": s, "impact": imp, "keywords": ", ".join(kw), "cat": "world", "topic": topic})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
    return df.drop_duplicates("title").sort_values("time", ascending=False).reset_index(drop=True)


def weather_items(sector: str) -> pd.DataFrame:
    """Live 7-day forecast (Open-Meteo, free, no key) turned into 'weather headlines'.
    - US Northeast cold vs normal -> heating demand (oil products, natural gas).
    - Strong winds on the US Gulf coast -> possible production/refinery disruption."""
    if sector not in WEATHER_SECTORS:
        return pd.DataFrame()
    import requests

    rows, now = [], pd.Timestamp.now(tz="UTC")
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=10, params={
            "latitude": 40.71, "longitude": -74.01, "daily": "temperature_2m_mean", "forecast_days": 7, "timezone": "UTC"}).json()
        t = [v for v in r["daily"]["temperature_2m_mean"] if v is not None]
        avg = sum(t) / len(t)
        normal = NYC_NORMAL_C[now.month - 1]
        diff = avg - normal
        score = float(np.clip(-diff / 6, -1, 1))
        word = "colder" if diff < 0 else "warmer"
        rows.append({"time": now, "title": f"US Northeast next 7 days: {avg:.1f}°C, {abs(diff):.1f}°C {word} than normal "
                                           f"({'more' if diff < 0 else 'less'} heating demand)",
                     "source": "Open-Meteo forecast", "url": "https://open-meteo.com/", "summary": "",
                     "score": score, "impact": 1.0, "keywords": "weather", "cat": "weather"})
    except Exception as e:
        print("weather (NYC) failed:", e)
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=10, params={
            "latitude": 29.76, "longitude": -95.37, "daily": "wind_gusts_10m_max", "forecast_days": 7, "timezone": "UTC"}).json()
        g = max(v for v in r["daily"]["wind_gusts_10m_max"] if v is not None)
        score = float(np.clip((g - 50) / 60, 0, 1))
        rows.append({"time": now, "title": f"US Gulf coast max wind gust next 7 days: {g:.0f} km/h"
                                           + (" - storm risk to oil output and refineries" if g >= 70 else " - no storm risk"),
                     "source": "Open-Meteo forecast", "url": "https://open-meteo.com/", "summary": "",
                     "score": score, "impact": 1.0 if g < 70 else 3.0, "keywords": "weather", "cat": "weather"})
    except Exception as e:
        print("weather (Gulf) failed:", e)
    return pd.DataFrame(rows)


def all_news(ticker: str, name: str, sector: str) -> pd.DataFrame:
    """Company + world (by sector) + weather items, one table with a 'cat' column."""
    parts = []
    c = fetch_news(ticker, name)
    if not c.empty:
        c["cat"] = "company"
        parts.append(c)
    for f in (world_news(sector), weather_items(sector)):
        if not f.empty:
            parts.append(f)
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts, ignore_index=True)
    df["time"] = pd.to_datetime(df["time"], utc=True, errors="coerce")
    df = df.drop_duplicates("title").sort_values("time", ascending=False).reset_index(drop=True)
    return news_spread(df)


def news_projection(news: pd.DataFrame, daily: pd.DataFrame, price: float, horizon_days: float = 3,
                    half_life_days: float = 3.0, weather_weight: float = 0.6) -> dict:
    """Where the news points. Each used headline pushes the price by
    tone x weight x typical daily move, fading with age (half-life). Heuristic, not a forecast."""
    vol = daily_volatility(daily) * 100 if not daily.empty else 2.0
    now = pd.Timestamp.now(tz="UTC")
    drift, up, dn = 0.0, 0, 0
    if not news.empty:
        for _, r in news.iterrows():
            if not r.get("use", True):
                continue
            age = 0.0 if pd.isna(r["time"]) else max(0.0, (now - r["time"]).total_seconds() / 86400)
            if age > 21:
                continue
            push = (r["score"] * r["impact"] * vol * (weather_weight if r.get("cat") == "weather" else 1.0)
                    * spread_weight(r.get("spread", 1) or 1) * 0.5 ** (age / half_life_days))
            drift += push
            up += push > 0
            dn += push < 0
    steps = np.linspace(0, 1, 25)
    mid = [price * (1 + drift / 100 * s) for s in steps]
    band = [vol * math.sqrt(horizon_days * s) for s in steps]
    return {"drift_pct": drift, "up": up, "down": dn, "vol": vol, "steps": steps, "mid": mid,
            "lo": [m * (1 - b / 100) for m, b in zip(mid, band)], "hi": [m * (1 + b / 100) for m, b in zip(mid, band)],
            "lean": "UP" if drift > .25 else "DOWN" if drift < -.25 else "SIDEWAYS", "horizon_days": horizon_days}


JOURNAL_PATH = os.path.join(HERE, "journal.json")


def load_journal() -> list:
    try:
        with open(JOURNAL_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def add_decision(ticker: str, kind: str, price: float, lean: str) -> None:
    j = load_journal()
    j.append({"ticker": ticker, "kind": kind, "price": price, "lean": lean,
              "time": pd.Timestamp.now(tz="UTC").isoformat()})
    with open(JOURNAL_PATH, "w", encoding="utf-8") as f:
        json.dump(j, f, indent=1)


# --------------------------------------------------------------------------- news spread
_STOP = set("a an the of to in on for and or as at by with from is are was were be has have had its it this that "
            "after over under amid into than up down new says said say will would could may stock stocks shares".split())


def _words(t: str) -> set:
    return {w for w in re.findall(r"[a-z0-9$%.]+", t.lower()) if w not in _STOP and len(w) > 2}


def news_spread(news: pd.DataFrame, min_overlap: float = 0.34) -> pd.DataFrame:
    """Group headlines that tell the same story (word overlap) and count how many
    different outlets carried each story. Adds columns: story, spread, outlets."""
    if news.empty:
        return news
    df = news.copy().reset_index(drop=True)
    words = [_words(t) for t in df["title"]]
    story = [-1] * len(df)
    sid = 0
    for i in range(len(df)):
        if story[i] >= 0:
            continue
        story[i] = sid
        for j in range(i + 1, len(df)):
            if story[j] < 0 and words[i] and words[j]:
                jac = len(words[i] & words[j]) / len(words[i] | words[j])
                if jac >= min_overlap:
                    story[j] = sid
        sid += 1
    df["story"] = story
    outs = df.groupby("story")["source"].apply(lambda s: sorted(set(map(str, s))))
    df["outlets"] = df["story"].map(lambda k: ", ".join(outs[k]))
    df["spread"] = df["story"].map(lambda k: len(outs[k]))
    return df


def spread_weight(spread) -> float:
    """x1 for one outlet, x1.5 for four, x1.75 for eight."""
    return 1 + 0.25 * math.log2(max(1, int(spread)))


def market_open_hint(ticker: str) -> bool:
    """Rough check whether the ticker's market is trading right now (so today's close is not final yet)."""
    now = pd.Timestamp.now(tz="UTC")
    if ticker.endswith(".TA"):
        t = now.tz_convert("Asia/Jerusalem")
        return t.weekday() < 5 and (9, 59) <= (t.hour, t.minute) < (17, 25)
    if ticker.endswith("=F"):
        t = now.tz_convert("America/New_York")
        return not (t.weekday() == 5 or (t.weekday() == 6 and t.hour < 18) or (t.weekday() == 4 and t.hour >= 17))
    t = now.tz_convert("America/New_York")
    return t.weekday() < 5 and (9, 30) <= (t.hour, t.minute) < (16, 0)
