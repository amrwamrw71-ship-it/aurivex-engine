"""Gold 1h rsi2 pullback, half at 0.7R: what changes when the live robot follows it. The study closed half the moment 0.7R
was touched; the robot looks once every 5 minutes, and a position of the smallest lot cannot be halved at all.
Variants: touch (study) / look every 5 min / look every 5 min without halving (stop to entry only) / one target at 0.7R, 1R.
Also the Nasdaq rule entered 1, 3 and 6 minutes late. Same costs as before plus 6% a year financing. 2012 to now."""
import datetime as dt

import numpy as np
import pandas as pd
from numba import njit

import gold_highwr_study as g
import market_study as ms

FIN = 0.06 / (365 * 24 * 3600e9)


@njit(cache=True)
def walk(entry_i, d, risk, h, tp, frac, every, hold, op, hi, lo, cl):
    n, m = len(entry_i), len(op)
    r, ex, busy = np.full(n, np.nan), np.zeros(n, np.int64), -1
    for k in range(n):
        i = entry_i[k]
        if i <= busy or i >= m - 1:
            continue
        e, q, dk = op[i], risk[k], d[k]
        end, stop, got, taken, out, j = min(i + hold, m - 1), -1.0, 0.0, False, np.nan, i
        while j <= end:
            worst = (lo[j] - e) / q if dk == 1 else (e - hi[j]) / q
            best = (hi[j] - e) / q if dk == 1 else (e - lo[j]) / q
            if worst <= stop:
                out = got + (1 - frac * taken) * stop
                break
            if best >= tp:
                out = got + (1 - frac * taken) * tp
                break
            now = best if every == 1 else (cl[j] - e) * dk / q
            if not taken and (j - i + 1) % every == 0 and now >= h:
                taken, got, stop = True, frac * (h if every == 1 else now), 0.0
            j += 1
        if np.isnan(out):
            j = end
            out = got + (1 - frac * taken) * (cl[end] - e) * dk / q
        r[k], ex[k], busy = out, j, j
    return r, ex


def go(sym, name, sl, liquid, variants, delays=(1,)):
    from aurivex.quant.features import build
    from aurivex.strategies import candidates
    m = g.hd.load(ms.SRC.get(sym, sym))
    m.index = m.index.as_unit("ns")
    cost = ms.spreads()[0][sym] * (1 + ms.SLIP)
    o, h, l, c = (m[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    t1 = m.index.asi8
    a, b = g.sc.rs(m, "60min"), g.sc.rs(m, "240min")
    a["volume"], b["volume"] = 0.0, 0.0
    s = candidates(name, build(a, b, "4h"), {"r_target": 3.0, "sl_mult": sl})
    s = s[~s.index.duplicated()]
    if liquid:
        s = s[(s.index.hour >= 7) & (s.index.hour < 20)]
    print(f"\n## {sym} {name} {m.index[0]:%Y-%m-%d}..{m.index[-1]:%Y-%m-%d}\n| variant | period | n | win % | exp | PF | t |\n|---|---|---|---|---|---|---|")
    for dl in delays:
        i = np.searchsorted(t1, s.index.as_unit("ns").asi8 + (60 + dl) * 60 * 10**9)
        k = i < len(t1) - 1
        i, d, q = i[k], s["direction"].to_numpy(np.int64)[k], s["risk"].to_numpy(float)[k]
        k = (t1[i] - (s.index.as_unit("ns").asi8[: len(k)][k] + 3600 * 10**9) <= 40 * 60 * 10**9) & (o[i] * cost / q <= 0.25)
        i, d, q = i[k], d[k], q[k]
        for lab, hf, tp, frac, every in variants:
            r, x = walk(i, d, q, hf, tp, frac, every, 2880, o, h, l, c)
            z = ~np.isnan(r)
            rp = q[z] / o[i[z]]
            net = r[z] - cost / rp - (t1[x[z]] - t1[i[z]]) * FIN / rp
            y = pd.to_datetime(t1[i[z]]).year
            for per, w in (("2012-2022", y <= 2022), ("2023-now", y >= 2023)):
                v = ms.st(net[w])
                v['n'] and print(f"| {lab}, entry +{dl} min | {per} | {v['n']} | {v['wr']} | {v['exp']:+.3f} | {v['pf']} | {v['t']} |", flush=True)


g.hd.START = dt.date(2012, 1, 1)
go("XAUUSD", "rsi2_pullback", 1.5, True, [("touch, half", .7, 3., .5, 1), ("look 5m, half", .7, 3., .5, 5), ("look 5m, no half", .7, 3., 0., 5), ("single 0.7R", 9., .7, 0., 1), ("single 1R", 9., 1., 0., 1), ("single 3R", 9., 3., 0., 1)], (1, 6, 12, 20))
go("NAS100", "squeeze_breakout", 2.5, False, [("single 0.8R", 9., .8, 0., 1)], (1, 6, 12, 20))
