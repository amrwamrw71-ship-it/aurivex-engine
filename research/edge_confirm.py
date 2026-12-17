"""Confirmation round for the edge study winners, with FIXED rules (no new selection):
  A) index_pullback (RSI2<5 over SMA200 / >95 under it, stop 2 ATR, exit on SMA5, 10 days max)
  B) trend_nr7 (NR7 day, next-day breakout in the SMA50 direction, stop = day range, target 3R, 5 days max)
Checks: 1) fresh markets never used for selection, 2) costs x2, 3) entry one hour late.
Writes research/results/edge_confirm.json + EDGE_CONFIRM.md
"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import edge_study as es  # noqa: E402

es.MARKETS.update({
    "JPXJPY": ("hd", 10.0, "abs", 0.06), "UKXGBP": ("hd", 1.5, "abs", 0.06), "FRXEUR": ("hd", 1.5, "abs", 0.06),
    "ETXEUR": ("hd", 2.0, "abs", 0.06), "AUXAUD": ("hd", 2.0, "abs", 0.06), "HKXHKD": ("hd", 10.0, "abs", 0.06),
    "EURJPY": ("hd", 0.02, "abs", 0.03), "AUDJPY": ("hd", 0.02, "abs", 0.03), "CADJPY": ("hd", 0.025, "abs", 0.03),
    "CHFJPY": ("hd", 0.03, "abs", 0.03), "NZDUSD": ("hd", 0.00018, "abs", 0.03), "USDCAD": ("hd", 0.0002, "abs", 0.03),
    "USDCHF": ("hd", 0.0002, "abs", 0.03), "EURGBP": ("hd", 0.00015, "abs", 0.03),
})
RULES = {"index_pullback": ("pullback", {"th": 5, "sk": 2.0}), "trend_nr7": ("nr7", {"rr": 3.0, "trend": True})}
PLAN = {
    "index_pullback": {"original": ["SPXUSD", "NSXUSD", "GRXEUR"], "fresh": ["JPXJPY", "UKXGBP", "FRXEUR", "ETXEUR", "AUXAUD", "HKXHKD"]},
    "trend_nr7": {"original": ["XAUUSD", "USDJPY"], "fresh": ["EURJPY", "AUDJPY", "CADJPY", "CHFJPY", "NZDUSD", "USDCAD", "USDCHF",
                                                        "EURGBP", "EURUSD", "GBPUSD", "AUDUSD", "GBPJPY", "XAGUSD", "WTIUSD"]},
}


def run(m, fam, p, delay=0):
    c = es.signals(m, fam, p)
    if delay:
        for x in c:
            x["ei"] += delay
            x.pop("entry", None) if fam != "nr7" else None
    return c, es.backtest(m, c)


def main():
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "rules": {k: v[1] for k, v in RULES.items()}, "res": {}}
    cache = {}
    for rule, groups in PLAN.items():
        fam, p = RULES[rule]
        for grp, syms in groups.items():
            for sym in syms:
                if sym not in cache:
                    h = es.load_hd(sym)
                    cache[sym] = es.Mkt(sym, h) if len(h) > 24 * 400 else None
                m = cache[sym]
                if m is None:
                    rep["res"][f"{rule}|{sym}"] = {"error": "no data"}
                    continue
                c, tr = run(m, fam, p)
                row = {"group": grp, "from": str(m.h.index[0].date()), **es.split(tr), "random_p": es.random_control(m, c, tr)}
                orig = (m.spread_abs, m.spread_pct)
                m.spread_abs = None if m.spread_abs is None else 2 * m.spread_abs
                m.spread_pct *= 2
                row["cost_x2"] = es.split(es.backtest(m, c))["all"]
                m.spread_abs, m.spread_pct = orig
                if fam != "nr7":
                    row["late_1h"] = es.split(run(m, fam, p, delay=1)[1])["all"]
                rep["res"][f"{rule}|{sym}"] = row
                print(rule, sym, grp, row["all"], "hold", row["holdout"], "p", row["random_p"], "x2", row["cost_x2"].get("exp"), flush=True)
                es.OUT.mkdir(parents=True, exist_ok=True)
                (es.OUT / "edge_confirm.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# Edge confirmation — {rep['generated']}", "", "Fixed rules, no re-selection. exp = average R after spread+swap.", "",
         "| rule | market | group | n | WR | exp | PF | dev exp | hold n | hold WR | hold exp | rand p | exp cost x2 | exp late 1h |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, r in rep["res"].items():
        if "error" in r:
            L.append(f"| {k.split('|')[0]} | {k.split('|')[1]} | - | no data |")
            continue
        a, d, h = r["all"], r["dev"], r["holdout"]
        L.append(f"| {k.split('|')[0]} | {es.NAMES.get(k.split('|')[1], k.split('|')[1])} | {r['group']} | {a.get('n', 0)} | {a.get('wr')} | {a.get('exp')} | "
                 f"{a.get('pf')} | {d.get('exp')} | {h.get('n', 0)} | {h.get('wr')} | {h.get('exp')} | {r['random_p']} | "
                 f"{r['cost_x2'].get('exp')} | {r.get('late_1h', {}).get('exp', '-')} |")
    (es.OUT / "EDGE_CONFIRM.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
