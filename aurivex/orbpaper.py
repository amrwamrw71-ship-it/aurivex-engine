"""Nasdaq 9:30 opening-range breakout, 15-minute, PAPER ONLY (owner's ask 2026-12-17: "install it").

Backtest (research/scalp60_study.py, HistData 2023 -> Dec 2026, spread 1.5 points): win rate 72-78%, but the
average trade was -0.06R after the spread (small target 0.5 ATR, big stop 1.5 ATR), so it is NOT sent to the
real account. Each New York day it records the first 15m close beyond the 9:30-9:45 range (before 11:30 NY),
follows it on 1-minute bars and reports the result on Telegram as an experiment. No orders.

Rules (same as the backtest): range = high/low of the 9:30 15m candle; first 15m CLOSE above the high -> buy,
below the low -> sell; entry at that close; target 0.5 x ATR(14, 15m), stop 1.5 x ATR; stop first if both are in
one minute; closed at market after 24 candles (6 hours).
"""
from __future__ import annotations

import logging

import pandas as pd

from . import brokerscan, clock, db, notify
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.orbpaper")
KEY = "orb_paper"
SYMBOL = "NAS100"
TP_ATR, SL_ATR, HOLD_MIN = 0.5, 1.5, 24 * 15


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)
    s.setdefault("trades", [])
    return s


def _atr(df: pd.DataFrame) -> pd.Series:
    c, h, l = df["close"], df["high"], df["low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / 14, adjust=False).mean()


def find_today(m15: pd.DataFrame, now: pd.Timestamp) -> dict | None:
    ny = m15.index.tz_convert("America/New_York")
    day = now.tz_convert("America/New_York").normalize()
    today = m15[(ny >= day) & (ny < day + pd.Timedelta(days=1))]
    if today.empty:
        return None
    tny = today.index.tz_convert("America/New_York")
    first = today[tny == day + pd.Timedelta(hours=9, minutes=30)]
    if first.empty:
        return None
    hi, lo = float(first["high"].iloc[0]), float(first["low"].iloc[0])
    atr = _atr(m15)
    prev = None
    for t, r in today.iterrows():
        tn = t.tz_convert("America/New_York")
        if tn < day + pd.Timedelta(hours=9, minutes=45):
            prev = r
            continue
        if tn >= day + pd.Timedelta(hours=11, minutes=30) or t + pd.Timedelta(minutes=15) > now:
            break                                   # outside the window, or the candle has not closed yet
        d = 1 if (r["close"] > hi and prev["close"] <= hi) else (-1 if (r["close"] < lo and prev["close"] >= lo) else 0)
        if d:
            a = float(atr.loc[t])
            e = float(r["close"])
            return {"id": f"{day.date()}", "dir": d, "entry": e, "target": e + d * TP_ATR * a, "stop": e - d * SL_ATR * a,
                    "t": (t + pd.Timedelta(minutes=15)).isoformat(), "status": "open"}
        prev = r
    return None


def follow(p: dict, m1: pd.DataFrame, spread: float) -> str | None:
    after = m1[m1.index >= pd.Timestamp(p["t"])]
    d, res = p["dir"], None
    for t, r in after.iterrows():
        if (d == 1 and r["low"] <= p["stop"]) or (d == -1 and r["high"] >= p["stop"]):
            res = p["stop"]
            break
        if (d == 1 and r["high"] >= p["target"]) or (d == -1 and r["low"] <= p["target"]):
            res = p["target"]
            break
    if res is None and clock.now() > pd.Timestamp(p["t"]).timestamp() + HOLD_MIN * 60 and len(after):
        res = float(after["close"].iloc[-1])
    if res is None:
        return None
    risk = abs(p["entry"] - p["stop"])
    p["r"] = round((res - p["entry"]) * d / risk - spread / risk, 2)
    p["status"] = "win" if p["r"] > 0 else "loss"
    return f"🧪 كسر افتتاح ناسداك (تجريبي): {'✅ ربح' if p['r'] > 0 else '❌ خسارة'} {p['r']:+.2f}R"


def run_once() -> list[str]:
    s = state()
    if not s["on"]:
        return []
    now = pd.Timestamp(clock.now(), unit="s", tz="UTC")
    nyh = now.tz_convert("America/New_York")
    if nyh.weekday() >= 5 and not any(p["status"] == "open" for p in s["trades"]):
        return []
    ev: list[str] = []
    try:
        from .data.providers import YahooProvider
        inst = INSTRUMENT_MAP[SYMBOL]
        yp = YahooProvider()
        m1 = yp.fetch_symbol(inst.provider_symbol, "1m")
        for p in s["trades"]:
            if p["status"] == "open":
                line = follow(p, m1, brokerscan.real_spread(inst))
                if line:
                    ev.append(line)
        day_id = str(nyh.normalize().date())
        if not any(p["id"] == day_id for p in s["trades"]) and 9 <= nyh.hour < 12:
            m15 = yp.fetch_symbol(inst.provider_symbol, "15m")
            p = find_today(m15, now)
            if p:
                s["trades"].append(p)
                side = "شراء" if p["dir"] == 1 else "بيع"
                ev.append(f"🧪 كسر افتتاح ناسداك (تجريبي، بدون مال): {side} عند {p['entry']:.1f} · هدف {p['target']:.1f} · "
                          f"وقف {p['stop']:.1f}")
    except Exception:
        log.warning("orb paper failed", exc_info=True)
    s["trades"] = s["trades"][-200:]
    db.kv_set(KEY, s)
    for e in ev:
        try:
            notify.tg_send(e, silent=True)
        except Exception:
            pass
    return ev


def command(text: str) -> str | None:
    """Telegram: «ناسداك تجريبي» shows the paper results."""
    t = text.strip()
    if not ("ناسداك" in t and "تجريب" in t):
        return None
    s = state()
    closed = [p for p in s["trades"] if p["status"] != "open"]
    w = sum(1 for p in closed if p["status"] == "win")
    lines = ["🧪 كسر افتتاح ناسداك 9:30 (تجريبي بدون مال)",
             "الباكتست 2023-2026: فوز 72-78% لكن متوسط الصفقة -0.06R بعد السبريد، لذلك لا يدخل الحساب الحقيقي."]
    if closed:
        lines.append(f"النتائج الحية: {len(closed)} صفقة · فوز {w} ({w / len(closed):.0%}) · مجموع {sum(p['r'] for p in closed):+.2f}R")
    else:
        lines.append("لا توجد صفقات مغلقة بعد.")
    return "\n".join(lines)
