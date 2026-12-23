"""Account risk engine: the last word before any order, demo or real. It never looks at who produced the signal, so no
strategy, filter or learned weight can loosen it. Pure functions over one account's book; unknown numbers block.

Limits (percent of the equity the account has now):
  open positions, same bet (two trades on one currency or group), money at risk in all open trades together,
  loss since midnight UTC, fall from the account's best closed result, and a run of losing trades.
Size never grows after losses: it is always risk% of current equity (accounts._execute)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

LOSS_STREAK_PAUSE_H = 24


@dataclass(frozen=True)
class Limits:
    max_open: int = 3
    daily_loss_pct: float = 3.0
    max_same_bet: int = 2
    max_open_risk_pct: float = 5.0       # 3 trades at 1.5%, with room for one lot rounding up to the 2% cap
    max_drawdown_pct: float = 10.0       # stops the account until a person switches it on again
    max_loss_streak: int = 4             # then no new trade for 24 hours after the last loss


@dataclass
class Book:
    equity: float | None
    open: list[dict] = field(default_factory=list)       # {symbol, direction, risk}
    closed: list[tuple[float, float]] = field(default_factory=list)   # (time, pnl), oldest first
    halted: str = ""


def _num(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x)


def drawdown_pct(equity: float, closed: list[tuple[float, float]]) -> float:
    """Fall from the best closed level, from trade results only (deposits and withdrawals do not count as profit or loss)."""
    level = equity - sum(p for _, p in closed)
    peak = level
    for _, p in closed:
        level += p
        peak = max(peak, level)
    return max(0.0, (peak - level) / peak * 100) if peak > 0 else 100.0


def loss_streak(closed: list[tuple[float, float]]) -> int:
    n = 0
    for _, p in reversed(closed):
        if p >= 0:
            break
        n += 1
    return n


def blocker(b: Book, symbol: str, asset_class: str, direction: int, new_risk: float, lim: Limits, now: float, instruments: dict) -> str | None:
    """Why this order must not be sent, or None."""
    from .agents import legs
    if b.halted:
        return b.halted
    if not _num(b.equity) or b.equity <= 0:
        return "رصيد الحساب غير معروف، فلا تنفيذ."
    if not _num(new_risk) or new_risk < 0 or any(not _num(p.get("risk")) or p["risk"] < 0 for p in b.open) or any(not _num(p) for _, p in b.closed):
        return "مخاطرة إحدى الصفقات غير معروفة، فلا تنفيذ."
    if len(b.open) >= lim.max_open:
        return f"وصلت حد الصفقات المفتوحة ({lim.max_open})."
    day0 = now - now % 86400
    day = sum(p for t, p in b.closed if t >= day0)
    start = b.equity - day
    if start <= 0 or day <= -start * lim.daily_loss_pct / 100:
        return f"توقف اليوم: وصلت حد الخسارة اليومي ({lim.daily_loss_pct:g}%)."
    if drawdown_pct(b.equity, b.closed) >= lim.max_drawdown_pct:
        return f"توقف كامل: نزل الحساب {lim.max_drawdown_pct:g}% عن أعلى نقطة. يحتاج أن تعيد تشغيله بنفسك."
    n = loss_streak(b.closed)
    if n >= lim.max_loss_streak and now - b.closed[-1][0] < LOSS_STREAK_PAUSE_H * 3600:
        return f"{n} خسائر متتالية: راحة {LOSS_STREAK_PAUSE_H} ساعة من آخر خسارة قبل أي صفقة جديدة."
    total = sum(p["risk"] for p in b.open) + new_risk
    if total > b.equity * lim.max_open_risk_pct / 100 * (1 + 1e-9):
        return f"مجموع المخاطرة المفتوحة مع هذه الصفقة {total / b.equity:.1%}، والحد {lim.max_open_risk_pct:g}%."
    load: dict[str, int] = {}
    for p in b.open:
        i = instruments.get(p["symbol"])
        for k, v in (legs(p["symbol"], i.asset_class, p["direction"]) if i else {}).items():
            load[k] = load.get(k, 0) + v
    for k, v in legs(symbol, asset_class, direction).items():
        if load.get(k, 0) * v >= lim.max_same_bet:
            return f"في الحساب {abs(load[k])} صفقات مفتوحة على الرهان نفسه ({k})."
    return None
