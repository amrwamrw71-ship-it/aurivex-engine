"""Market selection + scalping study (owner's spec 2026-12-23, sections 3, 4, 7).

Question: gold only (A), gold + forex (B) or crypto only (C), and is there a scalping rule on M1/M3/M5/M15 that earns
money AFTER this broker's own costs?

Two rule sets go through the same simulator:
  new  = 8 dedicated scalping rules x {any regime, matching regime} x {all hours, liquid hours} x 5 exits
  old  = the 10 strategies the live robot uses on 5m/15m, with its own 3R-4R targets and 48-bar limit
Honesty:
  - 1-minute path; stop and target in the same minute = LOSS
  - entry at the OPEN `delay` minutes after the signal candle closed (default 1), never at the signal close
  - cost = the median spread measured at the owner's broker (state/broker-costs.json; table below if not sampled yet)
    + 25% of it as slippage; trades whose cost exceeds 0.25R are refused, as the live robot does
  - one open trade per rule and market; DEV < 2025-07-01 chooses, HOLDOUT from 2025-07-01 judges
  - walk-forward: every quarter each market picks its best rule on the trailing 12 months and trades it blind for the
    next quarter; portfolios A/B/C are built from those blind trades only
Run: python research/market_study.py SYMBOL   -> research/results/ms/SYMBOL.json (+ blind trades)
     python research/market_study.py report   -> research/results/MARKET_STUDY.md
"""
from __future__ import annotations

import json
import sys
import time
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
import scalp60_study as sc  # noqa: E402
import ts_study as hd  # noqa: E402
from aurivex.scalprules import RULES, allowed, direction, feats  # noqa: E402  (the same code the scalper runs)

OUT = ROOT / "research" / "results" / "ms"
SPLIT = pd.Timestamp("2025-07-01", tz="UTC")
WF_START = pd.Timestamp("2024-01-01", tz="UTC")
GROUPS = {"A gold": ["XAUUSD"], "B gold+forex": ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "GBPJPY"],
          "C crypto": ["BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD"], "(ref) US indices": ["NAS100", "US500"]}
SRC = {"BTCUSD": "BTCUSDT", "ETHUSD": "ETHUSDT", "SOLUSD": "SOLUSDT", "XRPUSD": "XRPUSDT", "NAS100": "NSXUSD", "US500": "SPXUSD"}
# spread as a fraction of price, used only when the broker file has no sample for the market
FALLBACK = {"XAUUSD": 0.0001, "EURUSD": 0.00011, "GBPUSD": 0.00013, "USDJPY": 0.00011, "AUDUSD": 0.0002, "USDCAD": 0.00013,
            "GBPJPY": 0.00016, "BTCUSD": 0.0006, "ETHUSD": 0.0008, "SOLUSD": 0.0012, "XRPUSD": 0.0015, "NAS100": 0.00007, "US500": 0.0001}
SLIP, MAX_COST_R = 0.25, 0.25
EXITS = [(1.0, 1.0), (1.5, 1.0), (2.0, 1.0), (3.0, 1.5), (1.0, 1.5)]
HOLD_BARS = 48


def spreads() -> tuple[dict, dict]:
    out, src = dict(FALLBACK), {k: "assumed" for k in FALLBACK}
    try:
        subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "main"], cwd=ROOT, check=True)      # not the raw URL: its cache is minutes old
        raw = subprocess.check_output(["git", "show", "FETCH_HEAD:state/broker-costs.json"], cwd=ROOT)
        for k, v in json.loads(raw).items():
            if k in out and v.get("samples"):
                out[k] = float(np.median([x[1] for x in v["samples"]]))
                src[k] = f"broker ({len(v['samples'])} samples)"
    except Exception as e:
        print("broker costs unavailable:", type(e).__name__)
    return out, src


@njit(cache=True)
def walk(entry_i, d, risk, tgt, hold, op, hi, lo, cl, busy_in):
    """Sequential trades on the 1-minute path. Returns gross move / risk (nan = skipped, a trade was open) and exit index."""
    n, m = len(entry_i), len(op)
    r = np.full(n, np.nan)
    ex = np.zeros(n, np.int64)
    busy = busy_in
    for k in range(n):
        i = entry_i[k]
        if i <= busy or i >= m - 1:
            continue
        e = op[i]
        s, t = e - d[k] * risk[k], e + d[k] * tgt[k]
        end = min(i + hold, m - 1)
        out, j = np.nan, i
        while j <= end:
            if (d[k] == 1 and lo[j] <= s) or (d[k] == -1 and hi[j] >= s):
                out = -1.0
                break
            if (d[k] == 1 and hi[j] >= t) or (d[k] == -1 and lo[j] <= t):
                out = tgt[k] / risk[k]
                break
            j += 1
        if np.isnan(out):
            j = end
            out = (cl[end] - e) * d[k] / risk[k]
        r[k], ex[k], busy = out, j, j
    return r, ex


def st(net, gross=None) -> dict:
    n = len(net)
    if n == 0:
        return {"n": 0}
    w, lo = net[net > 0].sum(), -net[net < 0].sum()
    sd = net.std(ddof=1) if n > 1 else 0
    out = {"n": n, "wr": round(float((net > 0).mean()) * 100, 1), "exp": round(float(net.mean()), 3), "pf": round(float(w / lo), 2) if lo > 0 else 99.0,
           "t": round(float(net.mean() / sd * n ** 0.5), 2) if sd > 0 else 0.0}
    if gross is not None:
        out["gross"] = round(float(gross.mean()), 3)
    return out


def simulate(sigs, m1, tf, delay, cost):
    """sigs: (close_time ns[], direction[], risk[], target_distance[]) -> frame of taken trades."""
    t, d, risk, tg = sigs
    i = np.searchsorted(m1["t"], t + (delay - 0) * 60_000_000_000)
    ok = i < len(m1["t"]) - 1
    i, d, risk, tg, t = i[ok], d[ok], risk[ok], tg[ok], t[ok]
    late = m1["t"][i] - t > 15 * 60_000_000_000          # data gap or weekend: no entry
    c = m1["open"][i] * cost
    ok = ~late & (risk > 0) & (c / np.where(risk > 0, risk, 1) <= MAX_COST_R)
    i, d, risk, tg, c = i[ok], d[ok], risk[ok], tg[ok], c[ok]
    r, ex = walk(i, d, risk, tg, HOLD_BARS * tf, m1["open"], m1["high"], m1["low"], m1["close"], -1)
    k = ~np.isnan(r)
    return {"t": m1["t"][i][k], "x": m1["t"][ex[k]], "gross": r[k], "net": (r - c / risk)[k], "refused": int((~ok).sum())}


def quarter_edges(end):
    q, out = WF_START, []
    while q < end:
        out.append(q)
        q = q + pd.DateOffset(months=3)
    return out


def walk_forward(books: dict, end) -> list[dict]:
    blind = []
    for q in quarter_edges(end):
        a, b, z = (q - pd.DateOffset(months=12)).value, q.value, (q + pd.DateOffset(months=3)).value
        best, bs = None, 0.0
        for key, b_ in books.items():
            m = (b_["t"] >= a) & (b_["x"] < b)
            n = int(m.sum())
            if n < 100:
                continue
            x = b_["net"][m]
            t = x.mean() / (x.std() + 1e-12) * n ** 0.5
            if x.mean() >= 0.03 and t > max(bs, 1.0):
                best, bs = key, t
        if best:
            m = (books[best]["t"] >= b) & (books[best]["t"] < z)
            for t, x, g, r in zip(books[best]["t"][m], books[best]["x"][m], books[best]["gross"][m], books[best]["net"][m]):
                blind.append({"t": int(t), "x": int(x), "g": round(float(g), 4), "r": round(float(r), 4), "k": "/".join(map(str, best))})
    return blind


def one(sym):
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    src = SRC.get(sym, sym)
    m = sc.load_binance(src) if src.endswith("USDT") else hd.load(src)
    m.index = m.index.as_unit("ns")
    print(sym, len(m), "minutes", m.index[0], m.index[-1], f"{time.time() - t0:.0f}s", flush=True)
    sp, where = spreads()
    cost = sp[sym] * (1 + SLIP)
    m1 = {k: m[k].to_numpy(float) for k in ("open", "high", "low", "close")}
    m1["t"] = m.index.asi8
    split = SPLIT.value
    rows, books = [], {"new": {}, "old": {}}
    sig_store = {}
    for tf in (1, 3, 5, 15):
        f = feats(sc.rs(m, f"{tf}min"))
        close_t = f.index.as_unit("ns").asi8 + tf * 60_000_000_000
        atr = f["atr"].to_numpy()
        for name in RULES:
            s = direction(f, name).to_numpy()
            for reg in ("any", "matched"):
                for hrs in ("all", "liquid"):
                    pick = np.flatnonzero((s != 0) & allowed(f, name, reg, hrs, tf))
                    for tp, sl in EXITS:
                        key = (tf, name, reg, hrs, tp, sl)
                        sg = (close_t[pick], s[pick].astype(np.int64), sl * atr[pick], tp * atr[pick])
                        b = simulate(sg, m1, tf, 1, cost)
                        books["new"][key] = b
                        sig_store[("new", key)] = sg
                        dv = b["t"] < split
                        rows.append({"set": "new", "key": list(key), "dev": st(b["net"][dv], b["gross"][dv]), "hold": st(b["net"][~dv], b["gross"][~dv]), "refused": b["refused"]})
        print(f"  new M{tf} {time.time() - t0:.0f}s", flush=True)
    from aurivex.quant.features import build
    from aurivex.strategies import FUNCS, PARAM_GRID, SCOPE, candidates
    for tf, htf, hn in ((5, 15, "15m"), (15, 60, "1h")):
        lo_, hi_ = sc.rs(m, f"{tf}min"), sc.rs(m, f"{htf}min")
        lo_["volume"], hi_["volume"] = 0.0, 0.0
        f = build(lo_, hi_, hn)
        for name in FUNCS:
            if name in SCOPE:
                continue
            for p in PARAM_GRID:
                c = candidates(name, f, p)
                c = c[~c.index.duplicated()]
                key = (tf, name, p["r_target"], p["sl_mult"])
                sg = (c.index.as_unit("ns").asi8 + tf * 60_000_000_000, c["direction"].to_numpy(np.int64), c["risk"].to_numpy(float), (c["target"] - c["entry"]).abs().to_numpy(float))
                b = simulate(sg, m1, tf, 1, cost)
                books["old"][key] = b
                sig_store[("old", key)] = sg
                dv = b["t"] < split
                rows.append({"set": "old", "key": list(key), "dev": st(b["net"][dv], b["gross"][dv]), "hold": st(b["net"][~dv], b["gross"][~dv]), "refused": b["refused"]})
        print(f"  old M{tf} {time.time() - t0:.0f}s", flush=True)

    end = m.index[-1]
    blind = {k: walk_forward(v, end) for k, v in books.items()}
    picked = [r for r in rows if r["dev"].get("n", 0) >= 200 and r["dev"]["exp"] >= 0.05 and r["dev"]["pf"] >= 1.1 and r["dev"]["t"] >= 2]
    rng = np.random.default_rng(5)
    for r in picked:
        key = tuple(r["key"])
        sg, tf = sig_store[(r["set"], key)], key[0]
        hold = lambda b: st(b["net"][b["t"] >= split])
        r["stress"] = {"delay5": hold(simulate(sg, m1, tf, 5, cost)), "cost_x1.5": hold(simulate(sg, m1, tf, 1, cost * 1.5))}
        real, beat = r["dev"]["exp"], 0
        for _ in range(100):                                     # same number, sides and sizes at random times of the same data
            sh = int(rng.integers(3 * 1440, len(m1["t"]) - 3 * 1440))
            j = (np.searchsorted(m1["t"], sg[0]) + sh) % (len(m1["t"]) - 2)
            o = np.argsort(j)
            b = simulate((m1["t"][j][o], sg[1][o], (sg[2] / m1["open"][np.searchsorted(m1["t"], sg[0]).clip(0, len(m1["t"]) - 1)] * m1["open"][j])[o],
                          (sg[3] / m1["open"][np.searchsorted(m1["t"], sg[0]).clip(0, len(m1["t"]) - 1)] * m1["open"][j])[o]), m1, tf, 1, cost)
            beat += b["net"].mean() >= real if len(b["net"]) else 0
        r["random_p"] = round((beat + 1) / 101, 3)
        h = r["hold"]
        r["passed"] = bool(h.get("n", 0) >= 80 and h["exp"] >= 0.03 and h["pf"] >= 1.08 and r["random_p"] <= 0.05 and r["stress"]["cost_x1.5"].get("exp", -1) > 0
                           and r["stress"]["delay5"].get("exp", -1) > 0)
    d15 = m["close"].resample("1D").last().dropna().pct_change().dropna()
    atr_pct = {}
    for tf in (1, 3, 5, 15):
        x = sc.rs(m, f"{tf}min")
        atr_pct[tf] = float(((x["high"] - x["low"]) / x["close"]).tail(60 * 24 * 60 // tf).mean())
    json.dump({"sym": sym, "cost_source": where[sym], "spread": sp[sym], "from": str(m.index[0]), "to": str(end), "tested": len(rows), "rows": rows, "picked": picked,
               "blind": blind, "candle_range_pct": atr_pct, "daily": {str(k.date()): round(float(v), 5) for k, v in d15.tail(700).items()}},
              open(OUT / f"{sym}.json", "w"), default=float)
    print(sym, "tested", len(rows), "picked on dev", len(picked), "passed", sum(r.get("passed", False) for r in picked), f"{time.time() - t0:.0f}s", flush=True)


def book_stats(tr: list[dict], days: float) -> dict:
    if not tr:
        return {"n": 0}
    tr = sorted(tr, key=lambda x: x["x"])
    r, g = np.array([x["r"] for x in tr]), np.array([x["g"] for x in tr])
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
    day = pd.Series(r, index=pd.to_datetime([x["x"] for x in tr])).resample("1D").sum()
    mon = day.resample("ME").sum()
    streak = best = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)
    wk = day.resample("W").sum().to_numpy()
    rng = np.random.default_rng(1)
    sims = np.cumsum(rng.choice(wk, (4000, 52)), axis=1) * 0.5       # % of equity at 0.5% risk per trade, one year
    peak = np.maximum.accumulate(np.c_[np.zeros(4000), sims], axis=1)[:, 1:]
    worst = (peak - sims).max(1)
    return {**st(r, g), "per_day": round(len(r) / days, 2), "total_r": round(float(eq[-1]), 1), "max_dd_r": round(dd, 1), "sharpe": round(float(day.mean() / (day.std() + 1e-12) * 252 ** 0.5), 2),
            "months_up": f"{int((mon > 0).sum())}/{len(mon)}", "loss_streak": best, "mc_year_median_pct": round(float(np.median(sims[:, -1])), 1),
            "mc_p_losing_year": round(float((sims[:, -1] < 0).mean()), 2), "mc_dd95_pct": round(float(np.quantile(worst, 0.95)), 1)}


def report():
    data = {p.stem: json.load(open(p)) for p in sorted(OUT.glob("*.json"))}
    L = ["# Market selection and scalping study", "", f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}. Rules, costs and honesty checks: top of research/market_study.py.", "",
         "## Costs against candle size", "", "| market | spread % | source | M1 range % | M5 range % | M15 range % | round-trip cost as share of an M5 candle |", "|---|---|---|---|---|---|---|"]
    for s, d in data.items():
        a = {int(k): v for k, v in d["candle_range_pct"].items()}
        L.append(f"| {s} | {d['spread'] * 100:.4f} | {d['cost_source']} | {a[1] * 100:.3f} | {a[5] * 100:.3f} | {a[15] * 100:.3f} | {d['spread'] * (1 + SLIP) / a[5]:.0%} |")
    L += ["", "Spreads are the median of the samples counted above, few per market so far, all taken on the morning of 2026-12-23 UTC. News and the daily rollover are wider, so real costs are not lower than these."]
    L += ["", "## Every rule tested, by timeframe (all markets of the group)", "", "| set | group | TF | configs | profitable before costs (holdout) | profitable after costs (dev AND holdout) | median exp before costs | median exp after costs |", "|---|---|---|---|---|---|---|---|"]
    for kind in ("new", "old"):
        for g, syms in GROUPS.items():
            for tf in (1, 3, 5, 15):
                rr = [r for s in syms if s in data for r in data[s]["rows"] if r["set"] == kind and r["key"][0] == tf and r["dev"].get("n", 0) >= 100 and r["hold"].get("n", 0) >= 40]
                if rr:
                    L.append(f"| {kind} | {g} | M{tf} | {len(rr)} | {sum(r['hold']['gross'] > 0 for r in rr)} | {sum(r['dev']['exp'] > 0 and r['hold']['exp'] > 0 for r in rr)} | "
                             f"{np.median([r['hold']['gross'] for r in rr]):+.3f} | {np.median([r['hold']['exp'] for r in rr]):+.3f} |")
    L += ["", "## Portfolios from blind walk-forward trades only (2024 to now)", "", "| set | group | trades | per day | win % | exp before | exp after | PF | total R | max DD R | Sharpe | months up | worst losing run | losing-year chance | 95% DD at 0.5% risk |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    port = {}
    for kind in ("new", "old"):
        for g, syms in GROUPS.items():
            tr = [x for s in syms if s in data for x in data[s]["blind"][kind]]
            end = max(pd.Timestamp(data[s]["to"]) for s in syms if s in data) if any(s in data for s in syms) else WF_START
            p = port[f"{kind} {g}"] = book_stats(tr, max(1, (end - WF_START).days))
            if p["n"]:
                L.append(f"| {kind} | {g} | {p['n']} | {p['per_day']} | {p['wr']} | {p['gross']:+.3f} | {p['exp']:+.3f} | {p['pf']} | {p['total_r']} | {p['max_dd_r']} | {p['sharpe']} | {p['months_up']} | {p['loss_streak']} | {p['mc_p_losing_year']:.0%} | {p['mc_dd95_pct']}% |")
            else:
                L.append(f"| {kind} | {g} | 0 | | | | | | | | | | | | |")
    L += ["", "## Same, per market", "", "| set | market | trades | win % | exp before | exp after | PF | total R | max DD R |", "|---|---|---|---|---|---|---|---|---|"]
    for kind in ("new", "old"):
        for s, d in data.items():
            p = book_stats(d["blind"][kind], 1)
            if p["n"]:
                L.append(f"| {kind} | {s} | {p['n']} | {p['wr']} | {p['gross']:+.3f} | {p['exp']:+.3f} | {p['pf']} | {p['total_r']} | {p['max_dd_r']} |")
    pk = [dict(r, sym=s) for s, d in data.items() for r in d["picked"]]
    tested = sum(d["tested"] for d in data.values())
    L += ["", f"## Chosen on dev: {len(pk)} of {tested} configs; passed every check: {sum(r['passed'] for r in pk)}", "", f"(With {tested} tries, about {tested * 0.023:.0f} would reach t >= 2 by luck alone if the rules had no edge and no costs.)", "",
          "| market | set | rule | dev n | dev exp | dev t | hold n | hold win % | hold exp | hold PF | exp, 5 min late | exp, cost x1.5 | random p | passed |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(pk, key=lambda r: (-r["passed"], -r["hold"].get("exp", -9)))[:60]:
        h = r["hold"]
        L.append(f"| {r['sym']} | {r['set']} | {' '.join(map(str, r['key']))} | {r['dev']['n']} | {r['dev']['exp']:+.3f} | {r['dev']['t']} | {h.get('n', 0)} | {h.get('wr', '')} | {h.get('exp', 0):+.3f} | {h.get('pf', '')} | "
                 f"{r['stress']['delay5'].get('exp', 0):+.3f} | {r['stress']['cost_x1.5'].get('exp', 0):+.3f} | {r['random_p']} | {'YES' if r['passed'] else 'no'} |")
    near = [dict(r, sym=s) for s, d in data.items() for r in d["rows"] if r["dev"].get("n", 0) >= 100 and r["hold"].get("n", 0) >= 40 and min(r["dev"]["exp"], r["hold"]["exp"]) > 0]
    near.sort(key=lambda r: -min(r["dev"]["exp"], r["hold"]["exp"]))
    L += ["", f"## Closest to passing: {len(near)} configs positive after costs in both periods, none strong enough", "",
          "Ranked with both periods visible, so this list is NOT proof of an edge. It only says what is worth watching without orders.", "",
          "| market | set | rule | dev n | dev exp | dev PF | dev t | hold n | hold win % | hold exp | hold PF |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {r['sym']} | {r['set']} | {' '.join(map(str, r['key']))} | {r['dev']['n']} | {r['dev']['exp']:+.3f} | {r['dev']['pf']} | {r['dev']['t']} | {r['hold']['n']} | {r['hold']['wr']} | {r['hold']['exp']:+.3f} | {r['hold']['pf']} |"
          for r in near[:90]]
    dd = pd.DataFrame({s: pd.Series(d["daily"]) for s, d in data.items()})
    L += ["", "## Daily correlation (last ~2 years)", "", "| | " + " | ".join(dd.columns) + " |", "|---|" + "---|" * len(dd.columns)]
    cor = dd.corr()
    L += [f"| {s} | " + " | ".join(f"{cor.loc[s, c]:.2f}" for c in dd.columns) + " |" for s in dd.columns]
    (ROOT / "research" / "results" / "MARKET_STUDY.md").write_text("\n".join(L) + "\n")
    json.dump({"portfolios": port, "tested": tested, "picked": pk, "closest": near[:90]}, open(ROOT / "research" / "results" / "market_study.json", "w"), default=float, indent=1)
    print("\n".join(L))


if __name__ == "__main__":
    report() if sys.argv[1] == "report" else one(sys.argv[1])
