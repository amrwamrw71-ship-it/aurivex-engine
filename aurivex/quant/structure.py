"""Market structure: confirmed swing points, break of structure (BOS), change of character (CHoCH).

A swing at bar i is only *confirmed* k bars later, so every column here is known at its bar
without look-ahead (we shift confirmation to bar i+k).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def swings(df: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    h, l = df["high"].to_numpy(), df["low"].to_numpy()
    n = len(df)
    sh = np.full(n, np.nan)
    sl = np.full(n, np.nan)
    for i in range(k, n - k):
        if h[i] == h[i - k:i + k + 1].max():
            sh[i + k] = h[i]          # known at i+k
        if l[i] == l[i - k:i + k + 1].min():
            sl[i + k] = l[i]
    out = pd.DataFrame(index=df.index)
    out["swing_high"] = sh
    out["swing_low"] = sl
    out["last_sh"] = pd.Series(sh, index=df.index).ffill()
    out["last_sl"] = pd.Series(sl, index=df.index).ffill()
    return out


def structure(df: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Adds trend_struct: +1 (higher highs / higher lows), -1 (lower), 0 (mixed),
    and bos: +1/-1 on the bar that closes beyond the last confirmed swing."""
    sw = swings(df, k)
    sh_vals = sw["swing_high"].dropna()
    sl_vals = sw["swing_low"].dropna()
    hh = (sh_vals > sh_vals.shift(1)).reindex(df.index).ffill()
    hl = (sl_vals > sl_vals.shift(1)).reindex(df.index).ffill()
    lh = (sh_vals < sh_vals.shift(1)).reindex(df.index).ffill()
    ll = (sl_vals < sl_vals.shift(1)).reindex(df.index).ffill()
    up = (hh.fillna(False).astype(bool) & hl.fillna(False).astype(bool))
    dn = (lh.fillna(False).astype(bool) & ll.fillna(False).astype(bool))
    out = sw.copy()
    out["trend_struct"] = np.where(up, 1, np.where(dn, -1, 0))
    c = df["close"]
    prev_sh, prev_sl = sw["last_sh"].shift(1), sw["last_sl"].shift(1)
    out["bos"] = np.where((c > prev_sh) & (c.shift(1) <= prev_sh), 1,
                          np.where((c < prev_sl) & (c.shift(1) >= prev_sl), -1, 0))
    return out
