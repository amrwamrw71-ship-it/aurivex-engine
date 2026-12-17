"""Backtest of JJ Simon's «Fair Pricing» 1-minute scalping strategy (Chart Fanatics) on real 1-minute data.

Rules: aurivex/fairprice.py (same code the robot would use). Data: HistData.com 1-minute bars, 2023 -> now.
Honesty rules (same as the other Aurivex studies):
 - spread on every trade, stop and target in the same minute = LOSS, entry at the trigger candle's close,
 - DEV = before 2025-07-01, HOLDOUT = 2025-07-01 onward,
 - NQ (NSXUSD) uses the literal NQ points (25 / 38). Other markets: 1 NQ point = (their median 1-minute range)
   / (NQ's median 1-minute range) over the PREVIOUS 20 New York sessions (no look-ahead),
 - control: the same rules at a dead time (12:30, "no volume"), to see if the session opens matter.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research"))
import ts_study as hd  # noqa: E402  (HistData loader)
from aurivex import fairprice as fp  # noqa: E402

OUT = ROOT / "research" / "results"
SPLIT = hd.SPLIT
# symbol: round-trip spread in price units (Headway-like costs)
SYMBOLS = {"NSXUSD": 1.5, "XAUUSD": 0.35, "EURUSD": 0.00012, "GBPUSD": 0.00016, "USDJPY": 0.016, "SPXUSD": 0.5}


def daily_range(m1: pd.DataFrame) -> pd.Series:
    """Median 1-minute range in the 9:30-11:00 NY window, per day."""
    ny = m1.tz_convert("America/New_York")
    t = ny.index.hour * 60 + ny.index.minute
    w = ny[(t >= 570) & (t < 660)]
    return (w["high"] - w["low"]).groupby(w.index.date).median()


def scale_series(sym_rng: pd.Series, nq_rng: pd.Series) -> pd.Series:
    a = sym_rng.rolling(20, min_periods=10).median().shift(1)
    b = nq_rng.reindex(sym_rng.index).ffill().rolling(20, min_periods=10).median().shift(1)
    s = (a / b).dropna()
    # make it available for every calendar day (Asia 6 PM uses the same day's value)
    full = pd.Series(s.values, index=pd.to_datetime(list(s.index))).asfreq("D").ffill()
    return pd.Series(full.values, index=full.index.date)


def stats(tr: list[dict]) -> dict:
    if not tr:
        return {"n": 0}
    r = np.array([x["r"] for x in tr])
    wins, loss = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(eq) - eq).max())
    streak = cur = 0
    for v in r:
        cur = cur + 1 if v < 0 else 0
        streak = max(streak, cur)
    days = len({x["t"][:10] for x in tr})
    return {"n": int(len(r)), "wr": round(float((r > 0).mean()) * 100, 1), "exp": round(float(r.mean()), 3),
            "pf": round(float(wins / loss), 2) if loss > 0 else None, "total_r": round(float(r.sum()), 1),
            "max_dd_r": round(dd, 1), "lose_streak": int(streak), "per_day": round(len(r) / max(days, 1), 2)}


def split(tr):
    dev = [x for x in tr if pd.Timestamp(x["t"]) < SPLIT]
    hold = [x for x in tr if pd.Timestamp(x["t"]) >= SPLIT]
    return {"all": stats(tr), "dev": stats(dev), "holdout": stats(hold)}


def passes(s: dict) -> bool:
    d, h = s["dev"], s["holdout"]
    return (d.get("n", 0) >= 60 and h.get("n", 0) >= 30 and d.get("exp", -1) >= 0.05 and h.get("exp", -1) >= 0.05
            and (s["all"].get("pf") or 0) >= 1.1)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else list(SYMBOLS)
    base = fp.Params()
    variants = {
        "eval_book": base,                                                     # the video, evaluation mode
        "live_book": replace(base, mode="live"),                               # funded mode: BOS only, TP = fair
        "eval_news": replace(base, news=True),                                 # + 8:30 pre-news fair price
        "eval_no_bias": replace(base, bias_filter=False),
        "eval_reversion_only": replace(base, continuation=False),
        "live_reversion_only": replace(base, mode="live", continuation=False),
        "eval_pm_to_930": replace(base, pm_fair="930"),
        "eval_with_london": replace(base, sessions=("NY", "ASIA", "PM", "LONDON")),
        "eval_NY_only": replace(base, sessions=("NY",)),
        "control_dead_time": replace(base, sessions=("DEAD",), extra={"sessions": {"DEAD": (12, 30)}}),
    }
    data = {}
    for sym in only:
        t = time.time()
        data[sym] = hd.load(sym)
        m = data[sym]
        print(f"{sym}: {len(m)} minutes {m.index[0] if len(m) else '-'} -> {m.index[-1] if len(m) else '-'} ({time.time() - t:.0f}s)",
              flush=True)
    rng = {s: daily_range(m) for s, m in data.items() if len(m) > 10000}
    report = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "period": f"{hd.START} -> {hd.END}",
              "split": str(SPLIT.date()), "missing": hd.MISSING, "symbols": {}}
    for sym, m1 in data.items():
        if len(m1) < 10000:
            continue
        sc = None
        if sym != "NSXUSD":
            if "NSXUSD" not in rng:
                continue
            sc = scale_series(rng[sym], rng["NSXUSD"])
            report.setdefault("scale_median", {})[sym] = float(np.median(list(sc.values)))
        rep = {}
        for name, p in variants.items():
            t = time.time()
            tr = fp.run_sessions(m1, p, SYMBOLS[sym], sc)
            rep[name] = split(tr)
            rep[name]["pass"] = passes(rep[name])
            rep[name]["by_session"] = {s: stats([x for x in tr if x["session"] == s]) for s in sorted({x["session"] for x in tr})}
            rep[name]["by_kind"] = {k: stats([x for x in tr if x["kind"] == k]) for k in sorted({x["kind"] for x in tr})}
            if name == "eval_book":
                (OUT / f"cf_trades_{sym}.json").write_text(json.dumps(tr[-400:], default=str))
            print(f"  {sym} {name}: {rep[name]['all']} hold {rep[name]['holdout']} pass={rep[name]['pass']} ({time.time() - t:.0f}s)",
                  flush=True)
        report["symbols"][sym] = rep
        (OUT / "cf_study.json").write_text(json.dumps(report, indent=1, default=str))
    write_md(report)


def write_md(rep: dict) -> None:
    L = [f"# Fair Pricing (JJ Simon, Chart Fanatics) backtest — {rep['generated']}", "",
         f"Period {rep['period']}, holdout from {rep['split']}. R per trade after spread. Same-minute stop+target = loss.",
         f"Scale (price per NQ point, median): {rep.get('scale_median', {})}", ""]
    for sym, r in rep["symbols"].items():
        L += [f"## {sym}", "", "| variant | n | WR% | exp R | PF | total R | maxDD R | trades/day | holdout n | holdout WR% | holdout exp R | pass |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for v, s in r.items():
            a, h = s["all"], s["holdout"]
            L.append(f"| {v} | {a.get('n', 0)} | {a.get('wr', '-')} | {a.get('exp', '-')} | {a.get('pf', '-')} | {a.get('total_r', '-')} | "
                     f"{a.get('max_dd_r', '-')} | {a.get('per_day', '-')} | {h.get('n', 0)} | {h.get('wr', '-')} | {h.get('exp', '-')} | "
                     f"{'YES' if s['pass'] else 'no'} |")
        b = r.get("eval_book", {})
        L += ["", "eval_book by session: " + json.dumps({k: (v.get('n'), v.get('wr'), v.get('exp')) for k, v in b.get('by_session', {}).items()}),
              "eval_book by entry: " + json.dumps({k: (v.get('n'), v.get('wr'), v.get('exp')) for k, v in b.get('by_kind', {}).items()}), ""]
    (OUT / "CF_SUMMARY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
