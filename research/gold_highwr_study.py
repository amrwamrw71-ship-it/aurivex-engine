"""Gold scalping with a 60-80% win rate (owner's ask, 2026-12-24): does any version EARN money after the broker's spread?

What is new against the earlier searches: the entries are the live robot's own strategies (the only group on gold with a
small positive average), but with NEAR targets (0.4R to 1.5R) and with "take half, move the stop to the entry" management.
A high win rate is easy to make with a near target; the question is whether money is left after the losses and the cost.
  - entries: the robot's 10 strategies on M5/M15/M30/H1, stop multiplier 1 / 1.5 / 2.5, all hours or London+New York,
    any direction or only with the daily trend (yesterday's close against the 50-day average)
  - exits: one target at 0.4/0.6/0.8/1/1.5R, or half at 0.5/0.7/1R then stop at the entry and the rest at 2R or 3R
  - honesty as in market_study.py: 1-minute path, stop and target in one minute = LOSS, entry one minute late, measured
    spread + 25% slippage, trades costing over 0.25R refused, one open trade per rule, DEV < 2025-07-01 chooses, later judges
  - a trade counts as a win only if it made money after costs
Gate: win rate >= 60% in both periods, dev n >= 200, exp >= 0.05R, PF >= 1.1, t >= 2; later n >= 80, exp >= 0.03R, PF >= 1.08;
      beats random timing (p <= 0.05); still positive with cost x1.5 and with a 5-minute late entry.
Blind test: every quarter the best rule of the last 12 months with >= 60% wins is traded blind for the next quarter.
Run: python research/gold_highwr_study.py XAUUSD [NAS100 US500]  -> research/results/GOLD_HIGHWR.md
"""
from __future__ import annotations

import json
import sys
import time

import numpy as np
import pandas as pd
from numba import njit

import market_study as ms

sc, hd = ms.sc, ms.hd
SINGLE = [(x, 0.0) for x in (0.4, 0.6, 0.8, 1.0, 1.5)]
HALF = [(a, b) for a in (0.5, 0.7, 1.0) for b in (2.0, 3.0)]
SL_MULT = (1.0, 1.5, 2.5)
RISK = 0.015


@njit(cache=True)
def walk2(entry_i, d, risk, tp1, tp2, hold, op, hi, lo, cl):
    """tp2 == 0: everything out at tp1 (in R). Otherwise half at tp1, stop to the entry, the rest at tp2."""
    n, m = len(entry_i), len(op)
    r, ex = np.full(n, np.nan), np.zeros(n, np.int64)
    busy = -1
    for k in range(n):
        i = entry_i[k]
        if i <= busy or i >= m - 1:
            continue
        e, q, dk = op[i], risk[k], d[k]
        end = min(i + hold, m - 1)
        stop, half, out, j = -1.0, False, np.nan, i
        while j <= end:
            worst = (lo[j] - e) / q if dk == 1 else (e - hi[j]) / q
            best = (hi[j] - e) / q if dk == 1 else (e - lo[j]) / q
            if worst <= stop:
                out = 0.5 * tp1 + 0.5 * stop if half else -1.0
                break
            if not half and best >= tp1:
                if tp2 == 0.0:
                    out = tp1
                    break
                half, stop = True, 0.0
            elif half and best >= tp2:
                out = 0.5 * tp1 + 0.5 * tp2
                break
            j += 1
        if np.isnan(out):
            j = end
            x = (cl[end] - e) * dk / q
            out = 0.5 * tp1 + 0.5 * x if half else x
        r[k], ex[k], busy = out, j, j
    return r, ex


def simulate(sg, m1, tf, delay, cost, ex_):
    t, d, risk = sg
    i = np.searchsorted(m1["t"], t + delay * 60_000_000_000)
    ok = i < len(m1["t"]) - 1
    i, d, risk, t = i[ok], d[ok], risk[ok], t[ok]
    c = m1["open"][i] * cost
    ok = (m1["t"][i] - t <= 15 * 60_000_000_000) & (risk > 0) & (c / np.where(risk > 0, risk, 1) <= ms.MAX_COST_R)
    i, d, risk, c = i[ok], d[ok], risk[ok], c[ok]
    r, x = walk2(i, d, risk, ex_[0], ex_[1], ms.HOLD_BARS * tf, m1["open"], m1["high"], m1["low"], m1["close"])
    k = ~np.isnan(r)
    return {"t": m1["t"][i][k], "x": m1["t"][x[k]], "gross": r[k], "net": (r - c / risk)[k]}


def walk_forward(books, end):
    out = []
    for q in ms.quarter_edges(end):
        a, b, z = (q - pd.DateOffset(months=12)).value, q.value, (q + pd.DateOffset(months=3)).value
        best, bs = None, 1.0
        for key, v in books.items():
            x = v["net"][(v["t"] >= a) & (v["x"] < b)]
            if len(x) < 60 or (x > 0).mean() < 0.6 or x.mean() < 0.03:
                continue
            t = x.mean() / (x.std() + 1e-12) * len(x) ** 0.5
            if t > bs:
                best, bs = key, t
        if best:
            v = books[best]
            m = (v["t"] >= b) & (v["t"] < z)
            out += [{"t": int(t), "x": int(x), "g": float(g), "r": float(r), "k": "/".join(map(str, best))} for t, x, g, r in zip(v["t"][m], v["x"][m], v["gross"][m], v["net"][m])]
    return out


def study(sym):
    from aurivex.quant.features import build
    from aurivex.strategies import FUNCS, SCOPE, candidates
    t0 = time.time()
    m = hd.load(ms.SRC.get(sym, sym))
    m.index = m.index.as_unit("ns")
    sp, where = ms.spreads()
    cost = sp[sym] * (1 + ms.SLIP)
    m1 = {k: m[k].to_numpy(float) for k in ("open", "high", "low", "close")}
    m1["t"] = m.index.asi8
    split = ms.SPLIT.value
    day = m["close"].resample("1D").last().dropna()
    trend = np.sign(day - day.rolling(50).mean()).shift(1)          # known before the day starts
    rows, books, sigs = [], {}, {}
    for tf, htf, hn in ((5, 15, "15m"), (15, 60, "1h"), (30, 60, "1h"), (60, 240, "4h")):
        a, b = sc.rs(m, f"{tf}min"), sc.rs(m, f"{htf}min")
        a["volume"], b["volume"] = 0.0, 0.0
        f = build(a, b, hn)
        for name in FUNCS:
            if name in SCOPE:
                continue
            for sl in SL_MULT:
                c = candidates(name, f, {"r_target": 3.0, "sl_mult": sl})
                c = c[~c.index.duplicated()]
                if len(c) < 100:
                    continue
                d = c["direction"].to_numpy(np.int64)
                tr = trend.reindex(c.index, method="ffill").fillna(0).to_numpy()
                hr = c.index.hour
                for hrs, hm in (("all", np.ones(len(c), bool)), ("london+ny", (hr >= 7) & (hr < 20))):
                    for w, wm in (("any", np.ones(len(c), bool)), ("daily trend", tr == d)):
                        k = hm & wm
                        sg = (c.index.as_unit("ns").asi8[k] + tf * 60_000_000_000, d[k], c["risk"].to_numpy(float)[k])
                        for ex_ in SINGLE + HALF:
                            key = (tf, name, sl, hrs, w, *ex_)
                            v = books[key] = simulate(sg, m1, tf, 1, cost, ex_)
                            sigs[key] = sg
                            dv = v["t"] < split
                            rows.append({"key": key, "dev": ms.st(v["net"][dv], v["gross"][dv]), "hold": ms.st(v["net"][~dv], v["gross"][~dv])})
        print(sym, f"M{tf} {len(rows)} configs {time.time() - t0:.0f}s", flush=True)
    picked = [r for r in rows if r["dev"].get("n", 0) >= 200 and r["dev"]["wr"] >= 60 and r["dev"]["exp"] >= 0.05 and r["dev"]["pf"] >= 1.1 and r["dev"]["t"] >= 2]
    picked.sort(key=lambda r: -r["dev"]["t"])
    rng = np.random.default_rng(5)
    for r in picked[:80]:
        key = r["key"]
        sg, tf, ex_ = sigs[key], key[0], (key[5], key[6])
        hold = lambda v: ms.st(v["net"][v["t"] >= split])
        r["late"], r["cost15"] = hold(simulate(sg, m1, tf, 5, cost, ex_)), hold(simulate(sg, m1, tf, 1, cost * 1.5, ex_))
        at = np.searchsorted(m1["t"], sg[0]).clip(0, len(m1["t"]) - 1)
        beat = 0
        for _ in range(100):
            j = (at + int(rng.integers(3 * 1440, len(m1["t"]) - 3 * 1440))) % (len(m1["t"]) - 2)
            o = np.argsort(j)
            v = simulate((m1["t"][j][o], sg[1][o], (sg[2] / m1["open"][at] * m1["open"][j])[o]), m1, tf, 1, cost, ex_)
            beat += len(v["net"]) > 0 and v["net"].mean() >= r["dev"]["exp"]
        r["p"] = round((beat + 1) / 101, 3)
        h = r["hold"]
        r["passed"] = bool(h.get("n", 0) >= 80 and h["wr"] >= 60 and h["exp"] >= 0.03 and h["pf"] >= 1.08 and r["p"] <= 0.05 and r["late"].get("exp", -1) > 0 and r["cost15"].get("exp", -1) > 0)
    return {"sym": sym, "spread": sp[sym], "src": where[sym], "from": str(m.index[0])[:10], "to": str(m.index[-1])[:10], "rows": rows, "picked": picked[:80], "blind": walk_forward(books, m.index[-1])}


def name(k):
    ex_ = f"target {k[5]}R" if not k[6] else f"half at {k[5]}R, stop to entry, rest {k[6]}R"
    return f"M{k[0]} {k[1]} · stop x{k[2]} · {k[3]} · {k[4]} · {ex_}"


def md(d):
    R = [r for r in d["rows"] if r["dev"].get("n", 0) >= 100 and r["hold"].get("n", 0) >= 40]
    hi = [r for r in R if r["dev"]["wr"] >= 60 and r["hold"]["wr"] >= 60]
    both = [r for r in hi if r["dev"]["exp"] > 0 and r["hold"]["exp"] > 0]
    L = [f"## {d['sym']}", "", f"Data {d['from']} to {d['to']}, spread {d['spread'] * 100:.4f}% ({d['src']}).", "",
         f"- configs tested: {len(d['rows'])}, with enough trades: {len(R)}", f"- win rate >= 60% in both periods: {len(hi)}",
         f"- of those, profitable after costs in both periods: {len(both)}", f"- chosen on dev by the full gate: {len(d['picked'])} · passed everything: {sum(r['passed'] for r in d['picked'])}", ""]
    L += ["### Win rate against money, by exit (median of configs, later period, after costs)", "", "| exit | configs | win % | exp before costs | exp after costs |", "|---|---|---|---|---|"]
    for e in SINGLE + HALF:
        x = [r["hold"] for r in R if tuple(r["key"][5:]) == e]
        if x:
            L.append(f"| {name((0, '', 0, '', '', *e)).split(' · ')[-1]} | {len(x)} | {np.median([h['wr'] for h in x]):.0f} | {np.median([h['gross'] for h in x]):+.3f} | {np.median([h['exp'] for h in x]):+.3f} |")
    L += ["", "### Chosen on dev", "", "| rule | dev n | win % | exp | t | later n | win % | exp | PF | 5 min late | cost x1.5 | random p | passed |", "|---|" + "---|" * 12]
    for r in sorted(d["picked"], key=lambda r: (-r["passed"], -r["hold"].get("exp", -9)))[:40]:
        v, h = r["dev"], r["hold"]
        L.append(f"| {name(r['key'])} | {v['n']} | {v['wr']} | {v['exp']:+.3f} | {v['t']} | {h.get('n', 0)} | {h.get('wr', '')} | {h.get('exp', 0):+.3f} | {h.get('pf', '')} | {r['late'].get('exp', 0):+.3f} | {r['cost15'].get('exp', 0):+.3f} | {r['p']} | {'YES' if r['passed'] else 'no'} |")
    both.sort(key=lambda r: -min(r["dev"]["exp"], r["hold"]["exp"]))
    L += ["", "### Closest: >= 60% wins and positive in both periods (ranked with both visible, so NOT proof)", "", "| rule | dev n | win % | exp | t | later n | win % | exp | PF |", "|---|" + "---|" * 8]
    L += [f"| {name(r['key'])} | {r['dev']['n']} | {r['dev']['wr']} | {r['dev']['exp']:+.3f} | {r['dev']['t']} | {r['hold']['n']} | {r['hold']['wr']} | {r['hold']['exp']:+.3f} | {r['hold']['pf']} |" for r in both[:25]]
    days = max(1, (pd.Timestamp(d["to"], tz="UTC") - ms.WF_START).days)
    b = ms.book_stats(d["blind"], days)
    L += ["", "### Blind quarter-by-quarter test (2024 to now)", ""]
    if b["n"]:
        pnl = pd.Series([x["r"] for x in d["blind"]], index=pd.to_datetime([x["x"] for x in d["blind"]])).resample("1D").sum().reindex(pd.bdate_range(ms.WF_START.tz_localize(None), d["to"]), fill_value=0) * RISK * 100
        L += [f"- {b['n']} trades, {b['per_day']} a day, win rate {b['wr']}%, {b['gross']:+.3f}R before and {b['exp']:+.3f}R after costs, PF {b['pf']}, total {b['total_r']:+.1f}R, max drawdown {b['max_dd_r']}R, months up {b['months_up']}",
              f"- at {RISK:.1%} risk per trade: average {pnl.mean():+.3f}% of the account per working day; days with +2% or more: {(pnl >= 2).mean():.1%}; losing days: {(pnl < 0).mean():.1%}; worst day {pnl.min():.1f}%"]
    else:
        L.append("- no quarter had a rule with >= 60% wins and a profit over the 12 months before it")
    return L + [""], b


if __name__ == "__main__":
    L, js = ["# Gold scalping with a 60-80% win rate", "", f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. Method and gate: top of research/gold_highwr_study.py.", ""], {}
    for s in sys.argv[1:]:
        d = study(s)
        x, b = md(d)
        L += x
        js[s] = {"picked": d["picked"], "blind": b, "tested": len(d["rows"])}
        out = ms.ROOT / "research" / "results"
        (out / "GOLD_HIGHWR.md").write_text("\n".join(L) + "\n")
        json.dump(js, open(out / "gold_highwr.json", "w"), default=float, indent=1)
    print("\n".join(L))
