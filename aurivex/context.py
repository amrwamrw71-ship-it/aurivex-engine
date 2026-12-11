"""Cross-market context for the agents, cached so a full scan makes at most a couple of extra calls:
the US dollar index trend (for gold and USD pairs) and the crypto Fear & Greed index."""
from __future__ import annotations

import time

_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, ttl: float, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        val = fn()
    except Exception:
        val = None
    _cache[key] = (time.time(), val)
    return val


def dxy_trend() -> int | None:
    def f():
        from .config import DXY_SYMBOL
        from .data.providers import get_provider
        from .quant.indicators import enrich
        df = get_provider("yahoo").fetch_symbol(DXY_SYMBOL, "4h")
        if len(df) < 210:
            return None
        e = enrich(df).iloc[-1]
        return 1 if e["close"] > e["ema50"] > e["ema200"] else -1 if e["close"] < e["ema50"] < e["ema200"] else 0
    return _cached("dxy", 1800, f)


def btc_trend() -> int | None:
    def f():
        from . import engine
        r = engine.features("BTCUSD", "4h", max_age=900).iloc[-1]
        return 1 if r["close"] > r["ema50"] > r["ema200"] else -1 if r["close"] < r["ema50"] < r["ema200"] else 0
    return _cached("btc", 900, f)


def crypto_mood() -> dict | None:
    def f():
        from .pricewatch import fear_greed
        return fear_greed()
    return _cached("fg", 3600, f)
