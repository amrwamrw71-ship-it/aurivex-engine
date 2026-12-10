"""Deterministic technical indicators (vectorised, no look-ahead: value at bar t uses bars <= t)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def macd(s: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[pd.Series, pd.Series, pd.Series]:
    line = ema(s, fast) - ema(s, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def adx(df: pd.DataFrame, n: int = 14) -> tuple[pd.Series, pd.Series, pd.Series]:
    up = df["high"].diff()
    dn = -df["low"].diff()
    plus_dm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    tr = atr(df, n)
    pdi = 100 * plus_dm.ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / tr
    mdi = 100 * minus_dm.ewm(alpha=1 / n, adjust=False, min_periods=n).mean() / tr
    dx = (100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)).fillna(0)
    return dx.ewm(alpha=1 / n, adjust=False, min_periods=n).mean(), pdi, mdi


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> tuple[pd.Series, pd.Series, pd.Series]:
    mid = sma(s, n)
    sd = s.rolling(n, min_periods=n).std(ddof=0)
    return mid, mid + k * sd, mid - k * sd


def rolling_percentile(s: pd.Series, n: int = 250) -> pd.Series:
    """Percentile rank (0..1) of the current value within the trailing window (vectorised)."""
    from numpy.lib.stride_tricks import sliding_window_view
    v = s.to_numpy(dtype=float)
    out = np.full(v.size, np.nan)
    if v.size >= n:
        w = sliding_window_view(v, n)
        with np.errstate(invalid="ignore"):
            out[n - 1:] = (w[:, :-1] < w[:, -1:]).mean(axis=1)
        out[n - 1:][np.isnan(w[:, -1])] = np.nan
    return pd.Series(out, index=s.index)


def donchian(df: pd.DataFrame, n: int = 20) -> tuple[pd.Series, pd.Series]:
    """Highest high / lowest low of the PREVIOUS n bars (excludes current bar)."""
    return df["high"].shift(1).rolling(n).max(), df["low"].shift(1).rolling(n).min()


def supertrend(df: pd.DataFrame, atr_s: pd.Series, mult: float = 3.0) -> tuple[pd.Series, pd.Series]:
    """Classic Supertrend (ATR bands that only ratchet with the trend). Returns (line, direction)."""
    hl2 = ((df["high"] + df["low"]) / 2).to_numpy()
    a = atr_s.to_numpy()
    c = df["close"].to_numpy()
    n = len(c)
    upper, lower = hl2 + mult * a, hl2 - mult * a
    fu, fl = upper.copy(), lower.copy()
    line = np.full(n, np.nan)
    d = np.zeros(n)
    for i in range(1, n):
        if np.isnan(a[i]) or np.isnan(a[i - 1]):
            continue
        fu[i] = upper[i] if (upper[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lower[i] if (lower[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        prev = d[i - 1] if d[i - 1] != 0 else 1
        if prev == 1:
            d[i] = -1 if c[i] < fl[i] else 1
        else:
            d[i] = 1 if c[i] > fu[i] else -1
        line[i] = fl[i] if d[i] == 1 else fu[i]
    return pd.Series(line, index=df.index), pd.Series(d, index=df.index)


def rolling_vwap(df: pd.DataFrame, n: int = 50) -> pd.Series:
    """Volume-weighted typical price over the last n bars. Markets without volume (spot forex
    from free feeds) fall back to an equal-weighted typical price."""
    tp = (df["high"] + df["low"] + df["close"]) / 3
    v = df["volume"].fillna(0)
    if v.tail(500).sum() <= 0:
        return tp.rolling(n).mean()
    pv = (tp * v).rolling(n).sum()
    vs = v.rolling(n).sum().replace(0, np.nan)
    return (pv / vs).fillna(tp.rolling(n).mean())


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    """Add the standard feature set used by strategies and agents."""
    out = df.copy()
    c = out["close"]
    out["ema20"], out["ema50"], out["ema200"] = ema(c, 20), ema(c, 50), ema(c, 200)
    out["atr"] = atr(out, 14)
    out["atr_pct"] = rolling_percentile(out["atr"] / c, 250)
    out["rsi"] = rsi(c, 14)
    out["macd"], out["macd_sig"], out["macd_hist"] = macd(c)
    out["adx"], out["pdi"], out["mdi"] = adx(out, 14)
    out["bb_mid"], out["bb_up"], out["bb_lo"] = bollinger(c)
    out["bb_width"] = (out["bb_up"] - out["bb_lo"]) / out["bb_mid"]
    out["bb_width_pct"] = rolling_percentile(out["bb_width"], 250)
    out["dc_hi"], out["dc_lo"] = donchian(out, 20)
    out["vol_ma"] = sma(out["volume"], 20)
    out["rsi2"] = rsi(c, 2)
    out["sma200"] = sma(c, 200)
    out["sma5"] = sma(c, 5)
    out["dc55_hi"] = out["high"].shift(1).rolling(55).max()
    out["dc55_lo"] = out["low"].shift(1).rolling(55).min()
    # v0.2 additions: Supertrend, Keltner (for the TTM squeeze), rolling VWAP, fair-value gaps
    out["st_line"], out["st_dir"] = supertrend(out, atr(out, 10), 3.0)
    kc_mid = ema(c, 20)
    out["kc_up"], out["kc_lo"] = kc_mid + 1.5 * out["atr"], kc_mid - 1.5 * out["atr"]
    out["ttm_on"] = (out["bb_up"] < out["kc_up"]) & (out["bb_lo"] > out["kc_lo"])
    out["vwap50"] = rolling_vwap(out, 50)
    # Fair-value gap confirmed at bar t: gap between bar t-2 and bar t (bar t-1 is the impulse).
    out["fvg_bull_top"] = out["low"].where(out["low"] > out["high"].shift(2))
    out["fvg_bull_bot"] = out["high"].shift(2).where(out["low"] > out["high"].shift(2))
    out["fvg_bear_bot"] = out["high"].where(out["high"] < out["low"].shift(2))
    out["fvg_bear_top"] = out["low"].shift(2).where(out["high"] < out["low"].shift(2))
    for col in ("fvg_bull_top", "fvg_bull_bot", "fvg_bear_bot", "fvg_bear_top"):
        out[col + "_live"] = out[col].ffill(limit=12)  # a gap stays "live" for 12 bars
    return out
