"""Trusted clock. The host machine's clock may be wrong, so we sync an offset from an
internet time source (Binance server time, falling back to an HTTP Date header)."""
from __future__ import annotations

import email.utils
import threading
import time

import httpx

_offset = 0.0
_synced_at = 0.0
_lock = threading.Lock()
RESYNC_SECONDS = 3600


def sync() -> float:
    global _offset, _synced_at
    off = None
    try:
        r = httpx.get("https://data-api.binance.vision/api/v3/time", timeout=8)
        off = r.json()["serverTime"] / 1000 - time.time()
    except Exception:
        try:
            r = httpx.head("https://query1.finance.yahoo.com/", timeout=8)
            off = email.utils.parsedate_to_datetime(r.headers["date"]).timestamp() - time.time()
        except Exception:
            off = None
    with _lock:
        if off is not None:
            _offset = off
        _synced_at = time.time()
    return _offset


def now() -> float:
    """Current UTC epoch seconds, corrected."""
    if time.time() - _synced_at > RESYNC_SECONDS:
        sync()
    return time.time() + _offset


def offset() -> float:
    return _offset


def set_offset_for_tests(value: float) -> None:
    global _offset, _synced_at
    _offset, _synced_at = value, time.time()
