"""Gold smart filter (win-rate study 2026-12-13): a gradient-boosting meta-label that learned from ~390k past
candidates which gold setups tend to reach 3R before their stop. Untouched 2025-2026 holdout on gold:
win rate ~47%, +0.34R per trade (vs about -0.15R for gold signals without it).

Live use: a gold candidate must ALSO pass this filter (p >= threshold). It can only remove gold trades, never add one.
If the model file or scikit-learn is missing, the filter says "unknown" and the engine keeps its normal rules."""
from __future__ import annotations

import json
import logging
import pickle
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger("aurivex.goldfilter")
DATA = Path(__file__).resolve().parent.parent / "data"
GOLD = {"XAUUSD", "PAXG", "PAXGUSD"}
META_COLS = ["rsi", "rsi2", "adx", "atr_pct", "bb_width_pct", "htf_trend", "htf_rsi", "htf_adx", "trend_struct"]


def meta_features(f: pd.DataFrame, c: pd.DataFrame, strat_id: int, d: np.ndarray) -> pd.DataFrame:
    """Same features as research/winrate_study.py (the model was trained on exactly these)."""
    row = f.loc[c.index]
    a = row["atr"].to_numpy()
    cl = row["close"].to_numpy()
    X = pd.DataFrame(index=c.index)
    for col in META_COLS:
        X[col] = row[col].to_numpy(dtype=float)
    X["dir"] = d
    X["strat"] = strat_id
    for e in ("ema20", "ema50", "ema200", "vwap50"):
        X["dist_" + e] = d * (cl - row[e].to_numpy()) / a
    X["macd_h"] = d * row["macd_hist"].to_numpy() / a
    X["risk_atr"] = c["risk"].to_numpy() / a
    X["atr_rel"] = a / cl
    X["htf_agree"] = d * row["htf_trend"].to_numpy()
    for k in (3, 12, 48):
        X[f"ret{k}"] = d * (cl - f["close"].shift(k).loc[c.index].to_numpy()) / a
    X["hour"] = c.index.hour
    X["dow"] = c.index.dayofweek
    v = row["volume"].to_numpy()
    vm = row["vol_ma"].to_numpy()
    X["vol_ratio"] = np.where(vm > 0, v / np.where(vm > 0, vm, 1), 1.0)
    X["regime_trend"] = d * np.where(row["regime"] == "trend_up", 1, np.where(row["regime"] == "trend_down", -1, 0))
    X["regime_quiet"] = (row["regime"] == "quiet").astype(int).to_numpy()
    X["regime_vol"] = (row["regime"] == "volatile").astype(int).to_numpy()
    return X


@lru_cache(maxsize=1)
def _model():
    try:
        meta = json.loads((DATA / "gold_filter.json").read_text())
        with open(DATA / "gold_filter.pkl", "rb") as fh:
            clf = pickle.load(fh)
        return clf, meta
    except Exception:
        log.info("gold filter not available", exc_info=True)
        return None


def available() -> bool:
    return _model() is not None


def check(symbol: str, strategy: str, f: pd.DataFrame, cand: pd.Series, bar_time) -> dict | None:
    """None = not a gold candidate or no model. Else {'ok': bool, 'p': prob, 'threshold': t}."""
    base = strategy.removesuffix("_acc")
    if symbol not in GOLD:
        return None
    m = _model()
    if not m:
        return None
    clf, meta = m
    if base not in meta["strategies"]:
        return None
    try:
        t = pd.Timestamp(bar_time)
        c = pd.DataFrame({"risk": [float(cand["risk"])]}, index=pd.DatetimeIndex([t]))
        X = meta_features(f, c, meta["strategies"].index(base), np.array([int(cand["direction"])]))
        X = X[meta["columns"]]
        p = float(clf.predict_proba(X)[:, 1][0])
    except Exception:
        log.warning("gold filter failed", exc_info=True)
        return None
    return {"ok": p >= meta["threshold"], "p": round(p, 3), "threshold": meta["threshold"]}
