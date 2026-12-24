"""Does passing the lab predict anything? At several past moments T the lab's own gate is applied to the data known at T, and
the trades of the next stretch (never seen by the gate) are recorded, for the pairs that passed and for those that did not.
Two exits: the test's (stop/target/48 bars) and the live one (stop to entry at 2R, then lock n-1 R at nR)."""
import csv, gzip, os, sys, time
import numpy as np, pandas as pd
from aurivex import brokerscan, config, engine, strategies
from aurivex.quant import backtest as bt
from aurivex.quant.metrics import summarize

tf, shard, shards = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
TS, STEP = [0.45, 0.55, 0.65, 0.75, 0.85], 0.10
if tf == "1d": TS, STEP = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9], 0.10


def live_r(f, t, i, cost, risk):
    hi, lo, cl = f
    d, e, s, tg = t.direction, t.entry, t.stop, t.target
    lock = -1.0
    end = min(i + 48, len(cl) - 1)
    for j in range(i + 1, end + 1):
        worst, best = ((lo[j] if d == 1 else hi[j]) - e) * d / risk, ((hi[j] if d == 1 else lo[j]) - e) * d / risk
        if worst <= lock: return lock - cost
        if best >= abs(tg - e) / risk: return abs(tg - e) / risk - cost
        n = int(best)
        if n >= 3: lock = max(lock, n - 1.0)
        elif best >= 2: lock = max(lock, 0.0)
    return (cl[end] - e) * d / risk - cost


rows = []
insts = [i for i in config.INSTRUMENTS if tf in config.timeframes_for(i.symbol, [tf]) or tf in ("5m", "15m")]
for n_i, inst in enumerate(sorted(insts, key=lambda i: i.symbol)):
    if n_i % shards != shard: continue
    try:
        f = engine.features(inst.symbol, tf, max_age=3600)
    except Exception as e:
        print(inst.symbol, tf, type(e).__name__); continue
    if len(f) < 1000: print(inst.symbol, "short", len(f)); continue
    sp = brokerscan.real_spread(inst); arr = (f["high"].to_numpy(), f["low"].to_numpy(), f["close"].to_numpy()); pos = {t: i for i, t in enumerate(f.index)}
    for key in strategies.FUNCS:
        if not strategies.allowed(key, inst.asset_class, tf): continue
        tr = {k: bt.simulate(f, strategies.candidates(key, f, p), sp) for k, p in enumerate(strategies.PARAM_GRID)}
        for frac in TS:
            T = int(len(f) * frac); t0 = f.index[T - 1]; t1 = f.index[min(len(f) - 1, int(len(f) * (frac + STEP)))]
            known = {k: [t for t in v if t.exit_time <= t0] for k, v in tr.items()}
            edges = np.linspace(0, T, 7, dtype=int); oos = []
            for a, b in zip(edges[1:-1], edges[2:]):
                k = bt._select(known, f.index[a], "precision")
                if k is not None: oos += [t for t in known[k] if f.index[a] <= t.entry_time <= f.index[b - 1]]
            fin = bt._select(known, t0 + pd.Timedelta(seconds=1), "precision")
            st = summarize([t.r for t in oos]); ok = bt.gate_check(st)["passed"] and fin is not None
            use = fin if fin is not None else 0
            for t in tr[use]:
                if t0 < t.entry_time <= t1:
                    risk = abs(t.entry - t.stop)
                    rows.append([inst.symbol, inst.asset_class, tf, key, frac, int(ok), int(fin is not None), bt.grade(st) if ok else "X", st["n"], round(st["expectancy"], 3), round(min(st["profit_factor"], 99), 2),
                                 round(st["p_value"], 4), round(st["win_rate"], 3), t.entry_time.isoformat(), t.direction, round(t.r, 3), round(live_r(arr, t, pos[t.entry_time], sp * 1.1 / risk, risk), 3), round(sp * 1.1 / risk, 3)])
    print(inst.symbol, tf, len(f), len(rows), round(time.process_time()), flush=True)
os.makedirs("out", exist_ok=True)
with gzip.open(f"out/meta_{tf}_{shard}.csv.gz", "wt", newline="") as fh:
    w = csv.writer(fh); w.writerow("symbol cls tf strat T passed selectable grade n exp pf p wr time dir r live_r cost".split()); w.writerows(rows)
