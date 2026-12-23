"""Paper (demo) trading accounts that follow the same fill rules as the backtest."""
from __future__ import annotations

import json

import pandas as pd

from . import brokerscan, clock, db, risk
from .config import INSTRUMENT_MAP

DEFAULT_BALANCE = 10_000.0
DEFAULT_PROP = {"enabled": False, "daily_loss_pct": 5, "max_loss_pct": 10, "target_pct": 10}


def account(user_id: int) -> dict:
    a = db.q1("SELECT * FROM paper_accounts WHERE user_id=?", (user_id,))
    if not a:
        with db.tx() as c:
            c.execute("INSERT INTO paper_accounts(user_id,balance,start_balance,risk_pct,prop,created_at) VALUES(?,?,?,?,?,?)",
                      (user_id, DEFAULT_BALANCE, DEFAULT_BALANCE, 1.0, json.dumps(DEFAULT_PROP), clock.now()))
        a = db.q1("SELECT * FROM paper_accounts WHERE user_id=?", (user_id,))
    a["prop"] = json.loads(a["prop"])
    return a


def update_settings(user_id: int, risk_pct: float | None = None, prop: dict | None = None,
                    reset_balance: float | None = None) -> dict:
    a = account(user_id)
    with db.tx() as c:
        if risk_pct is not None:
            c.execute("UPDATE paper_accounts SET risk_pct=? WHERE user_id=?", (max(0.1, min(5.0, risk_pct)), user_id))
        if prop is not None:
            merged = {**a["prop"], **prop}
            c.execute("UPDATE paper_accounts SET prop=? WHERE user_id=?", (json.dumps(merged), user_id))
        if reset_balance:
            c.execute("UPDATE paper_accounts SET balance=?, start_balance=? WHERE user_id=?", (reset_balance, reset_balance, user_id))
            c.execute("UPDATE paper_trades SET status='ARCHIVED' WHERE user_id=? AND status!='OPEN'", (user_id,))
    return account(user_id)


def take(user_id: int, signal_id: str, risk_pct: float | None = None) -> dict:
    s = db.q1("SELECT * FROM signals WHERE id=?", (signal_id,))
    if not s:
        return {"error": "الإشارة غير موجودة"}
    if s["status"] != "ACTIVE":
        return {"error": "الإشارة لم تعد نشطة"}
    from .quant.features import TF_SECONDS
    if clock.now() - s["published_at"] > TF_SECONDS[s["timeframe"]]:
        return {"error": "فاتت فرصة الدخول بسعر الإشارة (مرّت أكثر من شمعة). التجربة يجب أن تكون واقعية."}
    if db.q1("SELECT id FROM paper_trades WHERE user_id=? AND signal_id=? AND status='OPEN'", (user_id, signal_id)):
        return {"error": "أخذت هذه الإشارة مسبقاً"}
    a = account(user_id)
    rp = risk_pct or a["risk_pct"]
    guard = risk_state(user_id)
    if guard["daily_blocked"]:
        return {"error": f"توقف اليوم: خسرت {guard['day_loss_pct']:.1f}% من الحساب اليوم، والحد {guard['daily_limit_pct']:g}%. "
                         "القاعدة الذهبية: يوم سيئ لا يُعوَّض بصفقات انتقامية. عد غداً."}
    if guard["open_risk_pct"] + rp > guard["max_open_risk_pct"] + 1e-9:
        return {"error": f"مخاطرة صفقاتك المفتوحة {guard['open_risk_pct']:.1f}%، وهذه الصفقة تضيف {rp:g}%، "
                         f"والحد الأقصى {guard['max_open_risk_pct']:g}%. أغلق صفقة أو انتظر."}
    size = risk.position_size(s["symbol"], a["balance"], rp, s["entry"], s["stop"])
    with db.tx() as c:
        cur = c.execute("INSERT INTO paper_trades(user_id,signal_id,symbol,timeframe,direction,entry,stop,target,units,"
                        "risk_amount,status,opened_at,bar_time) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (user_id, signal_id, s["symbol"], s["timeframe"], s["direction"], s["entry"], s["stop"],
                         s["target"], size["units"], size["risk_amount"], "OPEN", clock.now(), s["bar_time"]))
    return {"ok": True, "id": cur.lastrowid, **size}


def risk_state(user_id: int) -> dict:
    """The account's risk right now: open risk, today's realized result, and whether a limit is hit."""
    from . import settings
    import time as _t
    s = settings.get()
    a = account(user_id)
    bal = a["balance"] or 1
    open_trades = db.q("SELECT symbol, direction, risk_amount FROM paper_trades WHERE user_id=? AND status='OPEN'", (user_id,))
    open_risk = sum(t["risk_amount"] or 0 for t in open_trades)
    day0 = clock.now() - (clock.now() % 86400)
    closed = db.q("SELECT pnl FROM paper_trades WHERE user_id=? AND closed_at>=? AND pnl IS NOT NULL", (user_id, day0))
    day_pnl = sum(t["pnl"] for t in closed)
    day_loss_pct = max(0.0, -day_pnl / bal * 100)
    _ = _t
    return {"balance": bal, "open_trades": len(open_trades), "open_risk": round(open_risk, 2),
            "open_risk_pct": round(open_risk / bal * 100, 2), "max_open_risk_pct": s["max_open_risk_pct"],
            "day_pnl": round(day_pnl, 2), "day_loss_pct": round(day_loss_pct, 2), "daily_limit_pct": s["daily_loss_pct"],
            "daily_blocked": day_loss_pct >= s["daily_loss_pct"]}


def close_manual(user_id: int, trade_id: int, price: float) -> dict:
    t = db.q1("SELECT * FROM paper_trades WHERE id=? AND user_id=? AND status='OPEN'", (trade_id, user_id))
    if not t:
        return {"error": "الصفقة غير موجودة"}
    _close(t, price, "CLOSED_MANUAL")
    return {"ok": True}


def _close(t: dict, price: float, status: str) -> None:
    inst = INSTRUMENT_MAP[t["symbol"]]
    cost = brokerscan.real_spread(inst) * 1.1 * t["units"]
    pnl = (price - t["entry"]) * t["direction"] * t["units"] - cost
    r = pnl / t["risk_amount"] if t["risk_amount"] else 0
    with db.tx() as c:
        c.execute("UPDATE paper_trades SET status=?, closed_at=?, exit_price=?, pnl=?, r=? WHERE id=?",
                  (status, clock.now(), price, pnl, r, t["id"]))
        c.execute("UPDATE paper_accounts SET balance=balance+? WHERE user_id=?", (pnl, t["user_id"]))


def track(symbol: str, tf: str, f: pd.DataFrame, resolver) -> None:
    for t in db.q("SELECT * FROM paper_trades WHERE status='OPEN' AND symbol=? AND timeframe=?", (symbol, tf)):
        res = resolver(f, t["bar_time"], t["direction"], t["stop"], t["target"], 48)
        if res:
            outcome, px, _ = res
            _close(t, px, {"win": "WIN", "loss": "LOSS", "expired": "EXPIRED"}[outcome])


def summary(user_id: int) -> dict:
    a = account(user_id)
    trades = db.q("SELECT * FROM paper_trades WHERE user_id=? AND status!='ARCHIVED' ORDER BY id DESC", (user_id,))
    closed = [t for t in trades if t["status"] not in ("OPEN",)]
    from .quant.metrics import summarize
    stats = summarize([t["r"] for t in reversed(closed) if t["r"] is not None])
    today = pd.Timestamp(clock.now(), unit="s", tz="UTC").normalize().timestamp()
    pnl_today = sum(t["pnl"] or 0 for t in closed if (t["closed_at"] or 0) >= today)
    prop = None
    if a["prop"].get("enabled"):
        prop = risk.prop_status(a["prop"], a["start_balance"], closed, a["balance"] - pnl_today, a["balance"])
    return {"account": a, "open": [t for t in trades if t["status"] == "OPEN"], "closed": closed[:200],
            "stats": stats, "pnl_today": pnl_today, "prop": prop}
