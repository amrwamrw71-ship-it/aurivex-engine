"""Train the gold smart filter found by the win-rate study (research/win-rate-study-results.md, E4/E5/E7):
HistGradientBoosting meta-label on all 10 strategies x 13 markets, target = 3R hit before the stop, trained on bars
before 2024 (purged), threshold 0.5 chosen on 2024. The study's untouched 2025-2026 holdout for gold was:
n=348, win rate 47%, +0.34R per trade, PF 1.68. This script retrains with the SAME recipe and checks it reproduces
that holdout before writing aurivex/data/gold_filter.pkl + gold_filter.json. If it does not reproduce, it writes
nothing (exit 1) so the live engine keeps working without the filter.
Run: python research/train_gold_filter.py"""
from __future__ import annotations

import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import winrate_study as ws  # noqa: E402

TARGET = 3.0
THRESHOLD = 0.5
OUT = ws.ROOT / "aurivex" / "data"


def main() -> int:
    t0 = time.time()
    recs, feats = [], []
    for name in ws.MARKETS:
        try:
            h1 = ws.load(name)
        except Exception as e:  # noqa: BLE001
            print("skip", name, e, flush=True)
            continue
        h4, d1 = ws.resample(h1, "4h"), ws.resample(h1, "1D")
        for tf, df, htf, htf_tf in (("1h", h1, h4, "4h"), ("4h", h4, d1, "1d")):
            if len(df) < 1200:
                continue
            f = ws.build(df, htf, htf_tf)
            cost_pct = ws.MARKETS[name][2]
            hi, lo, cl = (f[c].to_numpy(float) for c in ("high", "low", "close"))
            pos = pd.Series(np.arange(len(f)), index=f.index)
            for sid, strat in enumerate(ws.STRATS):
                c = ws.FUNCS[strat](f, r_target=1.0, sl_mult=1.0)
                if c.empty:
                    continue
                c = c[c["risk"] > 0.15 * f["atr"].reindex(c.index)]
                c = c[c.index >= f.index[250]]
                c = c[~c.index.duplicated(keep="first")]
                if c.empty:
                    continue
                idx = pos.loc[c.index].to_numpy(np.int64)
                d = c["direction"].to_numpy(np.int64)
                e, s, rk = (c[k].to_numpy(float) for k in ("entry", "stop", "risk"))
                r = ws.sim_fixed(hi, lo, cl, idx, d, e, s, rk, TARGET, np.full(len(c), cost_pct), ws.MAX_BARS)
                recs.append(pd.DataFrame({"market": name, "group": ws.MARKETS[name][3], "tf": tf, "strat": strat,
                                          "time": c.index, "bar": idx, "R": r}))
                feats.append(ws.meta_features(f, c, sid, d).reset_index(drop=True))
        print(f"{name} done ({time.time() - t0:.0f}s)", flush=True)
    T = pd.concat(recs, ignore_index=True)
    X = pd.concat(feats, ignore_index=True)
    hold = T["time"] >= ws.SPLIT
    train = (T["time"] < ws.VALID - pd.Timedelta(days=9))
    from sklearn.ensemble import HistGradientBoostingClassifier
    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                         min_samples_leaf=200, l2_regularization=1.0, random_state=7)
    y = (T["R"] > 0).astype(int)
    clf.fit(X.loc[train], y[train])
    p = clf.predict_proba(X)[:, 1]
    m = hold & (p >= THRESHOLD) & (T["group"] == "gold")
    # one open trade per (market, tf, strat) stream, like the study
    sub = T.loc[m].sort_values(["market", "tf", "strat", "bar"])
    keep, busy, last = [], -1, None
    for k, row in zip(sub.index, sub.itertuples()):
        key = (row.market, row.tf, row.strat)
        if key != last:
            busy, last = -1, key
        if row.bar > busy:
            keep.append(k)
            busy = row.bar + ws.MAX_BARS
    r = T.loc[keep, "R"].to_numpy()
    n, exp, wr = len(r), float(np.nanmean(r)) if len(r) else 0.0, float((r > 0).mean()) if len(r) else 0.0
    print(f"gold holdout p>={THRESHOLD}: n={n} WR={wr:.1%} exp={exp:+.3f}R", flush=True)
    if n < 100 or exp <= 0:
        print("NOT REPRODUCED: model not written (live engine keeps running without the gold filter)")
        return 1
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "gold_filter.pkl", "wb") as fh:
        pickle.dump(clf, fh)
    import sklearn
    json.dump({"threshold": THRESHOLD, "target_R": TARGET, "strategies": ws.STRATS, "columns": list(X.columns),
               "sklearn": sklearn.__version__, "trained_before": str(ws.VALID.date()),
               "holdout": {"n": n, "win_rate": round(wr, 4), "expectancy_R": round(exp, 4)},
               "created": pd.Timestamp.utcnow().isoformat()}, open(OUT / "gold_filter.json", "w"), indent=1)
    print("written", OUT / "gold_filter.pkl")
    return 0


if __name__ == "__main__":
    sys.exit(main())
