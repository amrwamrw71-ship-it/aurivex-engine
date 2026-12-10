"""Market regime classification (deterministic, explainable)."""
from __future__ import annotations

import pandas as pd

REGIME_AR = {
    "trend_up": "اتجاه صاعد",
    "trend_down": "اتجاه هابط",
    "range": "تذبذب عرضي",
    "volatile": "تقلب حاد",
    "quiet": "هدوء وانضغاط",
}


def classify(row: pd.Series) -> str:
    """row must contain ema50, ema200, adx, atr_pct, bb_width_pct, close."""
    atr_pct = row.get("atr_pct")
    if pd.notna(atr_pct) and atr_pct > 0.92:
        return "volatile"
    adx_v = row.get("adx", 0) or 0
    if adx_v >= 22:
        if row["close"] > row["ema50"] > row["ema200"]:
            return "trend_up"
        if row["close"] < row["ema50"] < row["ema200"]:
            return "trend_down"
    bbw = row.get("bb_width_pct")
    if pd.notna(bbw) and bbw < 0.15:
        return "quiet"
    return "range"


def regime_series(df: pd.DataFrame) -> pd.Series:
    """Vectorised equivalent of classify()."""
    import numpy as np
    c, e50, e200 = df["close"], df["ema50"], df["ema200"]
    up = (c > e50) & (e50 > e200)
    dn = (c < e50) & (e50 < e200)
    adx_ok = df["adx"].fillna(0) >= 22
    vol = df["atr_pct"].fillna(0) > 0.92
    quiet = df["bb_width_pct"].fillna(1) < 0.15
    out = np.where(vol, "volatile",
          np.where(adx_ok & up, "trend_up",
          np.where(adx_ok & dn, "trend_down",
          np.where(quiet, "quiet", "range"))))
    return pd.Series(out, index=df.index)


def trend_series(df: pd.DataFrame) -> pd.Series:
    import numpy as np
    c, e50, e200 = df["close"], df["ema50"], df["ema200"]
    return pd.Series(np.where((c > e50) & (e50 > e200), 1, np.where((c < e50) & (e50 < e200), -1, 0)), index=df.index)


def trend_dir(row: pd.Series) -> int:
    if row["close"] > row["ema50"] > row["ema200"]:
        return 1
    if row["close"] < row["ema50"] < row["ema200"]:
        return -1
    return 0
