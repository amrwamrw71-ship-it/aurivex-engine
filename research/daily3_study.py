"""Three trades a day on gold / Nasdaq (user 2026-12-24): one in the morning, one at noon, one in the afternoon (Aden),
stop 35-40 points, target 100-200 points. 1 point = $0.10 on gold, 1.0 on the Nasdaq.

Distances and spread are a fixed share of price (today's price as reference), so each year is tested with the trade as it looks today.
HistData 1-minute (bid) 2019 -> now. DEV 2019-2022 chooses, HOLDOUT 2023+ only judges. Buys enter at the ask, sells leave at the ask,
stop first when both are touched in one minute, gaps fill at the open, everything closed at 20:45 UTC. At most one trade per slot.
Wider stops (80, 120) with the same reward ratios are run as well, to see whether the tight stop is the problem.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import ict2_study as i2  # noqa: E402

OUT = ROOT / "research" / "results"
SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
# reference price now, one point, the broker's measured median spread (state/broker-costs.json)
MK = {"XAUUSD": (3644.59, 0.1, 0.367), "NSXUSD": (27990.8, 1.0, 2.84)}
SLOTS = {"morning": (5, 9), "noon": (9, 12), "afternoon": (13, 16)}      # UTC; Aden = +3
STOPS = (35, 40, 80, 120)
RRS = {35: (100 / 35, 150 / 35, 200 / 35), 40: (2.5, 3.75, 5.0), 80: (2.5, 3.75), 120: (2.5, 3.75)}
FLAT = 20 * 60 + 45


@njit(cache=True)
def sim(o, h, l, c, mod, ei, d, S, T, sp, be, out):
    n = len(c)
    for k in range(len(ei)):
        i = ei[k]
        ref = o[i]
        s, t, q = S * ref, T * ref, sp * ref
        side = d[k]
        e = ref + q if side > 0 else ref
        st, r, moved = s, 0.0, False
        j = i
        while True:
            # distance from entry in the trade's favour, at prices we could really leave at
            if side > 0:
                op, hi, lo, cl = o[j] - e, h[j] - e, l[j] - e, c[j] - e
            else:
                op, hi, lo, cl = e - o[j] - q, e - l[j] - q, e - h[j] - q, e - c[j] - q
            if j > i and op <= -st:
                r = op / s
                break
            if lo <= -st:
                r = -st / s
                break
            if hi >= t:
                r = t / s
                break
            if be and not moved and hi >= s:
                st, moved = 0.0, True
            if j + 1 >= n or mod[j] >= FLAT or j - i > 960 or mod[j + 1] < mod[j]:
                r = cl / s
                break
            j += 1
        out[k] = r


def signals(m1: pd.DataFrame):
    """{(rule, slot): (entry index in m1, side)}; every rule only knows closed 5-minute candles."""
    b = m1.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    end = b.index + pd.Timedelta(minutes=5)                       # when the candle is known
    c, h, l, o = (b[x] for x in ("close", "high", "low", "open"))
    h1 = c.resample("1h", label="right", closed="left").last().dropna()
    tr = np.sign(h1.ewm(span=20).mean() - h1.ewm(span=50).mean())
    trend = tr.reindex(end, method="ffill").to_numpy()
    day = end.normalize()
    dopen = o.groupby(b.index.normalize()).transform("first")
    dc = c.groupby(b.index.normalize()).last().shift(1)
    pday = dc.reindex(b.index.normalize()).to_numpy()
    dif = c.diff()
    up, dn = dif.clip(lower=0).ewm(alpha=.5, adjust=False).mean(), (-dif.clip(upper=0)).ewm(alpha=.5, adjust=False).mean()
    rsi2 = (100 - 100 / (1 + up / dn.replace(0, np.nan))).fillna(50).to_numpy()
    atr = (h - l).rolling(24).mean()
    ema = c.ewm(span=20).mean()
    body = ((c - o) / atr).to_numpy()
    C, H, L = c.to_numpy(), h.to_numpy(), l.to_numpy()
    mom = {n: np.sign(c - c.shift(n)).to_numpy() for n in (12, 48)}
    base = {"trend": trend, "mom1h": mom[12], "mom4h": mom[48], "dayopen": np.sign(c - dopen).to_numpy(), "prevclose": np.sign(C - pday)}
    mins = end.hour * 60 + end.minute
    T1 = m1.index.as_unit("s").asi8
    E = end.as_unit("s").asi8
    ent = np.searchsorted(T1, E)
    good = (ent < len(T1)) & (T1[np.minimum(ent, len(T1) - 1)] - E <= 300)
    dayid = day.as_unit("s").asi8
    out = {}

    def add(name, slot, side):
        a, z = SLOTS[slot]
        m = (side != 0) & np.isfinite(side) & good & (mins >= a * 60) & (mins < z * 60)
        ix = np.flatnonzero(m)
        _, first = np.unique(dayid[ix], return_index=True)
        ix = ix[first]
        out[(name, slot)] = (ent[ix].astype(np.int64), side[ix].astype(np.float64))

    for slot, (a, z) in SLOTS.items():
        for off in (0, 60, 90 if slot == "afternoon" else 120):
            at = mins == a * 60 + off
            for nm, s in base.items():
                add(f"clock+{off} {nm}", slot, np.where(at, s, 0))
                add(f"clock+{off} against {nm}", slot, np.where(at, -s, 0))
            add(f"clock+{off} buy", slot, np.where(at, 1.0, 0))
        ddf = pd.DataFrame({"h": H, "l": L, "d": dayid, "m": mins})
        for w in (30, 60, 180):
            r = ddf[(ddf.m > a * 60 - w) & (ddf.m <= a * 60)].groupby("d").agg(h=("h", "max"), l=("l", "min"))
            hi, lo = r.h.reindex(dayid).to_numpy(), r.l.reindex(dayid).to_numpy()
            brk = np.where(C > hi, 1.0, np.where(C < lo, -1.0, 0))
            sweep = np.where((H > hi) & (C < hi), -1.0, np.where((L < lo) & (C > lo), 1.0, 0))
            for nm, s in (("break", brk), ("fade break", -brk), ("sweep", sweep)):
                add(f"{nm} {w}m", slot, s)
                add(f"{nm} {w}m +trend", slot, np.where(s == trend, s, 0))
        for lim in (5, 10):
            s = np.where((rsi2 < lim) & (trend > 0), 1.0, np.where((rsi2 > 100 - lim) & (trend < 0), -1.0, 0))
            add(f"pullback rsi2<{lim}", slot, s)
        e = ema.to_numpy()
        add("ema20 bounce", slot, np.where((trend > 0) & (L <= e) & (C > e), 1.0, np.where((trend < 0) & (H >= e) & (C < e), -1.0, 0)))
        for k in (1.5, 2.5):
            s = np.where(np.abs(body) > k, np.sign(body), 0)
            add(f"burst {k}", slot, s)
            add(f"burst {k} +trend", slot, np.where(s == trend, s, 0))
            add(f"fade burst {k}", slot, -s)
    return out


def st(r):
    if len(r) < 2:
        return 0, 0.0, 0.0, 0.0
    return len(r), float((r > 0).mean() * 100), float(r.mean()), float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)) + 1e-12))


def main():
    rows, plans, base_lines = [], [], []
    for sym, (px, pt, spr) in MK.items():
        m1 = i2.load_m1(sym)
        o, h, l, c = (m1[x].to_numpy() for x in ("open", "high", "low", "close"))
        mod = (m1.index.hour * 60 + m1.index.minute).to_numpy().astype(np.int64)
        T = m1.index
        print(sym, len(m1), T[0], T[-1], flush=True)
        keep = {}
        for (rule, slot), (ei, d) in signals(m1).items():
            dev = np.asarray(T[ei] < SPLIT)
            for S in STOPS:
                for rr in RRS[S]:
                    for be in (0, 1):
                        r = np.zeros(len(ei))
                        sim(o, h, l, c, mod, ei, d, S * pt / px, S * rr * pt / px, spr / px, be, r)
                        a, b = st(r[dev]), st(r[~dev])
                        pf = r[r > 0].sum() / max(-r[r < 0].sum(), 1e-9)
                        key = (sym, slot, rule, S, round(S * rr), be)
                        rows.append([*key, *a, *b, pf])
                        keep[key] = (T[ei], r)
        # the plan the user described: in every slot take the rule that was best on DEV only, then look at HOLDOUT
        df = pd.DataFrame([x for x in rows if x[0] == sym], columns=COLS)
        for name, sel in (("stop 35-40", df[df.stop <= 40]), ("stop 80-120", df[df.stop >= 80])):
            tot = []
            for slot in SLOTS:
                q = sel[(sel.slot == slot) & (sel.dev_n >= 300)]
                w = q.loc[q.dev_r.idxmax()]
                t, r = keep[tuple(w[k] for k in COLS[:6])]
                plans.append(f"| {sym} | {name} | {slot} | {w.rule} | {w.stop}/{w.target}{' BE' if w.be else ''} | {w.dev_n} | {w.dev_wr:.0f}% | {w.dev_r:+.3f} | {w.hold_n} | {w.hold_wr:.0f}% | {w.hold_r:+.3f} |")
                tot.append(pd.Series(r, index=t))
            a = pd.concat(tot).sort_index()
            y = a.groupby(a.index.year).agg(["size", "mean", "sum"])
            hh = a[a.index >= SPLIT]
            eq = hh.cumsum()
            dd = float((eq.cummax() - eq).max())
            plans.append(f"| {sym} | {name} | **all 3** | | | | | | {len(hh)} | {100 * (hh > 0).mean():.0f}% | **{hh.mean():+.3f}** (sum {hh.sum():+.0f}R, worst fall {dd:.0f}R, {len(hh) / hh.index.normalize().nunique():.1f}/day) |")
            plans.append(f"| | by year | | " + ", ".join(f"{k}: {v['mean']:+.2f}" for k, v in y.iterrows()) + " | | | | | | | |")
        for S in STOPS:
            q = df[(df.stop == S) & (df.be == 0) & (df.dev_n >= 300)]
            for t, g in q.groupby("target"):
                base_lines.append(f"| {sym} | {S}/{t} | {len(g)} | {(g.dev_r.mean() + g.hold_r.mean()) / 2:+.3f} | {(g.hold_wr.mean()):.0f}% | {100 * S / (S + t):.0f}% | {(g.hold_r > 0).mean() * 100:.0f}% |")
    df = pd.DataFrame(rows, columns=COLS)
    df.to_csv(OUT / "daily3_all.csv.gz", index=False, float_format="%.4f")
    ok = df[(df.dev_n >= 150) & (df.hold_n >= 60) & (df.dev_r >= .05) & (df.hold_r >= .05) & (df.pf >= 1.1)]
    ok = ok.assign(z=(ok.dev_t + ok.hold_t) / 2 ** .5).sort_values("z", ascending=False)
    top = df[df.dev_n >= 300].sort_values("dev_t", ascending=False).head(25)
    fmt = lambda x: "```\n" + x.to_string(index=False, float_format=lambda v: f"{v:.3f}") + "\n```\n"
    (OUT / "DAILY3_SUMMARY.md").write_text(
        f"# Three trades a day, {len(df)} configurations\n\n## Average rule\n| market | stop/target | rules | mean R | win % | needed before costs | rules above 0 on holdout |\n|---|---|---|---|---|---|---|\n"
        + "\n".join(base_lines) + "\n\n## Best rule per slot on DEV, judged on HOLDOUT\n| market | group | slot | rule | stop/target | dev n | wr | R | hold n | wr | R |\n|---|---|---|---|---|---|---|---|---|---|---|\n"
        + "\n".join(plans) + f"\n\n## Pass dev and holdout (>= 0.05R, PF >= 1.1): {len(ok)}\n" + fmt(ok.head(40)) + "\n## Top 25 on DEV\n" + fmt(top))
    print((OUT / "DAILY3_SUMMARY.md").read_text())


COLS = ["sym", "slot", "rule", "stop", "target", "be", "dev_n", "dev_wr", "dev_r", "dev_t", "hold_n", "hold_wr", "hold_r", "hold_t", "pf"]
if __name__ == "__main__":
    main()
