"""Forensic report: where candidates die between the strategy and the broker, and what each filter cost or saved.

Aggregates only (no money, no account numbers), so it is safe in a public log: python -m aurivex.forensics [hours]

"Would have been" results come from the shadow book (learning.record_rejected): every rejected candidate is followed on
the real bars with the backtest's own rules and costs. They are measured, never guessed; candidates whose stop/target
was not reached yet are counted as open."""
from __future__ import annotations

import collections
import json
import sys
import time

import pandas as pd

SCALP = {"5m", "15m"}


def _j(s) -> dict:
    try:
        return json.loads(s or "{}")
    except Exception:
        return {}


def _stats(rs: list[float]) -> dict:
    n = len(rs)
    if not n:
        return {"n": 0}
    gp, gl = sum(r for r in rs if r > 0), -sum(r for r in rs if r <= 0)
    return {"n": n, "wr": round(sum(r > 0 for r in rs) / n, 3), "sum_r": round(sum(rs), 2), "exp_r": round(sum(rs) / n, 3),
            "pf": round(gp / gl, 2) if gl else None}


def classify(n_done: int, exp_r: float | None, essential: bool) -> str:
    """Owner's five classes. A filter is judged only on what it rejected: rejected losers = it protected money."""
    if essential:
        return "Essential protection"
    if n_done < 20 or exp_r is None:
        return "Insufficient evidence"
    if exp_r <= -0.05:
        return "Useful optimization"
    if exp_r >= 0.10:
        return "Excessively restrictive"
    return "Redundant or neutral"


ESSENTIAL = {"news": "وكيل الأخبار الاقتصادية", "data": "وكيل جودة البيانات", "risk": "وكيل المخاطر",
             "spike": "حارس الشمعة العنيفة", "pump": "حارس الضخ والتفريغ"}
EXPOSURE = "وكيل التعرّض (المحفظة)"


def reasons(d: dict) -> list[str]:
    """Every blocker of one rejected candidate, as stable names (numbers stripped)."""
    out = []
    for b in d.get("blocked_by") or []:
        b = str(b)
        if b == EXPOSURE:
            txt = " ".join(v.get("reason", "") for v in d.get("disagree") or [] if v.get("agent") == "exposure")
            out.append("exposure: max open signals" if "الحد الأقصى" in txt else "exposure: same bet twice already")
        elif b.startswith("الفلتر الذكي للذهب"):
            out.append("gold meta-filter")
        elif b.startswith("جودة"):
            out.append("min quality setting")
        else:
            out.append(b)
    return out or ["team score below minimum"]


def collect(hours: float) -> dict:
    from . import accounts, db, learning
    from .quant.features import TF_SECONDS
    db.init(); accounts.init(); learning._init()
    since = time.time() - hours * 3600
    shadow = {r["id"][7:]: r["r"] for r in db.q("SELECT id, r FROM learn_samples WHERE source='shadow'")}
    sigs = db.q("SELECT * FROM signals")
    pos = db.q("SELECT * FROM account_positions")
    out: dict = {"hours": hours}

    per_reason = collections.defaultdict(lambda: {"n": 0, "sole": 0, "r": [], "sole_r": [], "scalp": 0})
    exposure = collections.Counter()
    style = collections.defaultdict(collections.Counter)
    by_day = collections.defaultdict(collections.Counter)
    for r in db.q("SELECT * FROM no_trade WHERE created_at>=?", (since,)):
        rs, st = reasons(_j(r["data"])), "scalp" if r["timeframe"] in SCALP else "day/swing"
        key = f"{r['symbol']}|{r['timeframe']}|{r['strategy']}|{pd.Timestamp(r['bar_time']).isoformat()}"
        res = shadow.get(key)
        style[st]["rejected"] += 1
        by_day[time.strftime("%m-%d", time.gmtime(r["created_at"]))]["rejected"] += 1
        for x in rs:
            p = per_reason[x]
            p["n"] += 1
            p["scalp"] += st == "scalp"
            if res is not None:
                p["r"].append(res)
            if len(rs) == 1:
                p["sole"] += 1
                if res is not None:
                    p["sole_r"].append(res)
        if any(x.startswith("exposure") for x in rs):
            t = r["created_at"]
            act = [s for s in sigs if s["published_at"] <= t and (not s["closed_at"] or s["closed_at"] > t)]
            held = {p_["signal_id"] for p_ in pos if p_["opened_at"] <= t and (not p_["closed_at"] or p_["closed_at"] > t)}
            real = sum(s["id"] in held for s in act)
            exposure["rejections"] += 1
            exposure["active signals counted (sum)"] += len(act)
            exposure["of them really open at the broker (sum)"] += real
            exposure["rejections with 0-1 real positions open"] += real <= 1
    out["reasons"] = {k: {"rejected": v["n"], "scalp": v["scalp"], "sole_blocker": v["sole"], "all": _stats(v["r"]), "sole": _stats(v["sole_r"]),
                          "class": classify(len(v["sole_r"]), (sum(v["sole_r"]) / len(v["sole_r"])) if v["sole_r"] else None,
                                            k in ESSENTIAL.values())}
                      for k, v in sorted(per_reason.items(), key=lambda kv: -kv[1]["n"])}
    out["exposure"] = dict(exposure)

    held_ids = {p["signal_id"] for p in pos}
    lat = collections.defaultdict(list)
    done = collections.defaultdict(list)
    for s in sigs:
        if s["published_at"] < since:
            continue
        st = "scalp" if s["timeframe"] in SCALP else "day/swing"
        style[st]["published"] += 1
        style[st]["reached the broker"] += s["id"] in held_ids
        by_day[time.strftime("%m-%d", time.gmtime(s["published_at"]))]["published"] += 1
        lat[s["timeframe"]].append(s["published_at"] - pd.Timestamp(s["bar_time"]).timestamp() - TF_SECONDS.get(s["timeframe"], 0))
        if s["r_result"] is not None:
            done[st].append(s["r_result"]); done["traded" if s["id"] in held_ids else "not traded"].append(s["r_result"])
    out["styles"] = {k: dict(v) for k, v in style.items()}
    out["by_day"] = {k: dict(v) for k, v in sorted(by_day.items())}
    out["signal_results"] = {k: _stats(v) for k, v in done.items()}
    out["publish_delay_s"] = {k: {"n": len(v), "median": round(sorted(v)[len(v) // 2]), "max": round(max(v))} for k, v in lat.items()}
    now = time.time()
    out["active_now"] = [{"symbol": s["symbol"], "tf": s["timeframe"], "age_h": round((now - s["published_at"]) / 3600, 1),
                          "really_open": any(p["signal_id"] == s["id"] and p["status"] == "OPEN" for p in pos)}
                         for s in sigs if s["status"] == "ACTIVE"]
    out["positions"] = []
    by_id = {s["id"]: s for s in sigs}
    for p in pos:
        s = by_id.get(p["signal_id"]) or {}
        out["positions"].append({"symbol": p["symbol"], "tf": s.get("timeframe"), "strategy": s.get("strategy"), "status": p["status"],
                                 "opened": time.strftime("%m-%d %H:%M", time.gmtime(p["opened_at"])),
                                 "held_h": round(((p["closed_at"] or now) - p["opened_at"]) / 3600, 1),
                                 "broker_r": p["r"] and round(p["r"], 2), "signal_r": s.get("r_result") and round(s["r_result"], 2),
                                 "signal_status": s.get("status")})
    from . import config, riskengine, scalper
    out["scalper"] = scalper.summary()
    out["accounts"] = [{"mode": a["mode"], "broker": a["broker"], "status": a["status"], "auto": a["auto_on"], "real trading": config.live_trading() and a["mode"] == "live",
                        "copy of the real account": bool(_j(a["info"]).get("mirror")), "positions": sum(p["account_id"] == a["id"] for p in pos),
                        "drawdown %": round(riskengine.drawdown_pct(a["balance"] or 0, cl := sorted((p["closed_at"], p["pnl"]) for p in pos if p["account_id"] == a["id"] and p["pnl"] is not None and p["closed_at"])), 1),
                        "losses in a row": riskengine.loss_streak(cl), "halted": bool(db.kv_get(f"risk_halt:{a['id']}", "")),
                        "open": sum(p["account_id"] == a["id"] and p["status"] == "OPEN" for p in pos)} for a in db.q("SELECT * FROM broker_accounts ORDER BY id")]
    why = collections.Counter()
    for r in db.q("SELECT message FROM exec_log WHERE ts>=? AND ok=0 AND kind IN ('order','skip')", (since,)):
        why["".join(c for c in (r["message"] or "")[:60] if not c.isdigit())] += 1
    out["not_sent"] = dict(why.most_common())
    lab = collections.defaultdict(lambda: {"tested": 0, "passed": 0, "fail": collections.Counter(), "exp": []})
    for r in db.q("SELECT timeframe, passed, data FROM validations"):
        d, L = _j(r["data"]), lab[r["timeframe"]]
        L["tested"] += 1; L["passed"] += bool(r["passed"])
        for k, ok in ((d.get("gate") or {}).get("checks") or {}).items():
            L["fail"][k] += not ok
        if (d.get("stats") or {}).get("n", 0) >= 30:
            L["exp"].append(d["stats"]["expectancy"])
    out["lab"] = {k: {"tested": v["tested"], "passed": v["passed"], "failed_check": dict(v["fail"]),
                      "median_expectancy_r": round(sorted(v["exp"])[len(v["exp"]) // 2], 3) if v["exp"] else None} for k, v in lab.items()}
    return out


def main(hours: float = 336) -> int:
    for k, v in collect(hours).items():
        print(f"== {k}")
        if isinstance(v, dict):
            for a, b in v.items():
                print("  ", a, "->", json.dumps(b, ensure_ascii=False))
        elif isinstance(v, list):
            for b in v:
                print("  ", json.dumps(b, ensure_ascii=False))
        else:
            print("  ", v)
    return 0


if __name__ == "__main__":
    sys.exit(main(float(sys.argv[1]) if len(sys.argv) > 1 else 336))
