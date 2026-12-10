"""Performance statistics in R units (risk multiples), with honest uncertainty."""
from __future__ import annotations

import math

import numpy as np


def wilson(wins: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(r: list[float] | np.ndarray) -> dict:
    r = np.asarray(r, dtype=float)
    n = int(r.size)
    if n == 0:
        return {"n": 0, "wins": 0, "win_rate": 0.0, "wr_low": 0.0, "wr_high": 0.0, "expectancy": 0.0,
                "profit_factor": 0.0, "avg_win": 0.0, "avg_loss": 0.0, "max_dd": 0.0, "sharpe": 0.0,
                "sortino": 0.0, "max_consec_losses": 0, "breakeven_wr": 0.0, "p_value": 1.0, "total_r": 0.0}
    wins = r[r > 0]
    losses = r[r <= 0]
    gp, gl = wins.sum(), -losses.sum()
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.r_[0.0, eq])[1:]
    max_dd = float((peak - eq).max()) if n else 0.0
    sd = r.std(ddof=1) if n > 1 else 0.0
    down = r[r < 0]
    dsd = math.sqrt((down ** 2).mean()) if down.size else 0.0
    streak = best = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)
    avg_win = float(wins.mean()) if wins.size else 0.0
    avg_loss = float(-losses.mean()) if losses.size else 0.0
    be = avg_loss / (avg_win + avg_loss) if (avg_win + avg_loss) > 0 else 1.0
    t = r.mean() / (sd / math.sqrt(n)) if sd > 0 else 0.0
    p = 0.5 * math.erfc(t / math.sqrt(2))  # one-sided: P(mean <= 0)
    lo, hi = wilson(int(wins.size), n)
    return {
        "n": n, "wins": int(wins.size), "win_rate": float(wins.size / n), "wr_low": lo, "wr_high": hi,
        "expectancy": float(r.mean()), "profit_factor": float(gp / gl) if gl > 0 else float("inf") if gp > 0 else 0.0,
        "avg_win": avg_win, "avg_loss": avg_loss, "max_dd": max_dd,
        "sharpe": float(r.mean() / sd) if sd > 0 else 0.0, "sortino": float(r.mean() / dsd) if dsd > 0 else 0.0,
        "max_consec_losses": int(best), "breakeven_wr": float(be), "p_value": float(p), "total_r": float(eq[-1]),
    }


def risk_of_ruin(win_rate: float, avg_win: float, avg_loss: float, risk_pct: float,
                 ruin_dd: float = 0.5, trades: int = 500, sims: int = 4000, seed: int = 1) -> float:
    """Monte-Carlo probability that equity falls by ruin_dd (e.g. 50%) within `trades` trades."""
    rng = np.random.default_rng(seed)
    outcomes = np.where(rng.random((sims, trades)) < win_rate, avg_win, -avg_loss) * risk_pct
    eq = np.cumprod(1 + outcomes, axis=1)
    return float((eq.min(axis=1) <= 1 - ruin_dd).mean())
