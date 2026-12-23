"""Scalping entry rules, one copy for the backtest (research/market_study.py) and for the running scalper (scalper.py),
so what was tested is exactly what runs. Everything on a row uses that candle and older ones only.

mean reversion (fits a market without trend)      trend (fits a trending market)
  rsi2   RSI(2) extreme against the 200 average      ema_pb  dip to the 20 average inside a trend
  bb     back inside the Bollinger band              three   3 closes against the trend
  vwap   far from the day's average price            brk     break of a tight 20-candle range
  sweep  takes the 20-candle low/high, closes back   burst   big candle closing at its end, with the trend"""
from __future__ import annotations

import numpy as np
import pandas as pd

RULES = {"rsi2": "range", "bb": "range", "vwap": "range", "sweep": "range", "ema_pb": "trend", "three": "trend", "brk": "trend", "burst": "trend"}
TREND_ADX = 22
LIQUID = (7, 20)             # UTC hour of the candle's close: London open to New York afternoon
WARMUP = 250


def feats(df: pd.DataFrame) -> pd.DataFrame:
    f = df[["open", "high", "low", "close"]].copy()
    c, h, l = f["close"], f["high"], f["low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    f["atr"] = a = tr.ewm(alpha=1 / 14, adjust=False).mean()
    for n in (20, 50, 200):
        f[f"e{n}"] = c.ewm(span=n, adjust=False).mean()
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    f["rsi2"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    ma, sd = c.rolling(20).mean(), c.rolling(20).std()
    f["bbu"], f["bbl"] = ma + 2 * sd, ma - 2 * sd
    day = f.index.tz_convert("America/New_York").tz_localize(None).normalize().to_numpy()
    tp = (h + l + c) / 3
    f["vwap"] = tp.groupby(day).cumsum() / pd.Series(1.0, index=f.index).groupby(day).cumsum()
    hu, ld = h.diff(), -l.diff()
    p = hu.where((hu > ld) & (hu > 0), 0.0).ewm(alpha=1 / 14, adjust=False).mean() / a
    q = ld.where((ld > hu) & (ld > 0), 0.0).ewm(alpha=1 / 14, adjust=False).mean() / a
    f["adx"] = ((p - q).abs() / (p + q).replace(0, np.nan) * 100).ewm(alpha=1 / 14, adjust=False).mean()
    return f


def direction(f: pd.DataFrame, name: str) -> pd.Series:
    """+1 buy, -1 sell, 0 nothing, decided at each candle's close."""
    c, o, h, l, a = f["close"], f["open"], f["high"], f["low"], f["atr"]
    up, dn = c > f["e200"], c < f["e200"]
    s = pd.Series(0, index=f.index)
    if name == "rsi2":
        s[(f["rsi2"] < 10) & up] = 1
        s[(f["rsi2"] > 90) & dn] = -1
    elif name == "bb":
        s[(c.shift() < f["bbl"].shift()) & (c > f["bbl"]) & up] = 1
        s[(c.shift() > f["bbu"].shift()) & (c < f["bbu"]) & dn] = -1
    elif name == "vwap":
        s[(c < f["vwap"] - 1.5 * a) & (c > o)] = 1
        s[(c > f["vwap"] + 1.5 * a) & (c < o)] = -1
    elif name == "ema_pb":
        s[(f["e20"] > f["e50"]) & (f["e50"] > f["e200"]) & (l <= f["e20"]) & (c > f["e20"]) & (c > o)] = 1
        s[(f["e20"] < f["e50"]) & (f["e50"] < f["e200"]) & (h >= f["e20"]) & (c < f["e20"]) & (c < o)] = -1
    elif name == "three":
        s[(c < c.shift()) & (c.shift() < c.shift(2)) & (c.shift(2) < c.shift(3)) & up] = 1
        s[(c > c.shift()) & (c.shift() > c.shift(2)) & (c.shift(2) > c.shift(3)) & dn] = -1
    elif name in ("sweep", "brk"):
        hh, ll = h.shift().rolling(20).max(), l.shift().rolling(20).min()
        if name == "sweep":
            s[(l < ll) & (c > ll) & (c > o)] = 1
            s[(h > hh) & (c < hh) & (c < o)] = -1
        else:
            tight = (hh - ll) < 4 * a.shift()
            s[tight & (c > hh) & up] = 1
            s[tight & (c < ll) & dn] = -1
    elif name == "burst":
        big = (h - l) > 1.8 * a.shift()
        s[big & (c > l + 0.8 * (h - l)) & (f["e20"] > f["e50"])] = 1
        s[big & (c < l + 0.2 * (h - l)) & (f["e20"] < f["e50"])] = -1
    else:
        raise KeyError(name)
    return s


def allowed(f: pd.DataFrame, name: str, regime: str, hours: str, minutes: int) -> np.ndarray:
    """Which candles this variant may trade: regime 'any'/'matched', hours 'all'/'liquid'."""
    ok = np.arange(len(f)) > WARMUP
    if regime == "matched":
        trend = (f["adx"] >= TREND_ADX).to_numpy()
        ok &= trend if RULES[name] == "trend" else ~trend
    if hours == "liquid":
        hr = (f.index + pd.Timedelta(minutes=minutes)).hour
        ok &= np.asarray((hr >= LIQUID[0]) & (hr < LIQUID[1]))
    return ok
