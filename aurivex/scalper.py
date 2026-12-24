"""Scalping subsystem, separate from the day/swing engine: own rules (scalprules.py), own list of allowed setups
(data/scalp_setups.json, written from research/market_study.py), own regime and hours check, own limits and results.

A setup is "trade" only if it passed every check of the study: profit after the broker's own spread on data it was not
chosen on, better than random entries, still profitable 5 minutes late and with costs x1.5. Setups that failed can be
"watch": followed on real prices with the measured spread and counted here, never sent to any account.
A "trade" setup must be 5m, 15m or 1h: the engine makes one round about every 5 minutes, too slow to enter or follow 1m/3m.
With no "trade" setup the scalper opens nothing. That is a result, not a fault."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import pandas as pd

from . import brokerscan, clock, config, db, scalprules, strategies

log = logging.getLogger("aurivex.scalper")
KEY = "scalper"
FILE = Path(__file__).resolve().parent / "data" / "scalp_setups.json"
MAX_BARS = 48
MAX_COST_R = 0.25             # spread + slippage above a quarter of the stop: no trade
SLIPPAGE = 0.25               # of the spread, as in the study
MAX_PER_DAY = 10              # per setup
LATE_S = 6 * 60               # older than one engine round after the candle closed: too late to enter
TF_NAME = {1: "1m", 3: "3m", 5: "5m", 15: "15m", 60: "1h"}      # 1h only for main-engine strategies with a near target


def setups(status: str | None = None) -> list[dict]:
    try:
        rows = json.loads(FILE.read_text(encoding="utf-8"))["setups"]
    except Exception:
        log.warning("scalp setups unreadable: the scalper stays idle", exc_info=True)
        return []
    good = [s for s in rows if s.get("sym") in config.INSTRUMENT_MAP and (s.get("rule") in scalprules.RULES or s.get("rule") in strategies.FUNCS and s.get("tf") in (5, 15, 60)) and s.get("tf") in ((5, 15, 60) if s.get("rule") in strategies.FUNCS else (1, 3, 5, 15))
            and s.get("tp", 0) > 0 and s.get("sl", 0) > 0 and s.get("status") in ("trade", "watch")
            and (not s.get("half") or s["status"] == "watch" and s["rule"] in strategies.FUNCS and 0 < s["half"] < s["tp"])      # orders have no half exit yet
            and (s["status"] == "watch" or (s["tf"] in (5, 15, 60) and all(k in s for k in ("wr", "exp", "n", "pf"))))]
    return [s for s in good if status is None or s["status"] == status]


def sid(s: dict) -> str:
    return "/".join(str(s.get(k, "-")) for k in ("sym", "tf", "rule", "regime", "hours", "tp", "sl")) + (f"/half{s['half']}" if s.get("half") else "")


def state() -> dict:
    s = db.kv_get(KEY) or {}
    for k, v in (("on", True), ("open", []), ("closed", []), ("skips", {}), ("last", {})):
        s.setdefault(k, v)
    return s


def bars(sym: str, minutes: int) -> pd.DataFrame:
    """Closed candles; 3m is built from 1m."""
    from .data.market import get_bars, get_provider
    if minutes != 3:
        return get_bars(sym, f"{minutes}m")
    inst = config.INSTRUMENT_MAP[sym]
    m1 = get_provider(inst.provider).fetch(inst, "1m", 1500)     # the shared cache keeps 600 in the cloud: too few for 3m
    g = m1.resample("3min", label="left", closed="left")
    out = g.agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    return out.iloc[:-1] if len(out) and out.index[-1] + pd.Timedelta(minutes=2) > m1.index[-1] else out


def spread_of(sym: str, price: float) -> float | None:
    e = brokerscan.load_costs().get(sym)
    if not e or not e.get("samples"):
        return None
    x = sorted(v[1] for v in e["samples"])
    return x[len(x) // 2] * price


def find(s: dict, df: pd.DataFrame, spread: float, now: float) -> tuple[dict | None, str]:
    """The setup's trade on the last closed candle, or why there is none."""
    if len(df) <= scalprules.WARMUP + 1:
        return None, "not enough candles"
    t = df.index[-1]
    if now - (t.timestamp() + s["tf"] * 60) > LATE_S:
        return None, "stale data"
    if s["rule"] in strategies.FUNCS:                # a strategy of the main engine: tp is its target in R, sl its stop multiplier
        if s.get("volume") is False:                 # the study's candles had no volume, so its volume filter was off
            df = df.assign(volume=0.0)
        c = strategies.candidates(s["rule"], df, {"r_target": s["tp"], "sl_mult": s["sl"]})
        c = c[c.index == t]
        if c.empty:
            return None, "no signal"
        if s.get("hours") == "london+ny" and not 7 <= t.hour < 20:       # UTC, as in research/gold_highwr_study.py
            return None, "wrong regime or hours"
        c = c.iloc[-1]
        return _trade(s, t, now, int(c["direction"]), float(c["entry"]), float(c["risk"]), abs(float(c["target"]) - float(c["entry"])), spread)
    f = scalprules.feats(df)
    d = int(scalprules.direction(f, s["rule"]).iloc[-1])
    if not d:
        return None, "no signal"
    if not scalprules.allowed(f, s["rule"], s["regime"], s["hours"], s["tf"])[-1]:
        return None, "wrong regime or hours"
    a = float(f["atr"].iloc[-1])
    return _trade(s, t, now, d, float(df["close"].iloc[-1]), s["sl"] * a, s["tp"] * a, spread)


def _trade(s: dict, t, now: float, d: int, e: float, risk: float, reach: float, spread: float) -> tuple[dict | None, str]:
    if not risk > 0:
        return None, "no volatility"
    cost = spread * (1 + SLIPPAGE) / risk
    if cost > MAX_COST_R:
        return None, "cost above a quarter of the stop"
    return {"setup": sid(s), "sym": s["sym"], "tf": s["tf"], "dir": d, "bar": t.isoformat(), "t": now, "entry": e, "stop": e - d * risk, "target": e + d * reach, "cost_r": cost,
            **({"half": s["half"]} if s.get("half") else {})}, "signal"


def resolve(p: dict, df: pd.DataFrame, now: float) -> dict | None:
    """Stop first when both are touched in one candle; closed at market after 48 candles."""
    after = df[df.index >= pd.Timestamp(p["bar"]) + pd.Timedelta(minutes=p["tf"])]
    risk, px = abs(p["entry"] - p["stop"]), None
    for n, r in enumerate(after.itertuples(), 1):
        if (r.low <= p["stop"]) if p["dir"] == 1 else (r.high >= p["stop"]):
            px = p["stop"]
        elif (r.high >= p["target"]) if p["dir"] == 1 else (r.low <= p["target"]):
            px = p["target"]
        elif n >= MAX_BARS:
            px = float(r.close)
        if px is not None:
            return {**p, "exit": px, "closed": now, "r": round((px - p["entry"]) * p["dir"] / risk - p["cost_r"], 3)}
    return None


def resolve_half(p: dict, df5: pd.DataFrame, now: float) -> dict | None:
    """Half out at p["half"] R, then the stop moves to the entry and the rest aims for the target. Followed on 5m candles,
    since a 1h candle cannot tell which came first. Same rules as the study: stop first, at most 48 candles of the setup."""
    start = pd.Timestamp(p["bar"]) + pd.Timedelta(minutes=p["tf"])
    end = start + pd.Timedelta(minutes=p["tf"] * MAX_BARS)
    risk, d, half, r = abs(p["entry"] - p["stop"]), p["dir"], p["half"], None
    full, taken = abs(p["target"] - p["entry"]) / risk, False
    for b in df5[df5.index >= start].itertuples():
        worst, best = ((b.low if d == 1 else b.high) - p["entry"]) * d / risk, ((b.high if d == 1 else b.low) - p["entry"]) * d / risk
        close = (b.close - p["entry"]) * d / risk
        if worst <= (0.0 if taken else -1.0):
            r = 0.5 * half if taken else -1.0
        elif not taken and best >= half:
            taken = True
        elif taken and best >= full:
            r = 0.5 * half + 0.5 * full
        if r is None and b.Index + pd.Timedelta(minutes=5) >= end:
            r = 0.5 * half + 0.5 * close if taken else close
        if r is not None:
            return {**p, "exit": float(b.close), "closed": now, "r": round(r - p["cost_r"], 3)}
    return None


def _send(s: dict, p: dict) -> None:
    """A passed setup becomes a normal signal: same table, same notices, same account risk engine (accounts.on_signal)."""
    from . import accounts, ledger, notify
    from .data.providers import last_price
    inst, k = config.INSTRUMENT_MAP[p["sym"]], hashlib.sha1(f"scalp|{p['setup']}|{p['bar']}".encode()).hexdigest()[:16]
    rr, st = round(abs(p["target"] - p["entry"]) / abs(p["entry"] - p["stop"]), 2), {"win_rate": s["wr"], "expectancy": s["exp"], "n": s["n"], "profit_factor": s["pf"], "wr_low": s["wr"], "wr_high": s["wr"], "max_dd": 0}
    sig = {"id": k, "symbol": p["sym"], "name_ar": inst.name_ar, "timeframe": TF_NAME[p["tf"]], "strategy": "scalp_" + s["rule"], "strategy_ar": "سكالبينج " + s["rule"],
           "direction": p["dir"], "entry": p["entry"], "stop": p["stop"], "target": p["target"], "tp1": p["target"], "tp2": p["target"], "rr": rr, "grade": s.get("grade", "B"), "score": 1.0,
           "stats": st, "bar_time": p["bar"], "published_at": clock.now(), "expires_bars": MAX_BARS, "entry_zone": [p["entry"], p["entry"]], "news_ahead": [],
           "valid_until": clock.now() + LATE_S, "invalidation": p["stop"], "agents": {}, "explanation": "إعداد سكالبينج نجح في الاختبار بعد سبريد وسيطك.", "profile": "scalp"}
    h = ledger.append("signal", k, {x: sig[x] for x in ("id", "symbol", "timeframe", "strategy", "direction", "entry", "stop", "target", "rr", "bar_time", "grade", "score")})
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO signals(id,symbol,timeframe,strategy,direction,entry,stop,target,rr,score,grade,bar_time,published_at,expires_bars,status,data,ledger_hash) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (k, p["sym"], sig["timeframe"], sig["strategy"], p["dir"], p["entry"], p["stop"], p["target"], rr, 1.0, sig["grade"],
                                                                 p["bar"], sig["published_at"], MAX_BARS, "ACTIVE", json.dumps(sig, ensure_ascii=False), h))
    notify.signal(sig, last_price(inst))
    accounts.on_signal(sig)


def run_once(get=bars) -> list[str]:
    st, now, ev = state(), clock.now(), []
    if not st["on"]:
        return ev
    from . import calendar, engine
    offer = brokerscan.offered_open(brokerscan.state_dir()) or {}
    cache: dict = {}

    def data(sym, tf, rule=""):
        k = (sym, tf, rule in strategies.FUNCS)
        if k not in cache:
            cache[k] = engine.features(sym, TF_NAME[tf]) if k[2] else get(sym, tf)
        return cache[k]
    still = []
    for p in st["open"]:
        try:
            done = resolve_half(p, data(p["sym"], 5), now) if p.get("half") else resolve(p, data(p["sym"], p["tf"]), now)
        except Exception:
            log.warning("scalp follow failed %s", p["setup"], exc_info=True)
            done = None
        if done:
            st["closed"].append(done)
            ev.append(f"{done['setup']} {done['r']:+.2f}R")
        else:
            still.append(p)
    st["open"] = still
    day = str(pd.Timestamp(now, unit="s", tz="UTC").date())
    for s in setups():
        k, why = sid(s), None
        try:
            if any(p["setup"] == k for p in st["open"]):
                why = "trade already open"
            elif sum(p["setup"] == k and p["bar"][:10] == day for p in st["closed"]) >= MAX_PER_DAY:
                why = "daily limit"
            elif offer and not (offer.get(s["sym"]) or {}).get("open"):
                why = "market closed at the broker"
            elif calendar.news_risk(s["sym"])["blocked"]:
                why = "strong news"
            else:
                df = data(s["sym"], s["tf"], s["rule"])
                bar = df.index[-1].isoformat() if len(df) else ""
                if st["last"].get(k) == bar:
                    continue                        # this candle was already judged
                sp = spread_of(s["sym"], float(df["close"].iloc[-1])) if bar else None
                if sp is None:
                    why = "no measured spread"
                else:
                    st["last"][k] = bar
                    p, why = find(s, df, sp, now)
                    if p and s["status"] == "trade" and engine.repeats_idea(s["sym"], TF_NAME[s["tf"]], p["dir"]):
                        p, why = None, "same idea already open"
                    if p:
                        if s["status"] == "trade":
                            _send(s, p)
                        st["open"].append(p)
        except Exception:
            log.warning("scalp setup failed %s", k, exc_info=True)
            why = "error"
        c = st["skips"].setdefault(day, {})
        c[why] = c.get(why, 0) + 1
    st["skips"] = dict(sorted(st["skips"].items())[-14:])
    st["closed"] = st["closed"][-1000:]
    db.kv_set(KEY, st)
    return ev


def summary() -> dict:
    st = state()
    r = [p["r"] for p in st["closed"]]
    return {"trade_setups": len(setups("trade")), "watch_setups": len(setups("watch")), "open": len(st["open"]), "closed": len(r), "wins": sum(x > 0 for x in r),
            "sum_r": round(sum(r), 2), "checks_today": st["skips"].get(str(pd.Timestamp(clock.now(), unit="s", tz="UTC").date()), {})}


def command(text: str) -> str | None:
    """Telegram: «سكالبينج» shows the scalper's own results."""
    t = text.strip()
    if "سكالبينج" not in t or len(t) > 25:
        return None
    s = summary()
    out = ["⚡ محرك السكالبينج", f"إعدادات نجحت في الاختبار ومسموح لها بالتداول: {s['trade_setups']}", f"إعدادات تحت المراقبة فقط (بلا أوامر): {s['watch_setups']}"]
    out.append(f"نتائج المراقبة بعد السبريد: {s['closed']} صفقة، ربح منها {s['wins']}، المجموع {s['sum_r']:+.2f}R" if s["closed"] else "لا توجد صفقات مغلقة بعد.")
    return "\n".join(out)
