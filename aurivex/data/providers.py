"""Market-data providers behind one interface, so a provider can be swapped by config.

Free sources (personal use):
- Binance public market-data mirror (data-api.binance.vision) for crypto.
- Yahoo Finance chart endpoint for metals, forex, indices, stocks.
Both are for personal/research use; commercial redistribution needs a licensed provider.
"""
from __future__ import annotations

import time
from typing import Protocol

import httpx
import numpy as np
import pandas as pd

from .. import clock
from ..config import Instrument

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AurivexPrivate/0.1"}
COLUMNS = ["open", "high", "low", "close", "volume"]


class Provider(Protocol):
    def fetch(self, inst: Instrument, timeframe: str, bars: int) -> pd.DataFrame: ...


HEALTH: dict[str, dict] = {}  # host -> {"ok": ts, "err": ts, "error": str, "calls": n}


def _mark(url: str, ok: bool, err: str = "") -> None:
    host = httpx.URL(url).host
    h = HEALTH.setdefault(host, {"ok": None, "err": None, "error": "", "calls": 0})
    h["calls"] += 1
    if ok:
        h["ok"] = time.time()
    else:
        h.update(err=time.time(), error=err)


def get_with_retry(client: httpx.Client, url: str, params: dict, attempts: int = 4) -> httpx.Response:
    """Free endpoints drop connections now and then: retry with backoff."""
    last = None
    for k in range(attempts):
        try:
            r = client.get(url, params=params)
            if r.status_code in (429, 500, 502, 503, 504):
                raise httpx.HTTPStatusError(f"status {r.status_code}", request=r.request, response=r)
            r.raise_for_status()
            _mark(url, True)
            return r
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            last = e
            _mark(url, False, type(e).__name__)
            time.sleep(1.5 * (k + 1))
    raise last


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], tz="UTC", name="time"))


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    return out.dropna(subset=["close"])


class BinanceProvider:
    BASE = "https://data-api.binance.vision/api/v3/klines"
    TF = {"1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "1h", "4h": "4h", "1d": "1d", "1w": "1w"}
    MS = {"1m": 60_000, "30m": 1_800_000, "1w": 604_800_000, "5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}

    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(timeout=20, headers=UA)

    def fetch(self, inst: Instrument, timeframe: str, bars: int) -> pd.DataFrame:
        rows: list[list] = []
        end_time: int | None = None
        remaining = bars
        while remaining > 0:
            limit = min(1000, remaining)
            params = {"symbol": inst.provider_symbol, "interval": self.TF[timeframe], "limit": limit}
            if end_time is not None:
                params["endTime"] = end_time
            r = get_with_retry(self.client, self.BASE, params)
            chunk = r.json()
            if not chunk:
                break
            rows = chunk + rows
            remaining -= len(chunk)
            end_time = chunk[0][0] - 1
            if len(chunk) < limit:
                break
            time.sleep(0.15)
        if not rows:
            return _empty()
        df = pd.DataFrame(rows, columns=[
            "t", "open", "high", "low", "close", "volume", "ct", "qv", "n", "tb", "tq", "ig"])
        df["time"] = pd.to_datetime(df["t"], unit="ms", utc=True)
        df = df.set_index("time")[COLUMNS].astype(float)
        # drop the still-forming candle so signals only use closed bars
        now_ms = clock.now() * 1000
        if len(df) and rows[-1][6] > now_ms:
            df = df.iloc[:-1]
        return df[~df.index.duplicated(keep="last")].sort_index()


STEP = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}
FEED_PAUSE_S = 20 * 60      # no trade for this long = the session is over: its last (shorter) candle is complete


def closed_only(df: pd.DataFrame, timeframe: str, traded_until: float, as_of: float, session_start: float = 0) -> pd.DataFrame:
    """Only candles whose data is all there. Yahoo ends the series with a row for the latest price, stamped with the second of
    the last trade, right after the candle that is still forming; and for futures and some indices the data is about 10 minutes
    late. So a candle counts as closed when the feed has traded past its end (traded_until), or when it is over and the market
    has stopped trading. An index is still marked for an hour after its close, on one more row without any movement: not a candle.
    attrs["next_since"] = when the first candle after the last closed one began (None: not seen yet)."""
    step, ts = STEP[timeframe], (df.index.astype("datetime64[ns, UTC]").asi8 // 10**9).tolist()
    n = len(ts)
    intraday = step < 86400
    quiet = as_of - traded_until > FEED_PAUSE_S
    ohlc = df[["open", "high", "low", "close"]].to_numpy() if intraday else None
    while n:
        end = ts[n - 1] + step
        live_row = intraday and (ohlc[n - 1].min() == ohlc[n - 1].max() or ts[n - 1] >= traded_until or n > 1 and ts[n - 1] - ts[n - 2] < step)
        if live_row or end > as_of or (intraday and end > traded_until and not quiet):
            n -= 1
        else:
            break
    out = df.iloc[:n].copy()
    later = [t for t in ts[n:] if n and t >= ts[n - 1] + step]
    since = later[0] if later else None
    if since and not intraday and 0 < session_start <= since:
        since = max(session_start, ts[n - 1] + step)           # the day under way has only the price row, stamped now, not when the day began
    out.attrs["next_since"] = since
    return out


class YahooProvider:
    BASE = "https://query1.finance.yahoo.com/v8/finance/chart/"
    # (yahoo interval, max range) — 4h is resampled from 1h
    TF = {"1m": ("1m", "7d"), "5m": ("5m", "59d"), "15m": ("15m", "59d"), "30m": ("30m", "59d"), "1h": ("60m", "729d"),
          "4h": ("60m", "729d"), "1d": ("1d", "10y"), "1w": ("1wk", "10y")}
    if __import__("os").environ.get("AURIVEX_LIGHT"):
        TF = {"1m": ("1m", "2d"), "5m": ("5m", "5d"), "15m": ("15m", "15d"), "30m": ("30m", "30d"), "1h": ("60m", "200d"),
              "4h": ("60m", "200d"), "1d": ("1d", "3y"), "1w": ("1wk", "10y")}

    RAW_TTL = 240  # 1h and 4h share one 60m download (fewer requests -> no rate limits)

    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(timeout=25, headers=UA)
        self._raw: dict[tuple[str, str], tuple[float, dict]] = {}

    def _download(self, ysym: str, interval: str, rng: str) -> dict:
        key = (ysym, interval)
        hit = self._raw.get(key)
        if hit and time.time() - hit[0] < self.RAW_TTL:
            return hit[1]
        r = get_with_retry(self.client, self.BASE + ysym, {"interval": interval, "range": rng, "includePrePost": "false"})
        data = r.json()
        self._raw[key] = (time.time(), data)
        return data

    def fetch_symbol(self, ysym: str, timeframe: str) -> pd.DataFrame:
        interval, rng = self.TF[timeframe]
        res = self._download(ysym, interval, rng)["chart"]["result"]
        if not res or "timestamp" not in res[0]:
            return _empty()
        res = res[0]
        q = res["indicators"]["quote"][0]
        df = pd.DataFrame({
            "open": q.get("open"), "high": q.get("high"), "low": q.get("low"),
            "close": q.get("close"), "volume": q.get("volume"),
        }, index=pd.to_datetime(res["timestamp"], unit="s", utc=True))
        df.index.name = "time"
        df = df.astype(float).dropna(subset=["open", "high", "low", "close"])
        df["volume"] = df["volume"].fillna(0)
        df = df[~df.index.duplicated(keep="last")].sort_index()
        # what the download knew, not what the clock says now: the same download serves for RAW_TTL seconds
        as_of = min(clock.now(), self._raw[(ysym, interval)][0]) if (ysym, interval) in self._raw else clock.now()
        meta = res.get("meta") or {}
        until = float(meta.get("regularMarketTime") or as_of)
        start = float(((meta.get("currentTradingPeriod") or {}).get("regular") or {}).get("start") or 0)
        if timeframe == "4h":
            df = resample(df, "4h")
        return closed_only(df, timeframe, until, as_of, start)

    def fetch(self, inst: Instrument, timeframe: str, bars: int) -> pd.DataFrame:
        df = self.fetch_symbol(inst.provider_symbol, timeframe)
        out = df.tail(bars)
        out.attrs.update(df.attrs)
        return out


class SyntheticProvider:
    """Deterministic random-walk data for tests and offline demos (never shown as real)."""

    def fetch(self, inst: Instrument, timeframe: str, bars: int, seed: int = 7) -> pd.DataFrame:
        rng = np.random.default_rng(seed + len(inst.symbol))
        step = {"1m": "1min", "30m": "30min", "1w": "7D", "5m": "5min", "15m": "15min", "1h": "1h", "4h": "4h", "1d": "1D"}[timeframe]
        idx = pd.date_range(end=pd.Timestamp("2026-01-01", tz="UTC"), periods=bars, freq=step, name="time")
        drift = np.sin(np.linspace(0, 12, bars)) * 0.0008
        rets = drift + rng.normal(0, 0.004, bars)
        close = 100 * np.exp(np.cumsum(rets))
        open_ = np.r_[close[0], close[:-1]]
        spread = np.abs(rng.normal(0, 0.003, bars)) * close
        high = np.maximum(open_, close) + spread
        low = np.minimum(open_, close) - spread
        vol = rng.integers(100, 1000, bars).astype(float)
        return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": vol}, index=idx)


_PRICE_CLIENT = httpx.Client(timeout=10, headers=UA)


def last_price(inst: Instrument) -> float | None:
    """Latest traded/quoted price (live-ish, free). None when unavailable. Never raises."""
    try:
        if inst.provider == "binance":
            r = _PRICE_CLIENT.get("https://data-api.binance.vision/api/v3/ticker/price",
                                  params={"symbol": inst.provider_symbol})
            return float(r.json()["price"])
        if inst.provider == "yahoo":
            r = _PRICE_CLIENT.get(YahooProvider.BASE + inst.provider_symbol, params={"interval": "1m", "range": "1d"})
            meta = r.json()["chart"]["result"][0]["meta"]
            v = meta.get("regularMarketPrice")
            return float(v) if v is not None else None
    except Exception:
        return None
    return None


_PROVIDERS: dict[str, Provider] = {}


def get_provider(name: str) -> Provider:
    if name not in _PROVIDERS:
        _PROVIDERS[name] = {"binance": BinanceProvider, "yahoo": YahooProvider,
                            "synthetic": SyntheticProvider}[name]()
    return _PROVIDERS[name]
