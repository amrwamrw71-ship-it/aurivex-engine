"""Cached market-data access + data-quality gate (the Data Quality agent's rules)."""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass

import pandas as pd

from .. import clock
from ..config import INSTRUMENT_MAP, Instrument
from .providers import STEP, get_provider

# Cache TTL per timeframe (seconds) — the "quota guardian": never re-download within the TTL.
TTL = {"1m": 30, "30m": 180, "1w": 6 * 3600, "5m": 60, "15m": 120, "1h": 300, "4h": 900, "1d": 3600}
BARS = {"1m": 1500, "30m": 3000, "1w": 600, "5m": 8000, "15m": 6000, "1h": 12000, "4h": 4000, "1d": 2500}
if os.environ.get("AURIVEX_LIGHT"):  # cloud scanner: just enough history for live signals
    BARS = {"1m": 600, "30m": 900, "1w": 300, "5m": 900, "15m": 900, "1h": 1000, "4h": 700, "1d": 450}
MAX_STALENESS = {"1m": 6 * 60, "30m": 3 * 1800, "1w": 9 * 86400, "5m": 4 * 300, "15m": 3 * 900, "1h": 3 * 3600, "4h": 3 * 14400, "1d": 4 * 86400}


@dataclass
class Quality:
    ok: bool
    reason: str = ""
    stale_seconds: float = 0.0


_cache: dict[tuple[str, str], tuple[float, pd.DataFrame]] = {}
_lock = threading.Lock()


def get_bars(symbol: str, timeframe: str, force: bool = False) -> pd.DataFrame:
    inst = INSTRUMENT_MAP[symbol]
    key = (symbol, timeframe)
    with _lock:
        hit = _cache.get(key)
        if hit and not force and time.time() - hit[0] < TTL[timeframe]:
            return hit[1]
    df = get_provider(inst.provider).fetch(inst, timeframe, BARS[timeframe])
    with _lock:
        _cache[key] = (time.time(), df)
    return df


def quality(df: pd.DataFrame, inst: Instrument, timeframe: str, now: float | None = None) -> Quality:
    if df is None or len(df) < 250:
        return Quality(False, "بيانات غير كافية للتحليل")
    if df[["open", "high", "low", "close"]].isna().any().any():
        return Quality(False, "توجد قيم ناقصة في البيانات")
    if (df["high"] < df["low"]).any():
        return Quality(False, "بيانات غير متسقة (القمة أقل من القاع)")
    now = now or clock.now()
    age = now - df.index[-1].timestamp()
    limit = MAX_STALENESS[timeframe]
    if not inst.trades_24_7:
        limit += 3 * 86400  # weekends / holidays for non-crypto markets
    if age > limit:
        return Quality(False, "البيانات قديمة، والسوق مغلق أو المصدر متوقف", age)
    return Quality(True, "", age)


# A signal is worth taking only near the open of the next candle, as in the tests. Room for a scan round (~10 min) and a feed
# that is ~10 min late.
LATE = {"1m": 180, "5m": 15 * 60, "15m": 20 * 60, "30m": 30 * 60, "1h": 40 * 60, "4h": 75 * 60, "1d": 3 * 3600, "1w": 12 * 3600}


def lateness(df: pd.DataFrame, timeframe: str, bar_time: pd.Timestamp, now: float | None = None) -> float:
    """Seconds since the candle after bar_time began. Closed hours do not count: after a weekend or a night the next candle
    begins when the market opens again. When the feed shows no later candle, the time since bar_time ended."""
    end = bar_time.timestamp() + STEP[timeframe]
    return (now or clock.now()) - max(end, df.attrs.get("next_since") or 0)
