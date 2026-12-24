"""The three rules followed by aurivex/daily3.py, entered late as the robot enters (it looks every 5 minutes)."""
import numpy as np
import pandas as pd

import daily3_study as D

lines = ["# The three rules of daily3.py, stop 120 / target 450, by minutes late", "", "| slot | late | trades | wins | R 2019-22 | R 2023-26 | worst fall | R all | PF | worst trade |", "|---|---|---|---|---|---|---|---|---|---|"]
total = {}
for sym, picks in (("XAUUSD", [("burst 1.5", "morning", 0)]), ("NSXUSD", [("clock+60 trend", "noon", 1), ("clock+90 buy", "afternoon", 0)])):
    px, pt, sp = D.MK[sym]
    m1 = D.i2.load_m1(sym)
    T = m1.index
    mod = (T.hour * 60 + T.minute).to_numpy().astype(np.int64)
    sig = D.signals(m1)
    for rule, slot, be in picks:
        ei, d = sig[(rule, slot)]
        for late in (0, 3, 6, 10):
            e = np.minimum(ei + late, len(T) - 1)
            r = np.zeros(len(e))
            D.sim(*(m1[k].to_numpy() for k in ("open", "high", "low", "close")), mod, e, d, 120 * pt / px, 450 * pt / px, sp / px, be, r)
            s = pd.Series(r, index=T[e])
            total.setdefault(late, []).append(s)
            eq = s.cumsum()
            lines.append(f"| {slot} | {late} | {len(s)} | {(s > 0).mean():.0%} | {s[s.index < D.SPLIT].mean():+.3f} | {s[s.index >= D.SPLIT].mean():+.3f} | {(eq.cummax() - eq).max():.0f}R | {s.mean():+.3f} | {s[s > 0].sum() / -s[s < 0].sum():.2f} | {s.min():.1f}R on {s.idxmin():%Y-%m-%d %H:%M} |")
for late, x in total.items():
    s = pd.concat(x).sort_index()
    eq, m = s.cumsum(), s.groupby(s.index.strftime("%Y-%m")).sum()
    day = s.groupby(s.index.normalize()).sum()
    lines.append(f"| **all** | {late} | {len(s)} | {(s > 0).mean():.0%} | {s[s.index < D.SPLIT].mean():+.3f} | {s[s.index >= D.SPLIT].mean():+.3f} | {(eq.cummax() - eq).max():.0f}R; months in profit {(m > 0).mean():.0%}, worst month {m.min():.0f}R, worst day {day.min():.1f}R |")
(D.OUT / "DAILY3_LATE.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
