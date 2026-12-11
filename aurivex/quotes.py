"""Live prices for every market, in two batch calls (Binance 24h tickers + Yahoo spark), refreshed
every 15 seconds while the laptop app runs. Powers the live market list and the moving chart."""
from __future__ import annotations

import json
import logging
import threading
import time

import httpx

from . import clock
from .config import INSTRUMENTS

log = logging.getLogger("aurivex.quotes")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AurivexPrivate/1.0"}
cache: dict[str, dict] = {}
_stop = threading.Event()
_client = httpx.Client(timeout=12, headers=UA)


def _binance(insts) -> None:
    syms = [i.provider_symbol for i in insts]
    if not syms:
        return
    r = _client.get("https://data-api.binance.vision/api/v3/ticker/24hr",
                    params={"symbols": json.dumps(syms, separators=(",", ":")), "type": "MINI"})
    by = {x["symbol"]: x for x in r.json()}
    for i in insts:
        x = by.get(i.provider_symbol)
        if not x:
            continue
        last, op = float(x["lastPrice"]), float(x["openPrice"])
        cache[i.symbol] = {"price": last, "chg": (last / op - 1) * 100 if op else 0.0, "high": float(x["highPrice"]),
                           "low": float(x["lowPrice"]), "vol": float(x.get("quoteVolume") or 0), "ts": clock.now()}


def _yahoo(insts) -> None:
    for k in range(0, len(insts), 15):
        chunk = insts[k:k + 15]
        r = _client.get("https://query1.finance.yahoo.com/v8/finance/spark",
                        params={"symbols": ",".join(i.provider_symbol for i in chunk), "range": "1d", "interval": "5m"})
        data = r.json()
        for i in chunk:
            x = data.get(i.provider_symbol) or {}
            closes = [c for c in (x.get("close") or []) if c is not None]
            if not closes:
                continue
            prev = x.get("chartPreviousClose") or x.get("previousClose") or closes[0]
            last = closes[-1]
            cache[i.symbol] = {"price": float(last), "chg": (last / prev - 1) * 100 if prev else 0.0,
                               "high": max(closes), "low": min(closes), "vol": None, "ts": clock.now()}


def refresh() -> dict:
    insts = list(INSTRUMENTS)
    for fn, group in ((_binance, [i for i in insts if i.provider == "binance"]),
                      (_yahoo, [i for i in insts if i.provider == "yahoo"])):
        try:
            fn(group)
        except Exception as e:
            log.warning("quotes %s failed: %s", fn.__name__, type(e).__name__)
    return cache


def _loop() -> None:
    while not _stop.is_set():
        refresh()
        _stop.wait(15)


def start() -> None:
    threading.Thread(target=_loop, name="aurivex-quotes", daemon=True).start()


def snapshot() -> dict:
    now = clock.now()
    return {k: {**v, "age": round(now - v["ts"], 1)} for k, v in cache.items()}


_ = time
