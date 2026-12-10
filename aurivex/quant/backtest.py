"""Event-driven backtest + anchored walk-forward validation.

Rules (conservative on purpose):
- Entry at the close of the signal bar, plus slippage.
- If stop and target are both touched inside one bar, the trade counts as a LOSS.
- Round-trip spread + slippage are charged on every trade (in R).
- One open position per strategy at a time.
- Trades still open after `max_bars` exit at that bar's close.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .. import config
from ..strategies import PARAM_GRID, candidates
from .metrics import summarize


@dataclass
class Trade:
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    direction: int
    entry: float
    stop: float
    target: float
    exit: float
    r: float
    outcome: str  # win | loss | timeout


def simulate(f: pd.DataFrame, cands: pd.DataFrame, spread: float, max_bars: int = 48) -> list[Trade]:
    hi, lo, cl = f["high"].to_numpy(), f["low"].to_numpy(), f["close"].to_numpy()
    idx = f.index
    pos = {t: i for i, t in enumerate(idx)}
    trades: list[Trade] = []
    busy_until = -1
    cost_price = spread * 1.1  # spread + 10% slippage allowance
    for t, row in cands.iterrows():
        i = pos.get(t)
        if i is None or i <= busy_until or i >= len(idx) - 1:
            continue
        d, e, s, tg, risk = int(row["direction"]), row["entry"], row["stop"], row["target"], row["risk"]
        exit_px, outcome, j_exit = None, "timeout", min(i + max_bars, len(idx) - 1)
        for j in range(i + 1, min(i + max_bars, len(idx) - 1) + 1):
            hit_stop = lo[j] <= s if d == 1 else hi[j] >= s
            hit_tgt = hi[j] >= tg if d == 1 else lo[j] <= tg
            if hit_stop:
                exit_px, outcome, j_exit = s, "loss", j
                break
            if hit_tgt:
                exit_px, outcome, j_exit = tg, "win", j
                break
        if exit_px is None:
            exit_px = cl[j_exit]
        r = (exit_px - e) * d / risk - cost_price / risk
        if outcome == "timeout":
            outcome = "win" if r > 0 else "loss"
        trades.append(Trade(idx[i], idx[j_exit], d, e, s, tg, exit_px, float(r), outcome))
        busy_until = j_exit
    return trades


def _select(trades_by_param: dict[int, list[Trade]], before: pd.Timestamp, objective: str) -> int | None:
    best, best_score = None, -np.inf
    for k, trades in trades_by_param.items():
        r = [t.r for t in trades if t.exit_time < before]
        if len(r) < 15:
            continue
        s = summarize(r)
        if objective == "precision":
            if s["expectancy"] < 0.05 or s["profit_factor"] < 1.1:
                continue
            score = s["win_rate"] + 0.1 * s["expectancy"]
        else:
            score = s["expectancy"]
        if score > best_score:
            best, best_score = k, score
    return best


def walk_forward(f: pd.DataFrame, strategy: str, spread: float, objective: str = "precision",
                 folds: int = 5) -> dict:
    """Anchored walk-forward: pick params on all data before each fold, test on the fold."""
    trades_by_param = {k: simulate(f, candidates(strategy, f, p), spread) for k, p in enumerate(PARAM_GRID)}
    edges = np.linspace(0, len(f), folds + 2, dtype=int)  # first chunk is warm-up/in-sample only
    oos: list[Trade] = []
    chosen: list[dict] = []
    for a, b in zip(edges[1:-1], edges[2:]):
        start, end = f.index[a], f.index[b - 1]
        k = _select(trades_by_param, start, objective)
        if k is None:
            continue
        chosen.append(PARAM_GRID[k])
        oos += [t for t in trades_by_param[k] if start <= t.entry_time <= end]
    final_k = _select(trades_by_param, f.index[-1] + pd.Timedelta(seconds=1), objective)
    stats = summarize([t.r for t in oos])
    gate = gate_check(stats)
    return {
        "strategy": strategy, "objective": objective, "stats": stats, "gate": gate,
        "grade": grade(stats) if gate["passed"] else "X",
        "live_params": PARAM_GRID[final_k] if final_k is not None else None,
        "fold_params": chosen,
        "equity": np.round(np.cumsum([t.r for t in oos]), 3).tolist(),
        "trades": [{"t": t.entry_time.isoformat(), "d": t.direction, "r": round(t.r, 3), "o": t.outcome} for t in oos[-200:]],
        "period": [f.index[edges[1]].isoformat(), f.index[-1].isoformat()],
    }


def gate_check(s: dict) -> dict:
    checks = {
        "min_trades": s["n"] >= config.GATE_MIN_TRADES,
        "profit_factor": s["profit_factor"] >= config.GATE_MIN_PROFIT_FACTOR,
        "expectancy": s["expectancy"] >= config.GATE_MIN_EXPECTANCY_R,
        "beats_breakeven": s["wr_low"] > s["breakeven_wr"] - 0.05 if s["n"] else False,
    }
    return {"passed": all(checks.values()), "checks": checks}


def grade(s: dict) -> str:
    if s["n"] >= 50 and s["profit_factor"] >= 1.5 and s["wr_low"] > s["breakeven_wr"] and s["p_value"] < 0.05:
        return "A"
    if s["profit_factor"] >= 1.3 and s["p_value"] < 0.15:
        return "B"
    return "C"
