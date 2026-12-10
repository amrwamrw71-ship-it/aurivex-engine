"""Time Machine: replay the instrument's own recent bars thousands of times to estimate
how often a trade reaches its target before its stop.

Method (honest, simple, reproducible):
- Take the last `lookback` CLOSED bars of the same instrument and timeframe.
- Express each bar as moves from the previous close, in units of the ATR at that time
  (close move, high excursion, low excursion), so calm and wild periods are comparable.
- Build `n_paths` future paths by drawing those bars at random (with replacement) in
  short blocks (keeps a little of the market's momentum/clustering), scaled by today's ATR.
- Walk each path bar by bar with the SAME conservative rules as the backtest:
  if stop and target are both touched inside one bar, it counts as the stop.
- Report P(target first), P(stop first), P(neither before expiry) and the break-even win
  rate for this reward/risk. A seed makes every run repeatable.

This is the BASE RATE (what the market's usual randomness gives), not a forecast and not the
strategy's edge: compare it with the strategy's out-of-sample win rate. It ignores news shocks.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def bar_moves(f: pd.DataFrame, lookback: int = 2000) -> np.ndarray:
    """Rows of (close_move, high_excursion, low_excursion) in ATR units."""
    tail = f.tail(lookback + 1)
    prev_close = tail["close"].shift(1)
    atr = tail["atr"].shift(1) if "atr" in tail else (tail["high"] - tail["low"]).rolling(14).mean().shift(1)
    m = pd.DataFrame({
        "c": (tail["close"] - prev_close) / atr,
        "h": (tail["high"] - prev_close) / atr,
        "l": (tail["low"] - prev_close) / atr,
    }).replace([np.inf, -np.inf], np.nan).dropna()
    return m.to_numpy(dtype=float)


def run(f: pd.DataFrame, direction: int, entry: float, stop: float, target: float,
        max_bars: int = 48, n_paths: int = 5000, block: int = 4, seed: int = 7,
        lookback: int = 2000) -> dict | None:
    moves = bar_moves(f, lookback)
    if len(moves) < 200 or direction not in (1, -1):
        return None
    atr_now = float(f["atr"].iloc[-1]) if "atr" in f else float((f["high"] - f["low"]).tail(14).mean())
    if not np.isfinite(atr_now) or atr_now <= 0:
        return None
    risk = abs(entry - stop)
    reward = abs(target - entry)
    if risk <= 0 or reward <= 0:
        return None

    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(max_bars / block))
    starts = rng.integers(0, len(moves) - block, size=(n_paths, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_paths, -1)[:, :max_bars]
    sample = moves[idx] * atr_now                     # (paths, bars, 3) in price units
    closes = entry + np.cumsum(sample[:, :, 0], axis=1)
    prev = np.concatenate([np.full((n_paths, 1), entry), closes[:, :-1]], axis=1)
    highs = prev + np.maximum(sample[:, :, 1], sample[:, :, 0])
    lows = prev + np.minimum(sample[:, :, 2], sample[:, :, 0])

    if direction == 1:
        hit_stop, hit_tgt = lows <= stop, highs >= target
    else:
        hit_stop, hit_tgt = highs >= stop, lows <= target
    big = max_bars + 1
    first_stop = np.where(hit_stop.any(1), hit_stop.argmax(1), big)
    first_tgt = np.where(hit_tgt.any(1), hit_tgt.argmax(1), big)
    win = first_tgt < first_stop               # same-bar touch -> stop (conservative)
    loss = (first_stop <= first_tgt) & (first_stop < big)
    neither = ~(win | loss)

    rr = reward / risk
    p_win, p_loss, p_none = float(win.mean()), float(loss.mean()), float(neither.mean())
    # Paths that expire are closed at the last simulated close.
    last = closes[:, -1]
    r_none = ((last - entry) * direction / risk)[neither]
    exp_r = p_win * rr - p_loss + (float(r_none.mean()) * p_none if r_none.size else 0.0)
    bars_to_target = first_tgt[win]
    return {
        "paths": n_paths, "bars": max_bars, "lookback": int(len(moves)),
        "p_target": round(p_win, 4), "p_stop": round(p_loss, 4), "p_neither": round(p_none, 4),
        "rr": round(rr, 2), "breakeven": round(1 / (1 + rr), 4),
        "expected_r": round(exp_r, 3),
        "median_bars_to_target": int(np.median(bars_to_target)) + 1 if bars_to_target.size else None,
        "verdict": verdict(p_win, p_loss, rr),
    }


def verdict(p_win: float, p_loss: float, rr: float) -> dict:
    decided = p_win + p_loss
    share = p_win / decided if decided else 0.0
    be = 1 / (1 + rr)
    if share >= be + 0.08:
        return {"level": "good", "ar": "حركة السوق المعتادة وحدها تميل لصالح الهدف بفارق واضح فوق نقطة التعادل."}
    if share >= be:
        return {"level": "ok", "ar": "حركة السوق المعتادة قريبة من التعادل. الأفضلية الحقيقية تأتي من الاستراتيجية."}
    return {"level": "weak", "ar": "حركة السوق المعتادة وحدها لا تكفي للوصول إلى الهدف، فالصفقة تعتمد على أفضلية الاستراتيجية. التزم بالوقف."}
