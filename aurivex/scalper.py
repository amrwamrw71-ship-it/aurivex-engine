"""Scalping subsystem, separate from the day/swing engine: own rules (scalprules.py), own list of allowed setups
(data/scalp_setups.json, written from research/market_study.py), own regime and hours check, own limits and results.

A setup is "trade" only if it passed every check of the study: profit after the broker's own spread on data it was not
chosen on, better than random entries, still profitable 5 minutes late and with costs x1.5. Setups that failed can be
"watch": followed on real prices with the measured spread and counted here, never sent to any account.
Exception, by the owner's decision of 2026-12-24: the two 1h setups on gold and the Nasdaq trade; what the tests say about
them is written in the setups file.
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
LATE_1H_S = 30 * 60           # 1h setups: the feed is about 10 minutes late, and entering up to 20 minutes late kept the result (research/gold_half_live.py)
FEED24 = {"NAS100": "NQ=F", "XAUUSD": "GC=F"}
TF_NAME = {1: "1m", 3: "3m", 5: "5m", 15: "15m", 60: "1h"}      # 1h only for main-engine strategies with a near target


def setups(status: str | None = None) -> list[dict]:
    try:
        rows = json.loads(FILE.read_text(encoding="utf-8"))["setups"]
    except Exception:
        log.warning("scalp setups unreadable: the scalper stays idle", exc_info=True)
        return []
    good = [s for s in rows if s.get("sym") in config.INSTRUMENT_MAP and (s.get("rule") in scalprules.RULES or s.get("rule") in strategies.FUNCS and s.get("tf") in (5, 15, 60)) and s.get("tf") in ((5, 15, 60) if s.get("rule") in strategies.FUNCS else (1, 3, 5, 15))
            and s.get("tp", 0) > 0 and s.get("sl", 0) > 0 and s.get("status") in ("trade", "watch")
            and (not s.get("half") or s["rule"] in strategies.FUNCS and 0 < s["half"] < s["tp"])
            and (s["tf"] != 60 or s["sym"] in FEED24)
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
    if now - (t.timestamp() + s["tf"] * 60) > (LATE_1H_S if s["tf"] == 60 else LATE_S):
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


def resolve_5m(p: dict, df5: pd.DataFrame, now: float) -> dict | None:
    """Follow a trade on 5m candles, since a 1h candle cannot tell which level came first. Same rules as the study: the stop
    first when both are touched, at most 48 candles of the setup counted in trading time. With "half", half goes out at that
    many R, the stop moves to the entry and the rest aims for the target.
    With "from" (the moment of entry) the levels are counted from the feed's price at that moment: the late feed did not know
    it when the order went out, and the broker filled there."""
    start = pd.Timestamp(p.get("from") or pd.Timestamp(p["bar"]) + pd.Timedelta(minutes=p["tf"]))
    risk, d, half = abs(p["entry"] - p["stop"]), p["dir"], p.get("half")
    full, taken, r, why = abs(p["target"] - p["entry"]) / risk, False, None, ""
    after = df5[df5.index >= start]
    if after.empty:
        return None
    base = float(after["open"].iloc[0]) if p.get("from") else p["entry"]
    lost = len(df5) > 0 and df5.index[0] > start          # the feed no longer reaches back to the entry: close it, do not guess
    for n, b in enumerate(after.itertuples(), 1):
        worst, best = ((b.low if d == 1 else b.high) - base) * d / risk, ((b.high if d == 1 else b.low) - base) * d / risk
        close = (b.close - base) * d / risk
        if worst <= (0.0 if taken else -1.0):
            r, why = 0.5 * half if taken else -1.0, "stop"
        elif best >= full and (taken or not half):
            r, why = 0.5 * half + 0.5 * full if taken else full, "target"
        elif half and not taken and best >= half:
            taken = True
        if r is None and (n >= MAX_BARS * p["tf"] // 5 or lost and n == len(after)):
            r, why = 0.5 * half + 0.5 * close if taken else close, "time"
        if r is not None:
            return {**p, "exit": p["entry"] + d * r * risk, "closed": now, "why": why, "r": round(r - p["cost_r"], 3)}
    return None


def _broker_candles(sym: str) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(1h, 5m) closed candles from the linked MT5 terminal, on the machine where it runs."""
    from . import accounts, mt5file
    if not mt5file.bridge_dir():
        return None
    for r in db.q("SELECT * FROM broker_accounts WHERE broker='mt5_cloud' AND status='ready' ORDER BY auto_on DESC, id"):
        c = accounts.connector(accounts._row(r))
        if not hasattr(c, "b"):
            continue
        name = c._sym({"symbol": sym})
        h1 = c.b.bars(name, 60, 3000)
        m5 = c.b.bars(name, 5, 1000) if h1 is not None and len(h1) >= 1000 else None
        if m5 is not None and len(m5):
            return h1, m5
    return None


def candles24(sym: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(1h features, 5m candles) from the 24-hour futures feed, as in the study; the plain feed of the Nasdaq is only open 6.5
    hours a day. The feed is minutes late (providers.closed_only gives the candles it knows in full), so the recent hours are
    rebuilt from the 5m candles: an hour appears only when all of it is known. The account still
    trades the broker's price.
    Where the MT5 terminal runs, its own candles come first: no delay and the price that is really traded. On 2026-12-24
    (Christmas Eve) the free feed stopped giving candles at 04:59 UTC while its last price moved on."""
    from .data.providers import get_provider
    from .quant.features import build
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    try:
        own = _broker_candles(sym)
    except Exception:
        log.warning("broker candles failed %s", sym, exc_info=True)
        own = None
    if own:
        h4 = own[0].resample("4h").agg(agg).dropna()
        return build(own[0].assign(volume=0.0), h4.assign(volume=0.0), "4h"), own[1]
    y, cols = get_provider("yahoo"), ["open", "high", "low", "close"]
    m5 = y.fetch_symbol(FEED24[sym], "5m")[cols]
    known = m5.index[-1] + pd.Timedelta(minutes=5)
    h1 = y.fetch_symbol(FEED24[sym], "1h")[cols]
    new = m5.resample("1h").agg(agg).dropna().iloc[1:]           # the first hour of the 5m window may be cut
    h1 = pd.concat([h1[h1.index < new.index[0]], new])
    h1 = h1[h1.index + pd.Timedelta(hours=1) <= known]
    h4 = h1.resample("4h").agg(agg).dropna()
    return build(h1.assign(volume=0.0), h4.assign(volume=0.0), "4h"), m5


def _enter_now(p: dict, m5: pd.DataFrame) -> dict:
    """The feed is late, so the trade starts at the newest known price with the same distances, not at the old candle close."""
    gap = float(m5["close"].iloc[-1]) - p["entry"]
    return {**p, **{k: p[k] + gap for k in ("entry", "stop", "target")}, "from": pd.Timestamp(p["t"], unit="s", tz="UTC").isoformat()}


def _finish(p: dict) -> None:
    """A published scalp ended: record it like every other signal and let the accounts close what is still open."""
    from . import accounts, ledger, notify
    out, status = "win" if p["r"] > 0 else "loss", "EXPIRED" if p.get("why") == "time" else "COMPLETED"
    with db.tx() as c:
        cur = c.execute("UPDATE signals SET status=?, closed_at=?, exit_price=?, r_result=?, outcome=? WHERE id=? AND status='ACTIVE'",
                        (status, clock.now(), p["exit"], p["r"], out, p["sid"]))
    if not cur.rowcount:
        return
    ledger.append("outcome", p["sid"], {"id": p["sid"], "status": status, "outcome": out, "exit": p["exit"], "r": p["r"]})
    row = db.q1("SELECT * FROM signals WHERE id=?", (p["sid"],))
    notify.outcome(row, status, out, p["r"])
    accounts.on_outcome(row, p["exit"], p["r"])


def _send(s: dict, p: dict) -> str:
    """A passed setup becomes a normal signal: same table, same notices, same account risk engine (accounts.on_signal)."""
    from . import accounts, ledger, notify
    from .data.providers import last_price
    inst, k = config.INSTRUMENT_MAP[p["sym"]], hashlib.sha1(f"scalp|{p['setup']}|{p['bar']}".encode()).hexdigest()[:16]
    half, name = p.get("half"), s.get("name") or (strategies.STRATEGIES[s["rule"]].name_ar if s["rule"] in strategies.STRATEGIES else s["rule"])
    tp1 = p["entry"] + p["dir"] * half * abs(p["entry"] - p["stop"]) if half else p["target"]
    rr, st = round(abs(p["target"] - p["entry"]) / abs(p["entry"] - p["stop"]), 2), {"win_rate": s["wr"], "expectancy": s["exp"], "n": s["n"], "profit_factor": s["pf"], "wr_low": s["wr"], "wr_high": s["wr"], "max_dd": 0}
    sig = {"id": k, "symbol": p["sym"], "name_ar": inst.name_ar, "timeframe": TF_NAME[p["tf"]], "strategy": "scalp_" + s["rule"], "strategy_ar": name if s.get("name") else f"سكالبينج: {name}",
           "direction": p["dir"], "entry": p["entry"], "stop": p["stop"], "target": p["target"], "tp1": tp1, "tp1_r": half, "tp2": p["target"], "rr": rr, "grade": s.get("grade", "B"), "score": 1.0,
           "stats": st, "bar_time": p["bar"], "published_at": clock.now(), "expires_bars": MAX_BARS, "entry_zone": [p["entry"], p["entry"]], "news_ahead": [],
           "valid_until": clock.now() + LATE_S, "invalidation": p["stop"], "agents": {}, "explanation": s.get("note") or "إعداد سكالبينج نجح في الاختبار بعد سبريد وسيطك.", "profile": "scalp",
           "shift_to_broker": inst.provider != "binance", **(s.get("sig") or {})}
    h = ledger.append("signal", k, {x: sig[x] for x in ("id", "symbol", "timeframe", "strategy", "direction", "entry", "stop", "target", "rr", "bar_time", "grade", "score")})
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO signals(id,symbol,timeframe,strategy,direction,entry,stop,target,rr,score,grade,bar_time,published_at,expires_bars,status,data,ledger_hash) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (k, p["sym"], sig["timeframe"], sig["strategy"], p["dir"], p["entry"], p["stop"], p["target"], rr, 1.0, sig["grade"],
                                                                 p["bar"], sig["published_at"], MAX_BARS, "ACTIVE", json.dumps(sig, ensure_ascii=False), h))
    notify.signal(sig, last_price(inst))
    accounts.on_signal(sig)
    return k


def run_once(get=bars) -> list[str]:
    st, now, ev = state(), clock.now(), []
    if not st["on"] and not st["open"]:
        return ev
    from . import calendar, engine
    offer = brokerscan.offered_open(brokerscan.state_dir()) or {}
    cache: dict = {}

    def data(sym, tf, rule=""):
        k = (sym, tf, rule in strategies.FUNCS and tf != 60)
        if k not in cache:
            cache[k] = candles24(sym) if tf == 60 else engine.features(sym, TF_NAME[tf]) if k[2] else get(sym, tf)
        return cache[k]
    still = []
    for p in st["open"]:
        try:
            done = resolve_5m(p, data(p["sym"], 60)[1], now) if p["tf"] == 60 else resolve(p, data(p["sym"], p["tf"]), now)
        except Exception:
            log.warning("scalp follow failed %s", p["setup"], exc_info=True)
            done = None
        if done:
            st["closed"].append(done)
            ev.append(f"{done['setup']} {done['r']:+.2f}R")
            if done.get("sid"):
                _finish(done)
        else:
            still.append(p)
    st["open"] = still
    day = str(pd.Timestamp(now, unit="s", tz="UTC").date())
    for s in setups() if st["on"] else []:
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
                df, m5 = data(s["sym"], 60) if s["tf"] == 60 else (data(s["sym"], s["tf"], s["rule"]), None)
                bar = df.index[-1].isoformat() if len(df) else ""
                if st["last"].get(k) == bar:
                    continue                        # this candle was already judged
                sp = spread_of(s["sym"], float(df["close"].iloc[-1])) if bar else None
                if sp is None:
                    why = "no measured spread"
                else:
                    st["last"][k] = bar
                    p, why = find(s, df, sp, now)
                    if p and m5 is not None:
                        p = _enter_now(p, m5)
                    if p and s["status"] == "trade" and engine.repeats_idea(s["sym"], TF_NAME[s["tf"]], p["dir"]):
                        p, why = None, "same idea already open"
                    if p:
                        if s["status"] == "trade":
                            p["sid"] = _send(s, p)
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


def _result(s: dict, st: dict) -> dict:
    r = [p["r"] for p in st["closed"] if p["setup"] == sid(s)]
    name = strategies.STRATEGIES[s["rule"]].name_ar if s["rule"] in strategies.STRATEGIES else s["rule"]
    return {"name": f"{config.INSTRUMENT_MAP[s['sym']].name_ar} {TF_NAME[s['tf']]}: {name}", "trades_money": s["status"] == "trade", "closed": len(r),
            "wins": sum(x > 0 for x in r), "sum_r": round(sum(r), 2), "open": any(p["setup"] == sid(s) for p in st["open"])}


def lines() -> list[str]:
    """One line per setup, counts and R only: shown on the public page and in Telegram."""
    return [f"{'💰' if x['trades_money'] else '👁️'} {x['name']}{' (تتداول)' if x['trades_money'] else ' (مراقبة)'}: "
            + (f"{x['closed']} صفقة، ربح منها {x['wins']}، المجموع {x['sum_r']:+.2f}R" if x["closed"] else "لا نتائج بعد") + (" · صفقة مفتوحة الآن" if x["open"] else "")
            for x in summary()["setups"]]


def summary() -> dict:
    st = state()
    r = [p["r"] for p in st["closed"]]
    return {"trade_setups": len(setups("trade")), "watch_setups": len(setups("watch")), "open": len(st["open"]), "closed": len(r), "wins": sum(x > 0 for x in r),
            "sum_r": round(sum(r), 2), "setups": [_result(s, st) for s in setups()], "checks_today": st["skips"].get(str(pd.Timestamp(clock.now(), unit="s", tz="UTC").date()), {})}


def command(text: str) -> str | None:
    """Telegram: «سكالبينج» shows the scalper's own results."""
    t = text.strip()
    if "سكالبينج" not in t or len(t) > 25:
        return None
    return "\n".join(["⚡ محرك السكالبينج", *lines()])
