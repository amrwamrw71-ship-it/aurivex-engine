"""Three trades a day, one in the morning, one at noon, one in the afternoon (Aden time). REAL MONEY since 2026-12-24, 21:29 Aden,
by the owner's written order after he was told the results below.

Owner's ask of 2026-12-24: gold or the Nasdaq, stop 35-40 points, target 100-200 points. Tested in research/daily3_study.py on
branch research/ts-strategy: 7,200 configs, 1-minute prices 2019 -> 2026-12, the broker's measured spread, rules chosen on
2019-2022 and judged on 2023-2026. With the asked stop the plan lost on the years it had not seen (gold -0.077R, Nasdaq
-0.087R a trade). A stop about three times wider did better, but the results are not better than luck allows
among so many configs, and the rules below were picked with both periods in view. So their profit is not proven.
Orders: every slot goes to the owner's accounts as a normal signal (accounts.on_signal: 1.5% risk, 2% cap for the smallest lot, 3% daily
stop, 10% full stop, at most two trades on the same bet). It may open on top of the 3-trade limit (accounts.PLAN_PLACES). `"real": False`
in PLAN puts a slot back on paper; state/live-trading.txt = 0 stops all real trading.

One point is $0.10 on gold and 1.0 on the Nasdaq. Distances are a share of price: 120 / 450 points at the prices of the study.
A rule only sees closed 5-minute candles. A real trade starts from the price of the moment the robot sees the signal, with the same
distances; one seen more than LATE_REAL_S after its candle is only followed on paper. Stop first when both are touched in one
candle; everything is closed at 20:45 UTC, at the broker too ("close_by"). Buys pay the spread at the entry, sells at the exit."""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from . import clock, db

log = logging.getLogger("aurivex.daily3")
KEY = "daily3_paper"
FLAT_MIN = 20 * 60 + 45                 # UTC minute of the day when everything is closed
LATE_REAL_S = 12 * 60                  # the robot looks every 5 minutes
LATE_MIN = 60                           # a round this late after the window (feed or server down) still counts the trade; later it is skipped
STEP = pd.Timedelta(minutes=5)
RR = 450 / 120
PLAN = (  # slot, market, stop as a share of price, window in UTC minutes (the candle's close), stop to the entry at +1R; wr, exp, n, pf: research/daily3_late.py, entered 6 minutes late
    {"slot": "morning", "ar": "الصباح", "sym": "XAUUSD", "name": "الذهب", "stop": 12.0 / 3644.59, "win": (300, 540), "be": False, "real": True, "wr": 0.33, "exp": 0.062, "n": 1883, "pf": 1.10},
    {"slot": "noon", "ar": "الظهر", "sym": "NAS100", "name": "الناسداك", "stop": 120 / 27990.8, "win": (600, 605), "be": True, "real": True, "wr": 0.26, "exp": 0.087, "n": 2009, "pf": 1.18},
    {"slot": "afternoon", "ar": "العصر", "sym": "NAS100", "name": "الناسداك", "stop": 120 / 27990.8, "win": (870, 875), "be": False, "real": True, "wr": 0.39, "exp": 0.036, "n": 1977, "pf": 1.06},
)


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)
    s.setdefault("trades", [])
    return s


def _side(slot: str, m5: pd.DataFrame, h1: pd.DataFrame) -> pd.Series:
    """+1 buy, -1 sell, 0 nothing, for every closed 5-minute candle."""
    if slot == "morning":               # a candle whose body is 1.5 times the average range: go with it
        body = (m5["close"] - m5["open"]) / (m5["high"] - m5["low"]).rolling(24).mean()
        return np.sign(body).where(body.abs() > 1.5, 0).fillna(0)
    if slot == "noon":                  # the 1h trend
        c = h1["close"]
        tr = np.sign(c.ewm(span=20).mean() - c.ewm(span=50).mean())
        tr.index = tr.index + pd.Timedelta(hours=1)
        return tr.reindex(m5.index + STEP, method="ffill").set_axis(m5.index).fillna(0)
    return pd.Series(1.0, index=m5.index)


def find(plan: dict, m5: pd.DataFrame, h1: pd.DataFrame, day: pd.Timestamp, spread: float) -> dict | None:
    """The slot's trade of that day, at the open of the candle after the signal (or the signal's close while that is still forming)."""
    end = m5.index + STEP
    mins = (end - end.normalize()) // pd.Timedelta(minutes=1)
    ok = (end.normalize() == day) & (mins >= plan["win"][0]) & (mins < plan["win"][1]) & (_side(plan["slot"], m5, h1) != 0).to_numpy()
    if not ok.any():
        return None
    i = int(np.flatnonzero(ok)[0])
    if i + 1 < len(m5) and m5.index[i + 1] != end[i]:
        return None                     # the feed has a hole at the entry
    d, ref = int(_side(plan["slot"], m5, h1).iloc[i]), float(m5["open"].iloc[i + 1] if i + 1 < len(m5) else m5["close"].iloc[i])
    risk, e = ref * plan["stop"], ref + (spread if d == 1 else 0)
    return {"id": f"{day.date()}/{plan['slot']}", "slot": plan["slot"], "sym": plan["sym"], "dir": d, "entry": e, "stop": e - d * risk, "target": e + d * RR * risk,
            "risk": risk, "spread": spread, "be": plan["be"], "t": end[i].isoformat(), "status": "open"}


def _send(plan: dict, p: dict, m5: pd.DataFrame, now: pd.Timestamp) -> dict:
    """Publish the slot's trade to the accounts, from the newest price."""
    from . import scalper
    gap = float(m5["close"].iloc[-1]) + (p["spread"] if p["dir"] == 1 else 0) - p["entry"]
    p = {**p, **{k: p[k] + gap for k in ("entry", "stop", "target")}, "from": now.isoformat()}
    close_by = pd.Timestamp(p["t"]).normalize() + pd.Timedelta(minutes=FLAT_MIN)
    setup = {"rule": "daily3_" + plan["slot"], "name": f"الخطة اليومية: صفقة {plan['ar']}", "grade": "C", **{k: plan[k] for k in ("wr", "exp", "n", "pf")},
             "note": "صفقة من خطة الثلاث صفقات في اليوم التي طلبتها. ربحها في الاختبار صغير وغير مؤكد.",
             "sig": {"plan": KEY, "exits": "levels+be" if plan["be"] else "levels", "close_by": close_by.timestamp()}}
    p["sid"] = scalper._send(setup, {**p, "setup": p["id"], "tf": 5, "bar": p["t"]})
    return p


def follow(p: dict, m5: pd.DataFrame, now: pd.Timestamp) -> tuple[float, str] | None:
    """(result in R, why it ended), or None while the trade is open."""
    start = pd.Timestamp(p.get("from") or p["t"])
    close_at = start.normalize() + pd.Timedelta(minutes=FLAT_MIN)
    d, floor, last = p["dir"], -1.0, None
    q = 0.0 if d == 1 else p["spread"]                                  # a sell leaves at the ask
    for t, b in m5[(m5.index >= start) & (m5.index < close_at)].iterrows():
        op, cl = ((b[k] + q - p["entry"]) * d / p["risk"] for k in ("open", "close"))
        worst, best = ((b[k] + q - p["entry"]) * d / p["risk"] for k in (("low", "high") if d == 1 else ("high", "low")))
        if t > start and op <= floor:
            return op, "stop"
        if worst <= floor:
            return floor, "stop"
        if best >= RR:
            return RR, "target"
        if p["be"] and best >= 1:
            floor = 0.0
        last = cl
    return (last, "time") if now >= close_at and last is not None else None


def run_once(get=None) -> list[str]:
    s, now, ev = state(), pd.Timestamp(clock.now(), unit="s", tz="UTC"), []
    if not s["on"]:
        return ev
    from . import notify, scalper
    get, cache = get or scalper.candles24, {}
    for plan in PLAN:
        day = now.normalize()
        known = {p["id"] for p in s["trades"]}
        mine = [p for p in s["trades"] if p["status"] == "open" and p["slot"] == plan["slot"]]
        minute = (now - day) // pd.Timedelta(minutes=1)
        look = now.weekday() < 5 and plan["win"][0] <= minute < plan["win"][1] + LATE_MIN and f"{day.date()}/{plan['slot']}" not in known
        if not mine and not look:
            continue
        try:
            sym = plan["sym"]
            if sym not in cache:
                cache[sym] = get(sym)
            h1, m5 = cache[sym]
            if look and len(m5):
                spread = scalper.spread_of(sym, float(m5["close"].iloc[-1]))
                p = find(plan, m5, h1, day, spread) if spread is not None else None
                if p:
                    if plan["real"] and (now - pd.Timestamp(p["t"])).total_seconds() <= LATE_REAL_S:
                        p = _send(plan, p, m5, now)
                    s["trades"].append(p)
                    db.kv_set(KEY, s)           # the order is out: remember it whatever happens next
                    mine.append(p)
                    if not p.get("sid"):
                        ev.append(f"🧪 صفقة {plan['ar']} (تجربة بدون مال): {'شراء' if p['dir'] == 1 else 'بيع'} {plan['name']} عند {p['entry']:.2f} · هدف {p['target']:.2f} · وقف {p['stop']:.2f}")
            for p in mine:
                done = follow(p, m5, now)
                if done:
                    r, why = done
                    p["r"], p["status"] = round(r, 2), "win" if r > 0 else "loss"
                    if p.get("sid"):
                        scalper._finish({**p, "exit": p["entry"] + p["dir"] * r * p["risk"], "why": why})
                        continue
                    ev.append(f"🧪 صفقة {plan['ar']} على {plan['name']} (تجربة بدون مال): {'✅ ربح' if r > 0 else '❌ بدون ربح'} {r:+.2f}R")
        except Exception:
            log.warning("daily3 failed %s", plan["slot"], exc_info=True)
    s["trades"] = s["trades"][-600:]
    db.kv_set(KEY, s)
    for e in ev:
        try:
            notify.tg_send(e, silent=True)
        except Exception:
            log.warning("daily3 message failed", exc_info=True)
    return ev


def lines() -> list[str]:
    """One line per slot, counts and R only: the public page and Telegram."""
    out, trades = [], state()["trades"]
    for plan in PLAN:
        mine = [p for p in trades if p["slot"] == plan["slot"]]
        r = [p["r"] for p in mine if p["status"] != "open"]
        out.append(f"{'💰' if plan['real'] else '👁️'} {plan['ar']}، {plan['name']}: " + (f"{len(r)} صفقة، ربح منها {sum(x > 0 for x in r)}، المجموع {sum(r):+.2f}R" if r else "لا نتائج بعد")
                   + (" · صفقة مفتوحة الآن" if len(r) < len(mine) else ""))
    return out


def command(text: str) -> str | None:
    """Telegram: «الخطة اليومية» or «ثلاث صفقات» shows the results."""
    t = text.strip()
    if len(t) > 25 or not ("الخطة اليومية" in t or "ثلاث صفقات" in t or "3 صفقات" in t):
        return None
    return "\n".join(["📅 خطة 3 صفقات في اليوم", *lines()])
