"""Self-learning team: the agents grade each other every day and the team re-weights itself.

What it learns from (no hindsight, no look-ahead):
  1. live signals that closed (win/loss in R, after costs),
  2. "shadow" trades: candidates the team REJECTED, followed on the real bars anyway. A rejected
     candidate that would have won is a mistake too, and the agents that blocked it pay for it,
  3. a replay of each validated strategy over the market's full history (bar-local agents only).

How it learns:
  * For every advisory agent: average R of trades it supported (+1) vs trades it opposed (-1).
    Each average is shrunk toward the overall average (small samples count for little).
  * Markets help each other: an agent's score in one asset class (gold, forex, crypto...) is pooled
    toward its score across ALL markets, so a lesson learned on gold also guides silver until silver
    has enough trades of its own.
  * Weight multiplier = exp(ALPHA * lift), kept between 0.25x and 2.5x, and moved at most 25% per day.

Safety (the real-trade guard is untouched):
  * Mandatory guards (risk, statistics, data, news block, edge, exposure, spike, pump, cooldown) are
    never learned: they always keep their veto.
  * New weights are adopted only if they beat the current ones on the NEWEST 30% of the trades,
    which the learner never saw while fitting (walk-forward). Otherwise the old weights stay.
  * A strategy+market whose recent live results fall far below its validated numbers is paused
    for 7 days (it learns from its own mistakes) and re-checked.
"""
from __future__ import annotations

import json
import logging
import math
import time
import traceback

import pandas as pd

from . import agents, brokerscan, clock, config, db

log = logging.getLogger("aurivex.learning")

# advisory agents only: the mandatory guards keep their veto and their weights
LEARNABLE = ("trend", "htf", "structure", "momentum", "volatility", "regime", "session",
             "dollar", "mood", "volume", "mtf", "candle", "btc")
# agents that can be recomputed on any past bar (used by the history replay)
REPLAYABLE = ("trend", "htf", "structure", "momentum", "volatility", "regime", "session", "volume", "candle")
NAME_AR = {"trend": "وكيل الاتجاه", "htf": "وكيل الإطار الأعلى", "structure": "وكيل هيكل السوق",
           "momentum": "وكيل الزخم", "volatility": "وكيل التذبذب", "regime": "وكيل حالة السوق",
           "session": "وكيل الجلسات", "dollar": "وكيل الدولار", "mood": "وكيل مزاج الكريبتو",
           "volume": "وكيل الحجم", "mtf": "وكيل توافق الإطارات", "candle": "وكيل شمعة الدخول",
           "btc": "وكيل البيتكوين"}

ALPHA = 1.5            # how strongly a lift (in R) changes the weight
PRIOR = 20             # shrinkage strength of each average toward the overall average (trades)
POOL = 40              # shrinkage of an asset class toward all markets together (trades)
MIN_MULT, MAX_MULT = 0.25, 2.5
MAX_STEP = 1.25        # a weight moves at most x1.25 or /1.25 per learning run
MIN_TRAIN, MIN_TEST = 60, 30
EVERY = 20 * 3600      # learn about once a day
PAUSE_DAYS = 7
MAX_REPLAY_PER_SERIES = 400

SCHEMA = """
CREATE TABLE IF NOT EXISTS learn_samples (
  id TEXT PRIMARY KEY, ts REAL, symbol TEXT, timeframe TEXT, strategy TEXT, asset_class TEXT,
  source TEXT, votes TEXT, r REAL);
CREATE TABLE IF NOT EXISTS shadow (
  id TEXT PRIMARY KEY, symbol TEXT, timeframe TEXT, strategy TEXT, bar_time TEXT, direction INTEGER,
  entry REAL, stop REAL, target REAL, asset_class TEXT, votes TEXT, created_at REAL, status TEXT);
"""


def _init() -> None:
    with db.tx() as c:
        c.executescript(SCHEMA)


# ------------------------------------------------------------------ applying the learned weights
def weights() -> dict:
    """{"global": {agent: mult}, "by_class": {asset_class: {agent: mult}}} (empty = all 1.0)."""
    return db.kv_get("agent_weights", {}) or {}


def multiplier(agent: str, asset_class: str, w: dict | None = None) -> float:
    w = weights() if w is None else w
    by = (w.get("by_class") or {}).get(asset_class) or {}
    return float(by.get(agent, (w.get("global") or {}).get(agent, 1.0)))


def adjust(votes: list, asset_class: str) -> dict:
    """Scale the advisory agents' weights in place by what the team has learned. Returns the multipliers used."""
    w = weights()
    used = {}
    for v in votes:
        if v.agent in LEARNABLE and not v.mandatory:
            m = multiplier(v.agent, asset_class, w)
            if abs(m - 1.0) > 1e-6:
                v.weight = round(v.weight * m, 4)
                used[v.agent] = round(m, 3)
    return used


def paused(symbol: str, strategy: str) -> dict | None:
    p = (db.kv_get("learn_paused", {}) or {}).get(f"{symbol}|{strategy}")
    if p and p.get("until", 0) > clock.now():
        return p
    return None


# ------------------------------------------------------------------ collecting experience
def _votes_of(decision: dict) -> dict:
    out = {}
    for side in ("agree", "neutral", "disagree"):
        for v in decision.get(side) or []:
            out[v["agent"]] = int(v["vote"])
    return out


def _add_sample(c, sid, ts, symbol, tf, strategy, asset_class, source, votes, r) -> None:
    c.execute("INSERT OR IGNORE INTO learn_samples(id,ts,symbol,timeframe,strategy,asset_class,source,votes,r) "
              "VALUES(?,?,?,?,?,?,?,?,?)", (sid, ts, symbol, tf, strategy, asset_class, source,
                                           json.dumps({k: v for k, v in votes.items() if k in LEARNABLE}), float(r)))


def record_rejected(symbol: str, tf: str, strategy: str, cand, decision: dict, bar_time) -> None:
    """Remember a candidate the team turned down, to follow it on the real bars (shadow trade)."""
    try:
        _init()
        inst = config.INSTRUMENT_MAP[symbol]
        sid = f"{symbol}|{tf}|{strategy}|{pd.Timestamp(bar_time).isoformat()}"
        with db.tx() as c:
            c.execute("INSERT OR IGNORE INTO shadow(id,symbol,timeframe,strategy,bar_time,direction,entry,stop,target,"
                      "asset_class,votes,created_at,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (sid, symbol, tf, strategy, pd.Timestamp(bar_time).isoformat(), int(cand["direction"]),
                       float(cand["entry"]), float(cand["stop"]), float(cand["target"]), inst.asset_class,
                       json.dumps(_votes_of(decision)), clock.now(), "OPEN"))
    except Exception:
        log.warning("shadow record failed\n%s", traceback.format_exc())


def track_shadow(symbol: str, tf: str, f: pd.DataFrame, resolve) -> int:
    """Close shadow trades that hit their stop/target/expiry on the real bars. Returns how many closed."""
    _init()
    inst = config.INSTRUMENT_MAP[symbol]
    n = 0
    for s in db.q("SELECT * FROM shadow WHERE status='OPEN' AND symbol=? AND timeframe=?", (symbol, tf)):
        res = resolve(f, s["bar_time"], s["direction"], s["stop"], s["target"], 48)
        if not res:
            if clock.now() - (s["created_at"] or 0) > 30 * 86400:
                with db.tx() as c:
                    c.execute("UPDATE shadow SET status='STALE' WHERE id=?", (s["id"],))
            continue
        _, px, t = res
        risk = abs(s["entry"] - s["stop"]) or 1e-12
        r = (px - s["entry"]) * s["direction"] / risk - brokerscan.real_spread(inst) * 1.1 / risk
        with db.tx() as c:
            c.execute("UPDATE shadow SET status='CLOSED' WHERE id=?", (s["id"],))
            _add_sample(c, "shadow|" + s["id"], pd.Timestamp(t).timestamp(), symbol, tf, s["strategy"],
                        s["asset_class"], "shadow", json.loads(s["votes"]), r)
        n += 1
    return n


def harvest_live() -> int:
    """Turn closed live signals into learning samples."""
    _init()
    n = 0
    rows = db.q("SELECT s.id, s.symbol, s.timeframe, s.strategy, s.closed_at, s.r_result, s.data FROM signals s "
                "LEFT JOIN learn_samples l ON l.id = 'live|' || s.id "
                "WHERE s.status != 'ACTIVE' AND s.r_result IS NOT NULL AND l.id IS NULL")
    with db.tx() as c:
        for s in rows:
            try:
                d = json.loads(s["data"] or "{}")
            except Exception:
                continue
            inst = config.INSTRUMENT_MAP.get(s["symbol"])
            votes = _votes_of(d.get("agents") or {})
            if not votes or not inst:
                continue
            _add_sample(c, "live|" + s["id"], s["closed_at"] or clock.now(), s["symbol"], s["timeframe"], s["strategy"],
                        inst.asset_class, "live", votes, s["r_result"])
            n += 1
    return n


def replay(symbol: str, tf: str, f: pd.DataFrame, strategy: str, params: dict, resolve) -> list[dict]:
    """Replay one validated strategy over the past bars; the bar-local agents vote on each entry."""
    from .strategies import candidates
    inst = config.INSTRUMENT_MAP[symbol]
    cands = candidates(strategy, f, params)
    if cands.empty:
        return []
    cands = cands.iloc[:-1].tail(MAX_REPLAY_PER_SERIES)       # the last bar has no future yet
    out = []
    for t, cand in cands.iterrows():
        row, d = f.loc[t], int(cand["direction"])
        res = resolve(f, t.isoformat(), d, float(cand["stop"]), float(cand["target"]), 48)
        if not res:
            continue
        _, px, t_exit = res
        risk = abs(float(cand["entry"]) - float(cand["stop"])) or 1e-12
        r = (px - float(cand["entry"])) * d / risk - brokerscan.real_spread(inst) * 1.1 / risk
        try:
            vs = [agents.trend_agent(row, d), agents.htf_agent(row, d), agents.structure_agent(row, d),
                  agents.momentum_agent(row, d), agents.volatility_agent(row, d), agents.regime_agent(row, strategy),
                  agents.session_agent(pd.Timestamp(t), inst), agents.volume_agent(row, inst.asset_class),
                  agents.candle_agent(row, d)]
        except Exception:
            continue
        out.append({"ts": pd.Timestamp(t_exit).timestamp(), "asset_class": inst.asset_class, "source": "replay",
                    "votes": {v.agent: v.vote for v in vs}, "r": float(r)})
    return out


# ------------------------------------------------------------------ the learner itself
def _mean_shrunk(total: float, n: int, base: float, k: float = PRIOR) -> float:
    return (total + k * base) / (n + k)


SOURCE_WEIGHT = {"live": 3.0, "shadow": 2.0, "replay": 1.0}   # today's real market counts more than old history


def _w(s: dict) -> float:
    return SOURCE_WEIGHT.get(s.get("source"), 1.0)


def _lifts(samples: list[dict]) -> dict:
    """{agent: (lift_in_R, n_plus, n_minus)} for one group of samples (live and shadow trades weigh more)."""
    if not samples:
        return {}
    base = sum(_w(s) * s["r"] for s in samples) / sum(_w(s) for s in samples)
    out = {}
    for a in LEARNABLE:
        plus = [s for s in samples if s["votes"].get(a) == 1]
        minus = [s for s in samples if s["votes"].get(a) == -1]
        if not plus and not minus:
            continue
        mp = _mean_shrunk(sum(_w(s) * s["r"] for s in plus), sum(_w(s) for s in plus), base)
        mm = _mean_shrunk(sum(_w(s) * s["r"] for s in minus), sum(_w(s) for s in minus), base)
        out[a] = (mp - mm, len(plus), len(minus))
    return out


def fit(samples: list[dict]) -> dict:
    """Learn weight multipliers: global, then per asset class pooled toward the global lesson."""
    g = _lifts(samples)
    glob = {a: _clip(math.exp(ALPHA * lift)) for a, (lift, _, _) in g.items()}
    by_class = {}
    for cls in sorted({s["asset_class"] for s in samples}):
        local = _lifts([s for s in samples if s["asset_class"] == cls])
        ws = {}
        for a, (lift, n_p, n_m) in local.items():
            gl = g.get(a, (0.0, 0, 0))[0]
            n = n_p + n_m
            pooled = (n * lift + POOL * gl) / (n + POOL)        # learn from the other markets too
            ws[a] = _clip(math.exp(ALPHA * pooled))
        by_class[cls] = ws
    detail = {a: {"lift": round(l, 3), "n_plus": p, "n_minus": m} for a, (l, p, m) in g.items()}
    return {"global": glob, "by_class": by_class, "detail": detail}


def _clip(x: float) -> float:
    return round(min(MAX_MULT, max(MIN_MULT, x)), 3)


def _score(s: dict, w: dict) -> float:
    """Weighted agreement of the advisory agents on one sample, same formula as agents.decide."""
    tot = num = 0.0
    for a, v in s["votes"].items():
        base = BASE_WEIGHT.get(a, 1.0) * multiplier(a, s["asset_class"], w)
        tot += base
        num += base * (v + 1) / 2
    return num / tot if tot else 0.5


BASE_WEIGHT = {"trend": 1.0, "htf": 1.5, "structure": 1.0, "momentum": 0.8, "volatility": 0.8, "regime": 1.2,
               "session": 0.5, "dollar": 1.0, "mood": 0.8, "volume": 0.7, "mtf": 1.2, "candle": 0.8, "btc": 1.2}


def top_half_r(samples: list[dict], w: dict) -> float:
    """Mean R of the better-scored half of the trades: does the team pick the better trades?"""
    if not samples:
        return 0.0
    ranked = sorted(samples, key=lambda s: _score(s, w), reverse=True)
    top = ranked[: max(1, len(ranked) // 2)]
    return sum(_w(s) * s["r"] for s in top) / sum(_w(s) for s in top)


def _step(old: dict, new: dict) -> dict:
    """Move at most MAX_STEP per run from the current weights toward the new ones."""
    def mv(o: dict, n: dict) -> dict:
        out = {}
        for a in set(o) | set(n):
            ov, nv = float(o.get(a, 1.0)), float(n.get(a, 1.0))
            out[a] = _clip(min(ov * MAX_STEP, max(ov / MAX_STEP, nv)))
        return out
    by = {cls: mv((old.get("by_class") or {}).get(cls, {}), ws) for cls, ws in (new.get("by_class") or {}).items()}
    return {"global": mv(old.get("global") or {}, new.get("global") or {}), "by_class": by}


def learn(samples: list[dict], current: dict | None = None) -> dict:
    """Walk-forward: fit on the older 70%, test on the newest 30% the fit never saw. Adopt only if better."""
    current = current or {}
    samples = sorted(samples, key=lambda s: s["ts"])
    cut = int(len(samples) * 0.7)
    train, test = samples[:cut], samples[cut:]
    report = {"n": len(samples), "n_train": len(train), "n_test": len(test), "adopted": False,
              "sources": {k: sum(1 for s in samples if s.get("source") == k) for k in ("live", "shadow", "replay")}}
    if len(train) < MIN_TRAIN or len(test) < MIN_TEST:
        report["why"] = f"لا توجد صفقات كافية بعد ({len(samples)}). يحتاج {MIN_TRAIN + MIN_TEST} على الأقل."
        return {"weights": current, "report": report}
    cand = fit(train)
    cand_w = _step(current, cand)
    r_now, r_new = top_half_r(test, current), top_half_r(test, cand_w)
    report.update(test_r_current=round(r_now, 4), test_r_new=round(r_new, 4))
    if r_new + 1e-9 < r_now:
        report["why"] = "الأوزان الجديدة لم تتفوق على الحالية في الصفقات الأحدث، فبقيت الحالية."
        return {"weights": current, "report": report}
    final = _step(current, fit(samples))          # passed out-of-sample: refit on everything, move gradually
    final["detail"] = fit(samples)["detail"]
    report["adopted"] = True
    report["why"] = "الأوزان الجديدة اختارت صفقات أفضل في الفترة الأحدث التي لم تُستخدم في التعلم، فاعتُمدت."
    return {"weights": final, "report": report}


def review_strategies() -> dict:
    """Pause a strategy on a market when its last live trades fall far below what it was validated for."""
    from .engine import get_validation
    paused_ = {k: v for k, v in (db.kv_get("learn_paused", {}) or {}).items() if v.get("until", 0) > clock.now()}
    rows = db.q("SELECT symbol, timeframe, strategy, r_result, outcome FROM signals WHERE status!='ACTIVE' "
                "AND r_result IS NOT NULL ORDER BY closed_at DESC LIMIT 2000")
    groups: dict[tuple, list] = {}
    for r in rows:
        groups.setdefault((r["symbol"], r["timeframe"], r["strategy"]), []).append(r)
    for (sym, tf, strat), rs in groups.items():
        last = rs[:12]
        if len(last) < 10:
            continue
        wr = sum(1 for r in last if r["outcome"] == "win") / len(last)
        exp = sum(r["r_result"] for r in last) / len(last)
        val = get_validation(sym, tf, strat) or {}
        low = (val.get("stats") or {}).get("wr_low", 0.4)
        if exp < -0.3 and wr < low - 0.10:
            paused_[f"{sym}|{strat}"] = {"until": clock.now() + PAUSE_DAYS * 86400, "win_rate": round(wr, 3),
                                         "expectancy": round(exp, 3), "expected_low": low, "tf": tf}
    db.kv_set("learn_paused", paused_)
    return paused_


def gather(replay_series: list | None = None) -> list[dict]:
    _init()
    rows = db.q("SELECT ts, asset_class, source, votes, r FROM learn_samples ORDER BY ts DESC LIMIT 20000")
    samples = [{"ts": r["ts"], "asset_class": r["asset_class"], "source": r["source"],
                "votes": json.loads(r["votes"]), "r": r["r"]} for r in rows]
    return samples + list(replay_series or [])


def run(features_fn=None, resolve=None) -> dict:
    """One learning round: collect experience, learn, validate, adopt or keep, write an Arabic report."""
    _init()
    t0 = time.time()
    harvest_live()
    rep: list[dict] = []
    if features_fn and resolve:
        from .engine import get_validation
        from .strategies import FUNCS
        for inst in config.INSTRUMENTS:
            # every timeframe the market is traded on live (scalp markets include 5m/15m), the daily chart excluded
            for tf in [t for t in config.timeframes_for(inst.symbol, ["1h", "4h"]) if t != "1d"]:
                try:
                    f = None
                    for strat in FUNCS:
                        val = get_validation(inst.symbol, tf, strat)
                        if not val or not val.get("passed") or not val.get("live_params"):
                            continue
                        f = f if f is not None else features_fn(inst.symbol, tf)
                        if len(f) < 300:
                            break
                        rep += replay(inst.symbol, tf, f, strat, val["live_params"], resolve)
                except Exception:
                    log.warning("replay failed %s %s\n%s", inst.symbol, tf, traceback.format_exc())
    res = learn(gather(rep), weights())
    if res["report"]["adopted"]:
        hist = db.kv_get("agent_weights_history", []) or []
        hist.append({"at": clock.now(), "weights": res["weights"]})
        db.kv_set("agent_weights_history", hist[-30:])
        db.kv_set("agent_weights", res["weights"])
    paused_ = review_strategies()
    report = {**res["report"], "at": clock.now(), "seconds": round(time.time() - t0, 1),
              "paused": paused_, "weights": weights(), "text_ar": ""}
    report["text_ar"] = text_ar(report)
    db.kv_set("learn_report", report)
    db.kv_set("learn_last", clock.now())
    return report


def due() -> bool:
    return clock.now() - float(db.kv_get("learn_last", 0) or 0) > EVERY


def maybe_run(features_fn=None, resolve=None, announce: bool = True) -> bool:
    if not due():
        return False
    try:
        rep = run(features_fn, resolve)
    except Exception:
        log.error("learning failed\n%s", traceback.format_exc())
        db.kv_set("learn_last", clock.now())
        return True
    if announce:   # once a day: what the team learned + the real score of every signal
        try:
            from . import notify, statuspage   # app feed + Telegram + WhatsApp
            title, _, body = rep["text_ar"].partition("\n")
            score = [x for x in statuspage.scorecard(db, clock.now()) if x.startswith("- ") or x.startswith("## ")]
            notify.push("system", title, body + "\n\n" + "\n".join(score).replace("## ", ""))
        except Exception:
            pass
    return True


def text_ar(r: dict) -> str:
    lines = ["🧠 Aurivex | تقرير التعلم الذاتي اليومي",
             f"تعلّم الفريق من {r['n']} صفقة (حقيقية {r['sources'].get('live', 0)}، "
             f"مرفوضة تمت متابعتها {r['sources'].get('shadow', 0)}، تاريخية {r['sources'].get('replay', 0)})."]
    lines.append(("✅ " if r["adopted"] else "⏸️ ") + r.get("why", ""))
    if "test_r_new" in r:
        lines.append(f"اختبار على أحدث الصفقات: الأوزان الحالية {r['test_r_current']:+.2f}R، الجديدة {r['test_r_new']:+.2f}R لكل صفقة.")
    g = (r.get("weights") or {}).get("global") or {}
    up = sorted([(a, m) for a, m in g.items() if m > 1.05], key=lambda x: -x[1])[:3]
    down = sorted([(a, m) for a, m in g.items() if m < 0.95], key=lambda x: x[1])[:3]
    if up:
        lines.append("💪 وكلاء أثبتوا أنهم يختارون صفقات أفضل (صوتهم أقوى الآن): "
                     + "، ".join(f"{NAME_AR.get(a, a)} ×{m:.2f}" for a, m in up))
    if down:
        lines.append("🔻 وكلاء أخطأوا أكثر (صوتهم أضعف الآن): " + "، ".join(f"{NAME_AR.get(a, a)} ×{m:.2f}" for a, m in down))
    for k, p in (r.get("paused") or {}).items():
        sym, strat = k.split("|")
        lines.append(f"⛔ أوقفتُ مؤقتاً {strat} على {sym} لمدة {PAUSE_DAYS} أيام: آخر صفقاتها فازت {p['win_rate']:.0%} فقط "
                     f"ومتوسطها {p['expectancy']:+.2f}R.")
    lines.append("حراس الأمان (المخاطر، الأخبار، التحقق الإحصائي...) لا تتغير أبداً، والتداول الحقيقي يبقى بموافقتك.")
    return "\n".join(lines)


def public_summary() -> dict:
    """What may be shown publicly: counts, the out-of-sample test and the global agent weights. Nothing private."""
    r = db.kv_get("learn_report", {}) or {}
    return {"at": r.get("at"), "n": r.get("n", 0), "sources": r.get("sources", {}), "adopted": r.get("adopted", False),
            "test_r_current": r.get("test_r_current"), "test_r_new": r.get("test_r_new"),
            "paused_count": len(r.get("paused") or {}), "seconds": r.get("seconds"),
            "weights": {NAME_AR.get(a, a): m for a, m in ((r.get("weights") or {}).get("global") or {}).items()}}
