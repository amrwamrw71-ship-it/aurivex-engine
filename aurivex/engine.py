"""Aurivex engine: validation runner, market scanner, signal lifecycle, market weather.

Pipeline per (instrument, timeframe):
  data -> quality gate -> features (+HTF) -> validated strategies only -> candidate on the
  last CLOSED bar -> agent votes -> Chief decision -> APPROVED signal (sealed in the ledger)
  or a logged NO-TRADE with reasons.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
import traceback

import pandas as pd

from . import agents, brokerscan, calendar, clock, config, context, db, learning, ledger, notify, settings
from .config import HIGHER_TF, INSTRUMENT_MAP, INSTRUMENTS
from .data.market import LATE, get_bars, lateness, quality
from .quant.backtest import walk_forward
from .quant import goldfilter, timemachine
from .quant.features import build
from .quant.regime import REGIME_AR
from .strategies import FUNCS, STRATEGIES, allowed, candidates

log = logging.getLogger("aurivex.engine")

VALIDATION_TFS = ["1h", "4h", "1d"]
LIVE_TFS = ["1h", "4h", "1d"]
VALIDATION_MAX_AGE = 24 * 3600
MAX_TRADE_BARS = 48

state = {
    "validation": {"running": False, "done": 0, "total": 0, "current": "", "finished_at": None, "errors": 0},
    "scan": {"running": False, "last_cycle": None, "cycles": 0, "errors": [], "last_duration": None},
}
weather_board: dict = {"updated": None, "items": []}
_features_cache: dict[tuple[str, str], tuple[float, pd.DataFrame]] = {}
_fc_lock = threading.Lock()


# ------------------------------------------------------------------ features
def features(symbol: str, tf: str, max_age: float = 60) -> pd.DataFrame:
    key = (symbol, tf)
    with _fc_lock:
        hit = _features_cache.get(key)
        if hit and time.time() - hit[0] < max_age:
            return hit[1]
    df = get_bars(symbol, tf)
    htf = HIGHER_TF[tf]
    hdf = get_bars(symbol, htf) if htf != tf else None
    f = build(df, hdf, htf if htf != tf else None)
    with _fc_lock:
        _features_cache[key] = (time.time(), f)
    return f


# ---------------------------------------------------------------- validation
def validation_key(symbol: str, tf: str, strategy: str) -> str:
    return f"{symbol}|{tf}|{strategy}"


def get_validation(symbol: str, tf: str, strategy: str) -> dict | None:
    r = db.q1("SELECT data, grade, passed, updated_at FROM validations WHERE key=?", (validation_key(symbol, tf, strategy),))
    if not r:
        return None
    d = json.loads(r["data"])
    d["passed"] = bool(r["passed"])
    d["updated_at"] = r["updated_at"]
    return d


def run_validation(symbols: list[str] | None = None, tfs: list[str] | None = None, objective: str | None = None) -> None:
    v = state["validation"]
    if v["running"]:
        return
    objective = objective or db.kv_get("objective", "precision")
    symbols = symbols or [i.symbol for i in INSTRUMENTS]
    jobs = [(s, tf) for s in symbols for tf in (tfs or config.timeframes_for(s, VALIDATION_TFS))]
    v.update(running=True, done=0, total=len(jobs) * len(FUNCS), errors=0, finished_at=None)
    try:
        for sym, tf in jobs:
            v["current"] = f"{sym} {tf}"
            try:
                f = features(sym, tf, max_age=3600)
                ok = quality(f, INSTRUMENT_MAP[sym], tf)
                if len(f) < 400:
                    v["done"] += len(FUNCS)
                    continue
            except Exception:
                log.warning("validation data failed %s %s\n%s", sym, tf, traceback.format_exc())
                v["errors"] += 1
                v["done"] += len(FUNCS)
                continue
            for key in FUNCS:
                if not allowed(key, INSTRUMENT_MAP[sym].asset_class, tf):
                    v["done"] += 1
                    continue
                try:
                    res = walk_forward(f, key, brokerscan.real_spread(INSTRUMENT_MAP[sym]), objective)
                    res["data_ok"] = ok.ok
                    with db.tx() as c:
                        c.execute(
                            "INSERT INTO validations(key,symbol,timeframe,strategy,objective,grade,passed,data,updated_at) "
                            "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET objective=excluded.objective, "
                            "grade=excluded.grade, passed=excluded.passed, data=excluded.data, updated_at=excluded.updated_at",
                            (validation_key(sym, tf, key), sym, tf, key, objective, res["grade"],
                             int(res["gate"]["passed"] and res["live_params"] is not None),
                             json.dumps(res), clock.now()))
                except Exception:
                    log.warning("validation failed %s %s %s\n%s", sym, tf, key, traceback.format_exc())
                    v["errors"] += 1
                v["done"] += 1
        if len(symbols) == len(INSTRUMENTS):  # a partial run (new markets only) keeps the daily schedule
            db.kv_set("validation_finished_at", clock.now())
            db.kv_set("validation_attempted", [])
    finally:
        v.update(running=False, current="", finished_at=clock.now())


def unvalidated_symbols() -> list[str]:
    """Instruments added since the last validation run (e.g. new meme coins) get tested right away."""
    counts = {r["symbol"]: r["n"] for r in db.q("SELECT symbol, COUNT(*) n FROM validations GROUP BY symbol")}
    def expected(s: str) -> int:   # scoped strategies are only validated where they may trade
        ac = INSTRUMENT_MAP[s].asset_class
        return sum(allowed(k, ac, tf) for tf in config.timeframes_for(s, VALIDATION_TFS) for k in FUNCS)
    done = {s for s, n in counts.items() if s in INSTRUMENT_MAP and n >= expected(s)}
    done |= set(db.kv_get("validation_attempted", []))  # tried today already (e.g. too little history)
    return [i.symbol for i in INSTRUMENTS if i.symbol not in done]


def validation_due() -> bool:
    last = db.kv_get("validation_finished_at")
    return last is None or clock.now() - last > VALIDATION_MAX_AGE


# -------------------------------------------------------------------- signals
def _sig_id(symbol, tf, strategy, bar_time) -> str:
    return hashlib.sha1(f"{symbol}|{tf}|{strategy}|{bar_time}".encode()).hexdigest()[:16]


def explain(symbol: str, tf: str, strategy: str, direction: int, decision: dict, row) -> str:
    inst = INSTRUMENT_MAP[symbol]
    info = STRATEGIES[strategy]
    side = "شراء" if direction == 1 else "بيع"
    parts = [
        f"{side} {inst.name_ar} على إطار {tf} وفق استراتيجية «{info.name_ar}».",
        info.idea_ar,
        f"حالة السوق الآن: {REGIME_AR.get(row['regime'], row['regime'])}.",
    ]
    if decision["agree"]:
        parts.append("ما يدعم الصفقة: " + " ".join(a["reason"] for a in decision["agree"][:4]))
    if decision["disagree"]:
        parts.append("ما يعارضها: " + " ".join(a["reason"] for a in decision["disagree"][:3]))
    return "\n".join(parts)


def _mtf_trends(symbol: str, tf: str) -> dict[str, int]:
    """Trend (+1/-1/0) on every scanned timeframe of this market, from cached features (no look-ahead:
    each frame ends at its own last closed bar)."""
    out = {}
    for t in config.timeframes_for(symbol, ["1h", "4h", "1d"]):
        try:
            r = features(symbol, t, max_age=900).iloc[-1]
            out[t] = int(1 if r["close"] > r["ema50"] > r["ema200"] else -1 if r["close"] < r["ema50"] < r["ema200"] else 0)
        except Exception:
            log.debug("trend unavailable %s %s", symbol, t, exc_info=True)
            continue
    return out


def evaluate_candidate(symbol: str, tf: str, strategy: str, f: pd.DataFrame, cand: pd.Series, bar_time,
                       val: dict | None = None, min_rr: float | None = None) -> dict:
    inst = INSTRUMENT_MAP[symbol]
    row = f.loc[bar_time]
    d = int(cand["direction"])
    rr = abs(cand["target"] - cand["entry"]) / cand["risk"]
    q = quality(f, inst, tf)
    val = val or get_validation(symbol, tf, strategy)
    from .quant.features import TF_SECONDS
    horizon_h = min(24.0, MAX_TRADE_BARS * TF_SECONDS[tf] / 3600)
    risk = calendar.news_risk(symbol, clock.now(), horizon_h)
    try:  # base rate for THIS stop/target, from the market's own past bars only
        hist = f[f.index <= bar_time]
        tm = timemachine.run(hist, d, float(cand["entry"]), float(cand["stop"]), float(cand["target"]),
                             max_bars=MAX_TRADE_BARS)
    except Exception:
        log.warning("time machine failed %s %s\n%s", symbol, tf, traceback.format_exc())
        tm = None
    votes = [
        agents.news_agent(risk),
        agents.data_agent(q.ok, q.reason),
        agents.stats_agent(val),
        agents.risk_agent(rr, cand["risk"], brokerscan.real_spread(inst), min_rr),
        agents.trend_agent(row, d),
        agents.htf_agent(row, d),
        agents.structure_agent(row, d),
        agents.momentum_agent(row, d),
        agents.volatility_agent(row, d),
        agents.regime_agent(row, strategy),
        agents.session_agent(pd.Timestamp(bar_time), inst),
        agents.edge_agent(val, tm),
        agents.dollar_agent(symbol, d, context.dxy_trend()),
        agents.crypto_mood_agent(inst.asset_class, d, context.crypto_mood()),
        agents.volume_agent(row, inst.asset_class),
        agents.mtf_agent(d, _mtf_trends(symbol, tf)),
        agents.exposure_agent(symbol, inst.asset_class, d,
                              exposure_book(), INSTRUMENT_MAP),
        agents.spike_agent(row),
        agents.candle_agent(row, d),
        agents.pump_agent(inst.asset_class, [float(x) for x in f["close"].tail(400)],
                          max(1, 86400 // __import__("aurivex.quant.features", fromlist=["TF_SECONDS"]).TF_SECONDS[tf])),
        agents.crypto_regime_agent(symbol, inst.asset_class, d, context.btc_trend()),
        agents.cooldown_agent(db.q("SELECT outcome, closed_at FROM signals WHERE symbol=? AND strategy=? AND status!='ACTIVE' "
                                   "ORDER BY closed_at DESC LIMIT 3", (symbol, strategy)), clock.now()),
    ]
    base = agents.decide(votes)
    learned = learning.adjust(votes, inst.asset_class)   # weights the team learned from its own trades
    decision = agents.decide(votes)
    if learned:
        # learning can only make the team stricter: a candidate the original team rejected stays rejected
        decision["approved"] = decision["approved"] and base["approved"]
        decision["learned"] = learned
        decision["score_before_learning"] = base["score"]
    gf = goldfilter.check(symbol, strategy, f, cand, bar_time)   # gold: the study's smart filter must agree too
    if gf is not None:
        decision["gold_filter"] = gf
        if not gf["ok"]:
            decision["approved"] = False
            decision["blocked_by"] = list(decision.get("blocked_by") or []) + [
                f"الفلتر الذكي للذهب: فرصة الوصول للهدف {gf['p']:.0%} أقل من {gf['threshold']:.0%}"]
    return {"decision": decision, "rr": rr, "validation": val, "row": row, "direction": d, "news": risk,
            "timemachine": tm}


def exposure_book() -> list[dict]:
    """Active signals that count as open risk: the ones an executing account really holds. A signal the broker refused
    (smallest lot, closed market, symbol not offered) risks nothing; counting it filled the 5 slots on 2026-12-21 and
    stopped every new signal. When no account executes, the person may hold any of them, so all count."""
    from . import accounts
    act = db.q("SELECT id, symbol, timeframe, direction FROM signals WHERE status='ACTIVE'")
    held = accounts.held_signals()
    return act if held is None else [s for s in act if s["id"] in held]


def repeats_idea(symbol: str, tf: str, direction: int) -> bool:
    """One idea, one signal: a held trade blocks its market and direction on every timeframe; a signal nobody holds
    blocks only its own timeframe (it used to block all of them for up to 48 daily candles)."""
    held = {s["id"] for s in exposure_book()}
    return any(s["id"] in held or s["timeframe"] == tf for s in db.q(
        "SELECT id, timeframe FROM signals WHERE status='ACTIVE' AND symbol=? AND direction=?", (symbol, direction)))


def scan_symbol(symbol: str, tf: str, new: bool = True) -> list[dict]:
    """new=False: only follow what is open (market switched off, or closed / not offered at the broker)."""
    f = features(symbol, tf)
    if len(f) < 300:
        return []
    track_active(symbol, tf, f)
    if not new:
        return []
    last_t = f.index[-1]
    late = lateness(get_bars(symbol, tf), tf, last_t)
    if late > LATE[tf]:      # the feed stopped, or the robot was down: the moment to enter has passed
        log.info("no entry on %s %s: candle ended %.0f min ago", symbol, tf, late / 60)
        return []
    published = []
    prefs = settings.get()
    for strategy in FUNCS:
        val = get_validation(symbol, tf, strategy)
        params = (val or {}).get("live_params")
        if not val or not val.get("passed") or not params:
            continue
        if not settings.scan_allowed(symbol, strategy, val.get("grade", "X"), prefs, tf):
            continue
        if learning.paused(symbol, strategy):   # paused by the learner after a run of live losses
            continue
        cands = candidates(strategy, f.tail(400), params)
        if cands.empty or cands.index[-1] != last_t:
            continue
        cand = cands.iloc[-1]
        if repeats_idea(symbol, tf, int(cand["direction"])):
            continue
        sid = _sig_id(symbol, tf, strategy, last_t.isoformat())
        if db.q1("SELECT id FROM signals WHERE id=?", (sid,)) or db.q1(
                "SELECT id FROM no_trade WHERE symbol=? AND timeframe=? AND strategy=? AND bar_time=?",
                (symbol, tf, strategy, last_t.isoformat())):
            continue
        ev = evaluate_candidate(symbol, tf, strategy, f, cand, last_t)
        dec = ev["decision"]
        if not dec["approved"]:
            learning.record_rejected(symbol, tf, strategy, cand, dec, last_t)   # followed anyway: learn from misses
            with db.tx() as c:
                c.execute("INSERT OR IGNORE INTO no_trade(symbol,timeframe,strategy,bar_time,direction,score,data,created_at) "
                          "VALUES(?,?,?,?,?,?,?,?)", (symbol, tf, strategy, last_t.isoformat(), ev["direction"],
                                                       dec["score"], json.dumps(dec, ensure_ascii=False), clock.now()))
            continue
        from .risk import quality
        q = quality({"score": dec["score"], "grade": val.get("grade"), "rr": round(float(ev["rr"]), 2),
                     "stats": val.get("stats"), "timemachine": ev.get("timemachine")})
        if q["score"] < prefs.get("min_quality", 0):
            dec = {**dec, "approved": False, "blocked_by": [f"جودة {q['score']}/100 أقل من حدك {prefs['min_quality']}"]}
            with db.tx() as c:
                c.execute("INSERT OR IGNORE INTO no_trade(symbol,timeframe,strategy,bar_time,direction,score,data,created_at) "
                          "VALUES(?,?,?,?,?,?,?,?)", (symbol, tf, strategy, last_t.isoformat(), ev["direction"],
                                                       dec["score"], json.dumps(dec, ensure_ascii=False), clock.now()))
            continue
        published.append(publish(symbol, tf, strategy, cand, ev, last_t))
    published += scan_high_accuracy(symbol, tf, f, prefs)
    return published


def scan_high_accuracy(symbol: str, tf: str, f: pd.DataFrame, prefs: dict) -> list[dict]:
    """The high-accuracy book (60-70% out-of-sample win rate, small targets): same agents and guards, own profile."""
    from . import accuracy
    if not prefs.get("high_accuracy", True):
        return []
    out = []
    last_t = f.index[-1]
    for b in accuracy.entries(symbol, tf):
        strategy, val = b["strat"], accuracy.validation(b)
        if not settings.scan_allowed(symbol, strategy, val["grade"], prefs, tf):
            continue
        cands = candidates(strategy, f.tail(400), val["live_params"])
        if cands.empty or cands.index[-1] != last_t:
            continue
        cand = cands.iloc[-1]
        if repeats_idea(symbol, tf, int(cand["direction"])):
            continue
        if db.q1("SELECT id FROM signals WHERE id=?", (_sig_id(symbol, tf, strategy + "_acc", last_t.isoformat()),)):
            continue
        ev = evaluate_candidate(symbol, tf, strategy, f, cand, last_t, val=val, min_rr=0.95)
        if not ev["decision"]["approved"]:
            learning.record_rejected(symbol, tf, strategy + "_acc", cand, ev["decision"], last_t)
            continue
        out.append(publish(symbol, tf, strategy, cand, ev, last_t, profile="high_acc"))
    return out


def publish(symbol, tf, strategy, cand, ev, bar_time, profile: str = "big_rr") -> dict:
    inst = INSTRUMENT_MAP[symbol]
    dec, val = ev["decision"], ev["validation"]
    d = ev["direction"]
    sid = _sig_id(symbol, tf, strategy + ("_acc" if profile == "high_acc" else ""), bar_time.isoformat())
    a = float(ev["row"]["atr"])
    sig = {
        "id": sid, "symbol": symbol, "name_ar": inst.name_ar, "timeframe": tf, "strategy": strategy,
        "strategy_ar": STRATEGIES[strategy].name_ar, "direction": d,
        "entry": float(cand["entry"]), "entry_zone": [float(cand["entry"] - 0.1 * a), float(cand["entry"] + 0.1 * a)],
        "stop": float(cand["stop"]), "target": float(cand["target"]), "rr": round(float(ev["rr"]), 2),
        # TP1 halfway: take part of the profit and move the stop to the entry; TP2 = the full target
        # owner's rule: TP1 at 2R (close half, stop to entry), TP2 = the full target (3 to 4R)
        "tp1": float(cand["entry"] + d * 2.0 * abs(float(cand["entry"]) - float(cand["stop"]))), "tp2": float(cand["target"]),
        "valid_until": clock.now() + MAX_TRADE_BARS * __import__("aurivex.quant.features", fromlist=["TF_SECONDS"]).TF_SECONDS[tf],
        "invalidation": float(cand["stop"]), "expires_bars": MAX_TRADE_BARS,
        "bar_time": bar_time.isoformat(), "score": dec["score"], "grade": val["grade"],
        "stats": {k: val["stats"][k] for k in ("n", "win_rate", "wr_low", "wr_high", "expectancy", "profit_factor", "max_dd")},
        "agents": dec, "regime": ev["row"]["regime"],
        "explanation": explain(symbol, tf, strategy, d, dec, ev["row"]),
        "timemachine": ev.get("timemachine"),
        "source": inst.provider, "published_at": clock.now(),
        "news_ahead": [{k: e[k] for k in ("title_ar", "currency_ar", "impact_ar", "ts")} for e in ev["news"]["ahead"][:3]],
        "levels": None, "obstacle": None,
        "warning": "تحليل آلي وليس نصيحة استثمارية. الأداء السابق لا يضمن النتائج. التزم بإدارة المخاطر.",
        "profile": profile, "shift_to_broker": inst.provider_symbol.endswith("=F"),      # futures feed (gold, silver, oil): not the broker's price
    }
    if profile == "high_acc":   # one target, reached more often: TP1 = TP2 = the target
        sig["strategy_ar"] += " · دقة عالية"
        sig["tp1"] = sig["tp2"] = float(cand["target"])
    try:
        from . import extras
        sig["levels"] = extras.day_levels(symbol)
        sig["obstacle"] = extras.obstacle(sig, sig["levels"])
    except Exception:
        log.info("day levels unavailable for %s", symbol, exc_info=True)
    h = ledger.append("signal", sid, {k: sig[k] for k in (
        "id", "symbol", "timeframe", "strategy", "direction", "entry", "stop", "target", "rr", "bar_time", "grade", "score")})
    with db.tx() as c:
        c.execute("INSERT INTO signals(id,symbol,timeframe,strategy,direction,entry,stop,target,rr,score,grade,bar_time,"
                  "published_at,expires_bars,status,data,ledger_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (sid, symbol, tf, strategy, d, sig["entry"], sig["stop"], sig["target"], sig["rr"], sig["score"],
                   sig["grade"], sig["bar_time"], sig["published_at"], MAX_TRADE_BARS, "ACTIVE",
                   json.dumps(sig, ensure_ascii=False), h))
    from .data.providers import last_price
    notify.signal(sig, last_price(inst))
    from . import accounts   # demo/paper auto execution on linked accounts (never live)
    accounts.on_signal(sig)
    return sig


def _resolve(f: pd.DataFrame, bar_time: str, d: int, stop: float, target: float, max_bars: int):
    """Same rules as the backtest. Returns (status, exit_price, exit_time) or None while open."""
    t0 = pd.Timestamp(bar_time)
    after = f[f.index > t0]
    for i, (t, r) in enumerate(after.iterrows()):
        hit_stop = r["low"] <= stop if d == 1 else r["high"] >= stop
        hit_tgt = r["high"] >= target if d == 1 else r["low"] <= target
        if hit_stop:
            return "loss", stop, t
        if hit_tgt:
            return "win", target, t
        if i + 1 >= max_bars:
            return "expired", float(r["close"]), t
    return None


def track_active(symbol: str, tf: str, f: pd.DataFrame) -> None:
    inst = INSTRUMENT_MAP[symbol]
    for s in db.q("SELECT * FROM signals WHERE status='ACTIVE' AND symbol=? AND timeframe=?", (symbol, tf)):
        if s["strategy"].startswith("scalp_"):
            continue                    # scalper.py follows its own signals on its own candles
        res = _resolve(f, s["bar_time"], s["direction"], s["stop"], s["target"], s["expires_bars"])
        if not res:
            continue
        outcome, px, t = res
        risk = abs(s["entry"] - s["stop"])
        r = (px - s["entry"]) * s["direction"] / risk - brokerscan.real_spread(inst) * 1.1 / risk
        status = "EXPIRED" if outcome == "expired" else "COMPLETED"
        out = "win" if r > 0 else "loss"
        with db.tx() as c:
            c.execute("UPDATE signals SET status=?, closed_at=?, exit_price=?, r_result=?, outcome=? WHERE id=?",
                      (status, t.timestamp(), px, r, out, s["id"]))
        ledger.append("outcome", s["id"], {"id": s["id"], "status": status, "outcome": out, "exit": px,
                                           "r": round(r, 4), "exit_time": t.isoformat()})
        notify.outcome(s, status, out, r)
        from . import accounts
        accounts.on_outcome(s, px, r)
    # paper trades follow the same bars
    from . import paper
    paper.track(symbol, tf, f, _resolve)
    learning.track_shadow(symbol, tf, f, _resolve)


# -------------------------------------------------------------------- weather
def weather(symbol: str, tf: str = "4h") -> dict:
    inst = INSTRUMENT_MAP[symbol]
    f = features(symbol, tf, max_age=600)
    if len(f) < 250:
        return {"symbol": symbol, "status": "unknown", "label": "غير متاح", "reasons": ["لا توجد بيانات كافية"]}
    row = f.iloc[-1]
    q = quality(f, inst, tf)
    reasons = []
    reg = row["regime"]
    status = "good"
    if not q.ok:
        status, reasons = "closed", [q.reason]
    elif reg == "volatile":
        status = "bad"
        reasons.append("تقلب حاد غير طبيعي، والانزلاق والمفاجآت أعلى.")
    elif reg in ("range", "quiet"):
        status = "caution"
        reasons.append("لا يوجد اتجاه واضح. يناسب صفقات النطاق فقط وبحجم أصغر.")
    else:
        reasons.append(f"{REGIME_AR[reg]} واضح على إطار {tf}.")
    if status == "good" and int(row.get("htf_trend", 0)) not in (0, 1 if reg == "trend_up" else -1):
        status = "caution"
        reasons.append("الإطار الأعلى يعارض الاتجاه الحالي.")
    nr = calendar.news_risk(symbol)
    soon = [e for e in calendar.news_risk(symbol, horizon_hours=2)["ahead"] if e["minutes"] <= 120]
    news = None
    if nr["blocked"] and status != "closed":
        e = nr["blocked"][0]
        status, news = "bad", e
        reasons.insert(0, f"⚠️ خبر قوي: «{e['title_ar']}» ({e['currency_ar']}) " +
                       (f"بعد {e['minutes']} دقيقة." if e["minutes"] >= 0 else f"صدر قبل {-e['minutes']} دقيقة.") +
                       " ابتعد عن الدخول الآن.")
    elif soon and status == "good":
        e = soon[0]
        status, news = "caution", e
        reasons.insert(0, f"خبر قوي بعد {e['minutes']} دقيقة: «{e['title_ar']}».")
    prev = f["close"].iloc[-2]
    labels = {"good": "مناسب", "caution": "حذر", "bad": "غير مناسب", "closed": "السوق مغلق"}
    return {
        "symbol": symbol, "name_ar": inst.name_ar, "asset_class": inst.asset_class, "tf": tf,
        "price": float(row["close"]), "change_pct": float((row["close"] / prev - 1) * 100),
        "regime": reg, "regime_ar": REGIME_AR.get(reg, reg),
        "trend": int(1 if row["close"] > row["ema50"] > row["ema200"] else -1 if row["close"] < row["ema50"] < row["ema200"] else 0),
        "htf_trend": int(row.get("htf_trend", 0)), "rsi": float(row["rsi"]), "adx": float(row["adx"]),
        "atr_pct": None if pd.isna(row["atr_pct"]) else float(row["atr_pct"]),
        "status": status, "label": "خبر قوي" if (news and status == "bad") else labels[status], "reasons": reasons,
        "bar_time": f.index[-1].isoformat(), "news": news and {k: news[k] for k in ("title_ar", "currency_ar", "minutes")},
    }


# -------------------------------------------------------------------- loop
_stop = threading.Event()


def warn_active_news() -> None:
    """Telegram heads-up when a high-impact release approaches an open signal (once per signal+event)."""
    warned = set(db.kv_get("news_warned", []))
    changed = False
    for s in db.q("SELECT id, symbol, timeframe FROM signals WHERE status='ACTIVE'"):
        for e in calendar.news_risk(s["symbol"])["blocked"]:
            key = f"{s['id']}|{e['id']}"
            if key in warned or e["minutes"] < 0:
                continue
            notify.news_warning(s, e)
            warned.add(key)
            changed = True
    if changed:
        db.kv_set("news_warned", sorted(warned)[-500:])


def scan_all() -> None:
    from . import cloudhost
    if cloudhost.standby():  # cloud copy waits while the laptop runs Aurivex
        state["scan"]["standby"] = True
        return
    state["scan"]["standby"] = False
    sc = state["scan"]
    sc["running"] = True
    t0 = time.time()
    errs = []
    try:
        calendar.refresh()
        warn_active_news()
    except Exception:
        log.warning("calendar step failed: %s", traceback.format_exc())
    wanted = settings.enabled_symbols() if settings.get()["scanner_on"] else set()
    with_active = {r["symbol"] for r in db.q("SELECT DISTINCT symbol FROM signals WHERE status='ACTIVE'")}
    for inst in INSTRUMENTS:
        if inst.symbol not in wanted and inst.symbol not in with_active:
            continue  # switched off and nothing to follow up
        for tf in config.timeframes_for(inst.symbol, LIVE_TFS):
            if _stop.is_set():
                break
            try:
                scan_symbol(inst.symbol, tf, new=inst.symbol in wanted)
            except Exception as e:  # keep scanning other markets
                errs.append(f"{inst.symbol} {tf}: {type(e).__name__}")
                log.warning("scan failed %s %s\n%s", inst.symbol, tf, traceback.format_exc())
    refresh_weather()
    from . import accounts
    accounts.sync_all()
    sc.update(running=False, last_cycle=clock.now(), cycles=sc["cycles"] + 1, errors=errs[-10:],
              last_duration=round(time.time() - t0, 1))


def refresh_weather() -> list[dict]:
    items = []
    for inst in INSTRUMENTS:
        try:
            items.append(weather(inst.symbol))
        except Exception as e:
            items.append({"symbol": inst.symbol, "name_ar": inst.name_ar, "asset_class": inst.asset_class,
                          "status": "unknown", "label": "غير متاح", "reasons": [f"تعذّر جلب البيانات ({type(e).__name__})"]})
    weather_board.update(updated=clock.now(), items=items)
    return items


def loop() -> None:
    clock.sync()
    try:
        calendar.refresh()
        refresh_weather()  # fast first paint for the dashboard
    except Exception:
        log.warning("initial weather failed: %s", traceback.format_exc())
    while not _stop.is_set():
        try:
            from . import cloudhost
            if cloudhost.enabled():
                pass  # the cloud uses the laptop's lab results; it never runs the heavy lab itself
            elif validation_due():
                run_validation()
            elif not cloudhost.enabled() and unvalidated_symbols():
                todo = unvalidated_symbols()
                run_validation(symbols=todo)
                db.kv_set("validation_attempted", sorted(set(db.kv_get("validation_attempted", [])) | set(todo)))
            scan_all()
            learning.maybe_run(lambda s_, t_: features(s_, t_, max_age=3600), _resolve)
        except Exception:
            log.error("engine loop error\n%s", traceback.format_exc())
        _stop.wait(config.SCAN_INTERVAL_SECONDS)


def start_background() -> threading.Thread:
    t = threading.Thread(target=loop, name="aurivex-engine", daemon=True)
    t.start()
    return t


def stop_background() -> None:
    _stop.set()
