"""Last check of the Nasdaq 1h squeeze breakout with a near target (passed gold_highwr_study.py and highwr_confirm.py):
2012 to now with overnight financing (6% a year of the position, charged for the hours held, both directions), long against
short, holding time, worst drawdown, and the same untouched rules on the S&P 500 and the Dow/DAX as a second opinion.
Run: python research/nas_squeeze_check.py SYMBOL"""
from __future__ import annotations

import datetime as dt
import sys

import numpy as np
import pandas as pd

import gold_highwr_study as g
import market_study as ms

RULES = [(1.0, 0.8), (2.5, 0.8), (2.5, 0.6)]
SRC = {"NAS100": "NSXUSD", "US500": "SPXUSD", "GER40": "GRXEUR"}
SPREAD = {"GER40": 0.0001}
FIN = 0.06 / (365 * 24 * 3600e9)


def main(sym):
    from aurivex.quant.features import build
    from aurivex.strategies import candidates
    g.hd.START = dt.date(2012, 1, 1)
    m = g.hd.load(SRC[sym])
    m.index = m.index.as_unit("ns")
    sp, src = ms.spreads()
    cost = sp.get(sym, SPREAD.get(sym, 0.0002)) * (1 + ms.SLIP)
    m1 = {k: m[k].to_numpy(float) for k in ("open", "high", "low", "close")}
    m1["t"] = m.index.asi8
    a, b = g.sc.rs(m, "60min"), g.sc.rs(m, "240min")
    a["volume"], b["volume"] = 0.0, 0.0
    f = build(a, b, "4h")
    L = [f"# {sym} 1h squeeze breakout, near target", "", f"{m.index[0]:%Y-%m-%d} to {m.index[-1]:%Y-%m-%d}, cost per trade {cost:.4%} ({src.get(sym, 'assumed')}) plus 6% a year financing.", "",
         "| stop x / target | part | trades | a week | win % | exp after all costs | PF | t | median hours held | max drawdown R | worst losing run |", "|---|" + "---|" * 10]
    for sl, tp in RULES:
        c = candidates("squeeze_breakout", f, {"r_target": 3.0, "sl_mult": sl})
        c = c[~c.index.duplicated()]
        d, risk = c["direction"].to_numpy(np.int64), c["risk"].to_numpy(float)
        t = c.index.as_unit("ns").asi8 + 3600_000_000_000
        v = g.simulate((t, d, risk), m1, 60, 1, cost, (tp, 0.0))
        k = np.searchsorted(t, v["t"], side="right") - 1          # the signal behind each trade (entry is within 15 min of it)
        rp = risk[k] / m1["open"][np.searchsorted(m1["t"], v["t"])]
        held = v["x"] - v["t"]
        net = v["net"] - held * FIN / rp
        yr = pd.to_datetime(v["t"]).year
        for part, q in (("all", net == net), ("buy", d[k] == 1), ("sell", d[k] == -1), ("2012-2022", yr <= 2022), ("2023-now", yr >= 2023), ("last 12 months", v["t"] >= m1["t"][-1] - 365 * 86400 * 10**9)):
            x = net[q]
            if len(x) < 5:
                continue
            eq = np.cumsum(x)
            dd = (np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max()
            run = best = 0
            for r in x:
                run = run + 1 if r <= 0 else 0
                best = max(best, run)
            s = ms.st(x)
            weeks = (v["t"][q][-1] - v["t"][q][0]) / (7 * 86400e9)
            L.append(f"| x{sl} / {tp}R | {part} | {s['n']} | {s['n'] / max(weeks, 1):.1f} | {s['wr']} | {s['exp']:+.3f} | {s['pf']} | {s['t']} | {np.median(held[q]) / 3600e9:.0f} | {dd:.1f} | {best} |")
        L.append(f"| x{sl} / {tp}R | stop distance: median {np.median(rp):.2%} of the price | | | | | | | | | |")
    print("\n".join(L))
    (ms.ROOT / "research" / "results" / f"SQUEEZE_{sym}.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
