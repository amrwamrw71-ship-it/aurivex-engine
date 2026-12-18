"""Gold London-open breakout, 5-minute, PAPER ONLY (owner's ask 2026-12-18: "a gold scalp, 3-4 trades a day, install it").

Backtest (research/gold_scalp_study.py, HistData gold 5m 2015 -> Nov 2026, spread max(0.30, 0.01%)): this was the
closest of 6 new gold ideas, but it did NOT pass: 2015-2022 +0.01R per trade (817 trades, WR 45%), 2023-2026
+0.08R (383 trades, WR 49%); only 1 of 12 settings was positive before 2023. So it never sends real orders:
each day it follows the setup on Telegram as an experiment (about 1 trade a day).

Rules (same as the backtest): Asian range = high/low from 19:00 to 02:00 New York. Between 02:00 and 06:00 NY, the first
5m CLOSE above the range buys (below sells), only in the 1h trend (EMA20 vs EMA50 and close vs EMA50). Entry at that
close, stop at the other side of the range (min 0.5 x ATR 5m), target 2R, closed at market at 11:00 NY.
"""
from __future__ import annotations

import logging

import pandas as pd

from . import clock, db, notify

log = logging.getLogger("aurivex.goldlondon")
KEY = "gold_london_paper"
FEED = "GC=F"
SPREAD = 0.35


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)
    s.setdefault("trades", [])
    return s


def _trend(h1: pd.DataFrame, t: pd.Timestamp) -> int:
    h = h1[h1.index + pd.Timedelta(hours=1) <= t]
    if len(h) < 60:
        return 0
    c = h["close"]
    e20, e50 = c.ewm(span=20, adjust=False).mean().iloc[-1], c.ewm(span=50, adjust=False).mean().iloc[-1]
    last = c.iloc[-1]
    return 1 if (e20 > e50 and last > e50) else -1 if (e20 < e50 and last < e50) else 0


def find_today(m5: pd.DataFrame, h1: pd.DataFrame, now: pd.Timestamp) -> dict | None:
    ny_now = now.tz_convert("America/New_York")
    day = ny_now.normalize()
    r0, r1 = day - pd.Timedelta(hours=5), day + pd.Timedelta(hours=2)          # 19:00 yesterday -> 02:00 today
    ny = m5.index.tz_convert("America/New_York")
    rng = m5[(ny >= r0) & (ny < r1)]
    if len(rng) < 30:
        return None
    hi, lo = float(rng["high"].max()), float(rng["low"].min())
    c, h, l = m5["close"], m5["high"], m5["low"]
    atr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1).ewm(alpha=1 / 14, adjust=False).mean()
    win = m5[(ny >= r1) & (ny < day + pd.Timedelta(hours=6))]
    for t, b in win.iterrows():
        if t + pd.Timedelta(minutes=5) > now:
            break                                     # candle not closed yet
        d = 1 if b["close"] > hi else -1 if b["close"] < lo else 0
        if not d:
            continue
        if _trend(h1, t + pd.Timedelta(minutes=5)) != d:
            return {"id": str(day.date()), "skip": True}
        e = float(b["close"])
        sd = max((e - (lo if d > 0 else hi)) * d, 0.5 * float(atr.loc[t]))
        return {"id": str(day.date()), "dir": d, "entry": e, "stop": e - d * sd, "target": e + d * 2 * sd,
                "t": (t + pd.Timedelta(minutes=5)).isoformat(), "end": (day + pd.Timedelta(hours=11)).tz_convert("UTC").isoformat(),
                "status": "open"}
    return None


def follow(p: dict, m5: pd.DataFrame, now: pd.Timestamp) -> str | None:
    after = m5[m5.index >= pd.Timestamp(p["t"])]
    d, res = p["dir"], None
    for t, b in after.iterrows():
        if t >= pd.Timestamp(p["end"]):
            res = float(b["open"])
            break
        if (d == 1 and b["low"] <= p["stop"]) or (d == -1 and b["high"] >= p["stop"]):
            res = p["stop"]
            break
        if (d == 1 and b["high"] >= p["target"]) or (d == -1 and b["low"] <= p["target"]):
            res = p["target"]
            break
    if res is None and now >= pd.Timestamp(p["end"]) + pd.Timedelta(minutes=10) and len(after):
        res = float(after["close"].iloc[-1])
    if res is None:
        return None
    risk = abs(p["entry"] - p["stop"])
    p["r"] = round((res - p["entry"]) * d / risk - SPREAD / risk, 2)
    p["status"] = "win" if p["r"] > 0 else "loss"
    return f"🧪 كسر لندن للذهب (تجريبي): {'✅ ربح' if p['r'] > 0 else '❌ خسارة'} {p['r']:+.2f}R"


def run_once() -> list[str]:
    s = state()
    if not s["on"]:
        return []
    now = pd.Timestamp(clock.now(), unit="s", tz="UTC")
    ny = now.tz_convert("America/New_York")
    if ny.weekday() >= 5 and not any(p.get("status") == "open" for p in s["trades"]):
        return []
    ev: list[str] = []
    try:
        from .data.providers import YahooProvider
        yp = YahooProvider()
        m5 = yp.fetch_symbol(FEED, "5m")[["open", "high", "low", "close"]]
        for p in s["trades"]:
            if p.get("status") == "open":
                line = follow(p, m5, now)
                if line:
                    ev.append(line)
        day_id = str(ny.normalize().date())
        if not any(p["id"] == day_id for p in s["trades"]) and 2 <= ny.hour < 6 and ny.weekday() < 5:
            h1 = yp.fetch_symbol(FEED, "1h")[["open", "high", "low", "close"]]
            p = find_today(m5, h1, now)
            if p:
                s["trades"].append(p)
                if not p.get("skip"):
                    side = "شراء" if p["dir"] == 1 else "بيع"
                    ev.append(f"🧪 كسر لندن للذهب (تجريبي، بدون مال): {side} عند {p['entry']:.2f} · هدف {p['target']:.2f} · وقف {p['stop']:.2f}")
    except Exception:
        log.warning("gold london paper failed", exc_info=True)
    s["trades"] = s["trades"][-300:]
    db.kv_set(KEY, s)
    for e in ev:
        try:
            notify.tg_send(e, silent=True)
        except Exception:
            pass
    return ev


def command(text: str) -> str | None:
    """Telegram: «ذهب تجريبي» / «كسر لندن» shows the paper results."""
    t = text.strip()
    if not (("ذهب" in t and "تجريب" in t) or "كسر لندن" in t):
        return None
    s = state()
    closed = [p for p in s["trades"] if p.get("status") in ("win", "loss")]
    w = sum(1 for p in closed if p["status"] == "win")
    lines = ["🧪 كسر لندن للذهب 5 دقائق (تجريبي بدون مال)",
             "الاختبار 2015-2026: أقرب فكرة سكالب للذهب لكنها لم تنجح بشكل كافٍ (+0.01R قبل 2023، +0.08R بعدها)، لذلك لا تدخل الحساب الحقيقي."]
    if closed:
        lines.append(f"النتائج الحية: {len(closed)} صفقة · فوز {w} ({w / len(closed):.0%}) · مجموع {sum(p['r'] for p in closed):+.2f}R")
    else:
        lines.append("لا توجد صفقات مغلقة بعد.")
    return "\n".join(lines)
