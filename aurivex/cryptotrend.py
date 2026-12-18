"""Crypto long-only trend following (research/edge3_study.py + edge3_confirm.py, 2026-12-18), an ADDITION to the robot.

The only family that passed round 3 (documented edges) and its confirmation (spread x2, swap 40%/yr, entry one day late,
beats random timing p=0.00 on the 9 Headway coins; weak but positive on fresh coins):
  For each coin, at the UTC daily close: score = mean of [20/60/120-day return > 0] and [close > SMA50 / SMA100] (0..1).
  Weight = score x (10%/yr volatility target / 60-day realised volatility, max 3). Long only, flat otherwise.
  Rebalance only when the weight turns on/off or drifts more than 25%.
Backtest (stress + late): Headway coins portfolio 2019-2022 Sharpe 1.48 (+16.7%/yr), 2023-2026 Sharpe 0.56 (+6.2%/yr),
max drawdown ~17% vs ~30% for buy-and-hold; it mainly avoids crypto crashes (2022: -13% vs -22%). Win rate per trade
~25%: many small losses, few big wins.
mode "paper" (default) = follow the portfolio with no orders and report on Telegram. Nothing existing is changed.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import clock, db, notify
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.cryptotrend")
KEY = "crypto_trend"
COINS = ["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD", "DOGEUSD", "ADAUSD", "BNBUSD", "LINKUSD", "AVAXUSD"]
COST = 0.0012          # round trip as a fraction of price (Headway crypto spread, conservative)
SWAP_DAY = 0.20 / 365
TV = 0.10


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)
    s.setdefault("mode", "paper")
    s.setdefault("held", {})       # coin -> weight held now
    s.setdefault("last_day", "")
    s.setdefault("equity", 1.0)
    s.setdefault("start", "")
    s.setdefault("days", [])       # [day, portfolio return]
    return s


def weights(close: pd.Series) -> pd.Series:
    c = close
    parts = [(c / c.shift(L) - 1 > 0).astype(float) for L in (20, 60, 120)]
    parts += [(c > c.rolling(n).mean()).astype(float) for n in (50, 100)]
    w = sum(parts) / len(parts)
    w[c.rolling(120).count() < 120] = 0.0
    vol = c.pct_change().rolling(60).std() * np.sqrt(365)
    return (w * (TV / vol).clip(upper=3.0)).fillna(0.0)


def _daily(sym: str) -> pd.Series:
    from .data.providers import YahooProvider
    df = YahooProvider().fetch_symbol(sym[:-3] + "-USD", "1d")
    if not len(df):
        return pd.Series(dtype=float)
    s = df["close"].copy()
    s.index = pd.to_datetime(s.index.tz_convert("UTC").date)
    s = s[~s.index.duplicated(keep="last")]
    today = pd.Timestamp(pd.Timestamp(clock.now(), unit="s", tz="UTC").date())
    return s[s.index < today]          # closed days only


def run_once() -> list[str]:
    s = state()
    if not s["on"]:
        return []
    now = pd.Timestamp(clock.now(), unit="s", tz="UTC")
    day = str((now - pd.Timedelta(days=1)).date())
    if s["last_day"] == day or (now - now.normalize()) < pd.Timedelta(minutes=20):
        return []
    closes = {}
    for sym in COINS:
        try:
            c = _daily(sym)
            if len(c) > 200 and str(c.index[-1].date()) == day:
                closes[sym] = c
        except Exception:
            log.warning("crypto trend data %s failed", sym, exc_info=True)
    if len(closes) < 6:
        return []
    ev, rets, changes = [], [], []
    for sym, c in closes.items():
        held = float(s["held"].get(sym, 0.0))
        ret = float(c.iloc[-1] / c.iloc[-2] - 1) if s["last_day"] else 0.0
        w = float(weights(c).iloc[-1])
        new = held
        if np.sign(w) != np.sign(held) or (held and abs(w - held) > 0.25 * abs(held)):
            new = w
        rets.append(held * ret - abs(new - held) * COST - held * SWAP_DAY)
        if (held > 0) != (new > 0):
            changes.append((sym, new > 0, float(c.iloc[-1])))
        s["held"][sym] = round(new, 4)
    port = float(np.mean(rets)) * 2.0
    if s["last_day"]:
        s["equity"] = round(s["equity"] * (1 + port), 6)
        s["days"] = (s["days"] + [[day, round(port, 5)]])[-400:]
    else:
        s["start"] = day
    s["last_day"] = day
    db.kv_set(KEY, s)
    tag = "تجريبي بدون مال" if s["mode"] == "paper" else "حقيقي"
    for sym, on, px in changes:
        name = INSTRUMENT_MAP[sym].name_ar if sym in INSTRUMENT_MAP else sym
        ev.append(f"📈 اتجاه الكريبتو ({tag}): {'شراء' if on else 'خروج من'} {name} عند {px:.5g}")
    if changes:
        ev.append(f"📈 اتجاه الكريبتو: النتيجة منذ {s['start']}: {(s['equity'] - 1) * 100:+.1f}% · "
                  f"داخل الآن: {sum(1 for v in s['held'].values() if v > 0)} من {len(COINS)}")
    for e in ev:
        try:
            notify.tg_send(e, silent=True)
        except Exception:
            pass
    return ev


def command(text: str) -> str | None:
    """Telegram: «اتجاه الكريبتو» shows positions and the live (paper) result."""
    t = text.strip()
    if "اتجاه" not in t or not any(w in t for w in ("كريبتو", "الكريبتو", "العملات الرقمية")):
        return None
    s = state()
    inn = [INSTRUMENT_MAP[k].name_ar if k in INSTRUMENT_MAP else k for k, v in s["held"].items() if v > 0]
    lines = ["📈 تتبع اتجاه العملات الرقمية (شراء فقط، يومي)",
             f"الوضع: {'تجريبي بدون مال' if s['mode'] == 'paper' else 'حقيقي'}",
             "الاختبار 2019-2026 بتكاليف مضاعفة: +6% إلى +17% سنوياً، أقصى هبوط ~17% (الشراء والاحتفاظ ~30%).",
             f"داخل الآن: {', '.join(inn) if inn else 'لا شيء (السوق هابط)'}"]
    if s["start"]:
        lines.append(f"النتيجة الحية منذ {s['start']}: {(s['equity'] - 1) * 100:+.1f}%")
    return "\n".join(lines)
