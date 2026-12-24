"""Fresh-data check of the rules that passed gold_highwr_study.py: SAME rules, nothing re-tuned, on 2012-2022, years that
study never saw. A lucky pick out of 5,148 tries should fall back to about zero here.
Run: python research/highwr_confirm.py -> research/results/HIGHWR_CONFIRM.md"""
from __future__ import annotations

import datetime as dt
import json
import sys

import numpy as np
import pandas as pd

import gold_highwr_study as g
import market_study as ms

RULES = {"XAUUSD": [("rsi2_pullback", 1.5, "london+ny", "any", 0.7, 3.0), ("donchian_trend", 1.5, "all", "daily trend", 0.4, 0.0),
                    ("rsi2_pullback", 1.5, "london+ny", "any", 0.5, 3.0), ("rsi2_pullback", 1.5, "london+ny", "any", 0.5, 2.0)],
         "NAS100": [("squeeze_breakout", 2.5, "all", "any", 0.8, 0.0), ("squeeze_breakout", 1.0, "all", "any", 0.8, 0.0), ("squeeze_breakout", 2.5, "all", "any", 0.6, 0.0)]}


def run(sym):
    from aurivex.quant.features import build
    from aurivex.strategies import candidates
    g.hd.START, g.hd.END = dt.date(2012, 1, 1), dt.date(2023, 1, 1)
    m = g.hd.load(ms.SRC.get(sym, sym))
    m = m[m.index < pd.Timestamp("2023-01-01", tz="UTC")]
    m.index = m.index.as_unit("ns")
    sp, _ = ms.spreads()
    cost = sp[sym] * (1 + ms.SLIP)
    m1 = {k: m[k].to_numpy(float) for k in ("open", "high", "low", "close")}
    m1["t"] = m.index.asi8
    day = m["close"].resample("1D").last().dropna()
    trend = np.sign(day - day.rolling(50).mean()).shift(1)
    a, b = g.sc.rs(m, "60min"), g.sc.rs(m, "240min")
    a["volume"], b["volume"] = 0.0, 0.0
    f = build(a, b, "4h")
    L = [f"## {sym}", "", f"Fresh data {m.index[0]:%Y-%m-%d} to {m.index[-1]:%Y-%m-%d}, {len(m):,} minutes, today's spread {sp[sym] * 100:.4f}% of the price.", "",
         "| rule (1h) | trades | win % | exp before | exp after | PF | t | cost x1.5 | 5 min late | random p | years up |", "|---|" + "---|" * 10]
    js = []
    rng = np.random.default_rng(7)
    for name, sl, hrs, w, x1, x2 in RULES[sym]:
        c = candidates(name, f, {"r_target": 3.0, "sl_mult": sl})
        c = c[~c.index.duplicated()]
        d = c["direction"].to_numpy(np.int64)
        k = np.ones(len(c), bool)
        if hrs != "all":
            k &= (c.index.hour >= 7) & (c.index.hour < 20)
        if w != "any":
            k &= trend.reindex(c.index, method="ffill").fillna(0).to_numpy() == d
        sg = (c.index.as_unit("ns").asi8[k] + 3600_000_000_000, d[k], c["risk"].to_numpy(float)[k])
        v = g.simulate(sg, m1, 60, 1, cost, (x1, x2))
        s = ms.st(v["net"], v["gross"])
        s15, late = ms.st(g.simulate(sg, m1, 60, 1, cost * 1.5, (x1, x2))["net"]), ms.st(g.simulate(sg, m1, 60, 5, cost, (x1, x2))["net"])
        at = np.searchsorted(m1["t"], sg[0]).clip(0, len(m1["t"]) - 1)
        beat = 0
        for _ in range(300):
            j = (at + int(rng.integers(3 * 1440, len(m1["t"]) - 3 * 1440))) % (len(m1["t"]) - 2)
            o = np.argsort(j)
            q = g.simulate((m1["t"][j][o], sg[1][o], (sg[2] / m1["open"][at] * m1["open"][j])[o]), m1, 60, 1, cost, (x1, x2))
            beat += q["net"].mean() >= v["net"].mean()
        yr = pd.Series(v["net"], index=pd.to_datetime(v["t"])).groupby(lambda t: t.year).agg(["size", "mean", "sum"])
        rule = g.name((60, name, sl, hrs, w, x1, x2))
        L.append(f"| {rule} | {s['n']} | {s['wr']} | {s['gross']:+.3f} | {s['exp']:+.3f} | {s['pf']} | {s['t']} | {s15['exp']:+.3f} | {late['exp']:+.3f} | {(beat + 1) / 301:.3f} | {int((yr['sum'] > 0).sum())}/{len(yr)} |")
        js.append({"sym": sym, "rule": rule, **s, "years": {int(y): [int(r["size"]), round(float(r["mean"]), 3)] for y, r in yr.iterrows()}})
    L += ["", "By year (trades, average R): "] + [f"- {x['rule']}: " + ", ".join(f"{y}: {n} / {e:+.2f}" for y, (n, e) in x["years"].items()) for x in js]
    return L + [""], js


if __name__ == "__main__":
    L, J = ["# Fresh-data check of the high win rate rules", ""], []
    for s in sys.argv[1:] or RULES:
        a, b = run(s)
        L += a
        J += b
    out = ms.ROOT / "research" / "results"
    (out / "HIGHWR_CONFIRM.md").write_text("\n".join(L) + "\n")
    json.dump(J, open(out / "highwr_confirm.json", "w"), default=float, indent=1)
    print("\n".join(L))
