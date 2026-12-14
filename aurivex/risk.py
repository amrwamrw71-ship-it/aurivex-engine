"""Risk tools: position sizing, prop-firm guard, risk of ruin, journal mistake detection."""
from __future__ import annotations

from datetime import datetime, timedelta

from .config import INSTRUMENT_MAP
from .quant.metrics import risk_of_ruin


def position_size(symbol: str, balance: float, risk_pct: float, entry: float, stop: float) -> dict:
    inst = INSTRUMENT_MAP[symbol]
    risk_amount = balance * risk_pct / 100
    per_unit = abs(entry - stop)
    if per_unit <= 0:
        return {"error": "الوقف يجب أن يختلف عن الدخول"}
    units = risk_amount / per_unit
    lots = units / inst.contract
    return {
        "risk_amount": round(risk_amount, 2), "risk_pct": risk_pct, "units": round(units, 4), "lots": round(lots, 3),
        "contract": inst.contract, "stop_distance": per_unit,
        "note": "اللوت يُحسب على عقد قياسي، فتأكد من مواصفات العقد لدى وسيطك." if inst.contract > 1 else "",
    }


def quality(sig: dict) -> dict:
    """One 0-100 quality score per signal, built only from measured things:
    agents' agreement (35), edge over the market's base rate (30), strategy grade (20),
    reward vs risk (15). Bands: 80+ excellent, 65+ good, 50+ fair, below 50 weak."""
    st = sig.get("stats") or {}
    tm = sig.get("timemachine") or {}
    agree = float(sig.get("score") or 0)
    decided = (tm.get("p_target") or 0) + (tm.get("p_stop") or 0)
    base = (tm.get("p_target") or 0) / decided if decided else None
    edge = (float(st.get("win_rate", 0)) - base) if base is not None else 0.0
    grade = {"A": 1.0, "B": 0.7, "C": 0.4}.get(sig.get("grade"), 0.2)
    rr = float(sig.get("rr") or 0)
    score = 35 * min(1, max(0, (agree - 0.5) / 0.45)) + 30 * min(1, max(0, edge / 0.2)) + 20 * grade + 15 * min(1, max(0, (rr - 0.8) / 1.2))
    score = int(round(score))
    band = "ممتازة" if score >= 80 else "جيدة" if score >= 65 else "متوسطة" if score >= 50 else "ضعيفة"
    return {"score": score, "band": band}


LOT_CLASSES = {"forex", "metal", "commodity"}  # traded in standard lots (min 0.01) at most brokers


def suggest(symbol: str, entry: float, stop: float, balance: float, risk_pct: float) -> dict:
    """The size to trade for THIS signal so that hitting the stop loses risk_pct of the balance.
    Forex/metals/oil: lots (rounded DOWN to 0.01). Crypto/meme/indices/stocks: units/coins."""
    inst = INSTRUMENT_MAP[symbol]
    ps = position_size(symbol, balance, risk_pct, entry, stop)
    if "error" in ps:
        return ps
    if inst.asset_class in LOT_CLASSES:
        lots = int(ps["lots"] * 100) / 100
        if lots < 0.01:
            real = 0.01 * inst.contract * ps["stop_distance"] / balance * 100
            return {"kind": "lots", "lots": 0.01, "risk_amount": round(balance * real / 100, 2), "risk_pct": round(real, 2),
                    "text_ar": f"0.01 لوت (أصغر لوت). تنبيه: يخاطر بـ {real:.1f}% من حسابك، أكثر من {risk_pct:g}%.", "too_big": True}
        risk_amount = lots * inst.contract * ps["stop_distance"]
        real = risk_amount / balance * 100
        return {"kind": "lots", "lots": lots, "risk_amount": round(risk_amount, 2), "risk_pct": round(real, 2),
                "text_ar": f"{lots:.2f} لوت (خسارة عند الوقف ≈ ${risk_amount:,.2f} = {real:.2g}% من ${balance:,.0f})"}
    units = ps["units"]
    value = units * entry
    word = "عملة" if inst.asset_class in ("crypto", "meme") else "وحدة"
    fmt = f"{units:,.0f}" if units >= 100 else f"{units:,.4g}"
    return {"kind": "units", "units": units, "value": round(value, 2), "risk_amount": ps["risk_amount"], "risk_pct": risk_pct,
            "text_ar": f"{fmt} {word} (قيمتها ≈ ${value:,.0f}، خسارة عند الوقف ≈ ${ps['risk_amount']:,.2f} = {risk_pct:g}%)",
            "too_big": value > balance * 3}


def ruin(win_rate: float, avg_win_r: float, avg_loss_r: float, risk_pct: float) -> dict:
    p50 = risk_of_ruin(win_rate, avg_win_r, avg_loss_r, risk_pct / 100, 0.5)
    p20 = risk_of_ruin(win_rate, avg_win_r, avg_loss_r, risk_pct / 100, 0.2)
    exp = win_rate * avg_win_r - (1 - win_rate) * avg_loss_r
    return {"p_lose_50": p50, "p_lose_20": p20, "expectancy_r": exp, "trades": 500}


def prop_status(rules: dict, start_balance: float, closed_trades: list[dict], today_start_equity: float,
                equity: float) -> dict:
    daily_limit = start_balance * rules.get("daily_loss_pct", 5) / 100
    max_limit = start_balance * rules.get("max_loss_pct", 10) / 100
    target = start_balance * rules.get("target_pct", 10) / 100
    daily_loss = max(0.0, today_start_equity - equity)
    total_loss = max(0.0, start_balance - equity)
    return {
        "daily_used": daily_loss, "daily_limit": daily_limit, "daily_left": daily_limit - daily_loss,
        "max_used": total_loss, "max_limit": max_limit, "max_left": max_limit - total_loss,
        "profit": equity - start_balance, "target": target,
        "breached": daily_loss >= daily_limit or total_loss >= max_limit,
        "warning": daily_loss >= 0.7 * daily_limit or total_loss >= 0.7 * max_limit,
    }


def detect_mistakes(entry: dict, history: list[dict]) -> list[str]:
    """Trading-mistake detector for real-trade journal entries."""
    out = []
    rp = entry.get("risk_pct")
    if rp is not None and rp > 2:
        out.append(f"مخاطرة عالية: {rp:.1f}% من الحساب في صفقة واحدة (الأفضل 1% أو أقل).")
    if not entry.get("stop"):
        out.append("صفقة بلا وقف خسارة.")
    if entry.get("stop") and entry.get("target") and entry.get("entry"):
        risk = abs(entry["entry"] - entry["stop"])
        reward = abs(entry["target"] - entry["entry"])
        if risk > 0 and reward / risk < 0.8:
            out.append(f"العائد أقل من المخاطرة (1:{reward / risk:.2f}).")
    if not entry.get("signal_id"):
        out.append("صفقة خارج إشارات النظام: تأكد أنها ضمن خطتك.")
    try:
        opened = datetime.fromisoformat(entry["opened_at"])
        same_day = [h for h in history if h.get("opened_at", "")[:10] == entry["opened_at"][:10]]
        if len(same_day) >= 3:
            out.append(f"إفراط في التداول: هذه الصفقة رقم {len(same_day) + 1} اليوم.")
        for h in history:
            if h.get("pnl") is not None and h["pnl"] < 0 and h.get("closed_at"):
                closed = datetime.fromisoformat(h["closed_at"])
                if timedelta(0) <= opened - closed <= timedelta(minutes=30):
                    out.append("تداول انتقامي محتمل: صفقة خلال 30 دقيقة بعد خسارة.")
                    break
    except (KeyError, ValueError, TypeError):
        pass
    return out
