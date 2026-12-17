"""Side robot (السكالبر الجانبي): a gold basket scalper like the ones in the owner's videos, PAPER ONLY.

It opens small positions in the direction of the 15-minute trend, adds more when the price moves its way
(pyramiding, never averaging down against a losing basket), and closes the whole basket together at a
basket profit target or a basket stop. Controlled from Telegram: «سكالبر تشغيل» / «سكالبر إيقاف» /
«سكالبر حالة». It never touches a real account: real execution needs the owner's separate approval after
the paper results are in.

Money is simulated on a 3000 USD balance (the size of the owner's Tradeview demo). Risk per basket: 2%."""
from __future__ import annotations

import logging
import traceback

from . import clock, db

log = logging.getLogger("aurivex.sidebot")
KEY = "sidebot"
SYMBOL, TF = "XAUUSD", "15m"
START_BALANCE = 3000.0
RISK_PER_BASKET = 0.02      # whole basket loses at most 2% of the balance
MAX_LEGS = 5                # positions in one basket
ADD_EVERY_ATR = 0.5         # add a leg each time price moves this much in our favour
TP_ATR, SL_ATR = 1.5, 1.0   # basket target / stop distance from the FIRST entry, in ATR
SPREAD = 0.35               # gold round-trip cost per ounce (same estimate as the main engine)


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)   # the owner asked for it (2026-12-14); paper only
    s.setdefault("balance", START_BALANCE)
    s.setdefault("basket", None)
    s.setdefault("closed", [])
    return s


def save(s: dict) -> None:
    s["closed"] = s["closed"][-200:]
    db.kv_set(KEY, s)


def step(s: dict, price: float, trend: int, atr: float, now: float) -> str | None:
    """One decision on the latest closed 15m bar. Returns an Arabic event line, or None."""
    if not s["on"] or not price or not atr or atr <= 0:
        return None
    b = s["basket"]
    if b is None:
        if trend == 0:
            return None
        stop = price - trend * SL_ATR * atr
        oz = (s["balance"] * RISK_PER_BASKET) / (MAX_LEGS * SL_ATR * atr + SPREAD * MAX_LEGS)   # worst case: all legs at the stop
        s["basket"] = {"dir": trend, "first": price, "stop": stop, "target": price + trend * TP_ATR * atr,
                       "atr": atr, "oz": round(oz, 3), "legs": [price], "opened": now}
        return f"🟢 فتح سلة {'شراء' if trend == 1 else 'بيع'} على الذهب عند {price:.2f}"
    d = b["dir"]
    hit_stop = (price <= b["stop"]) if d == 1 else (price >= b["stop"])
    hit_tgt = (price >= b["target"]) if d == 1 else (price <= b["target"])
    if hit_stop or hit_tgt or (trend == -d):
        pnl = sum((price - e) * d * b["oz"] - SPREAD * b["oz"] for e in b["legs"])
        s["balance"] = round(s["balance"] + pnl, 2)
        why = "الهدف" if hit_tgt else "الوقف" if hit_stop else "انقلاب الاتجاه"
        s["closed"].append({"at": now, "dir": d, "legs": len(b["legs"]), "pnl": round(pnl, 2), "why": why})
        s["basket"] = None
        return f"{'✅' if pnl > 0 else '❌'} أُغلقت السلة ({len(b['legs'])} صفقات) عند {why}: {pnl:+.2f}$ · الرصيد {s['balance']:.2f}$"
    last = b["legs"][-1]
    if len(b["legs"]) < MAX_LEGS and (price - last) * d >= ADD_EVERY_ATR * b["atr"]:
        b["legs"].append(price)
        b["stop"] = max(b["stop"], price - SL_ATR * b["atr"]) if d == 1 else min(b["stop"], price + SL_ATR * b["atr"])
        return f"➕ صفقة رقم {len(b['legs'])} في السلة عند {price:.2f} (والوقف تقدّم)"
    return None


def summary(s: dict | None = None) -> str:
    s = s or state()
    c = s["closed"]
    w = sum(1 for x in c if x["pnl"] > 0)
    lines = [f"🤖 السكالبر الجانبي (محاكاة على الذهب): {'🟢 يعمل' if s['on'] else '⏸️ متوقف'}",
             f"الرصيد التجريبي: {s['balance']:.2f}$ (البداية {START_BALANCE:.0f}$)",
             f"السلال المغلقة: {len(c)} · رابحة {w} · خاسرة {len(c) - w}"]
    b = s["basket"]
    if b:
        lines.append(f"سلة مفتوحة: {'شراء' if b['dir'] == 1 else 'بيع'} · {len(b['legs'])} صفقات · الوقف {b['stop']:.2f} · الهدف {b['target']:.2f}")
    lines.append("أوامر: سكالبر تشغيل · سكالبر إيقاف · سكالبر حالة")
    return "\n".join(lines)


def command(text: str) -> str | None:
    """Telegram words. Returns the answer, or None when the text is not a side-robot command."""
    t = text.strip().replace("ـ", "")
    if not (t.startswith("سكالبر") or t.startswith("السكالبر")):
        return None
    if CANCELLED:
        return "⛔ السكالبر الجانبي أُلغي بطلبك (17 ديسمبر). لا يعمل ولا يفتح صفقات تجريبية."
    s = state()
    if "تشغيل" in t or "شغل" in t:
        s["on"] = True
        save(s)
        return "▶️ شغّلت السكالبر الجانبي (محاكاة فقط، لا يلمس حسابك الحقيقي).\n" + summary(s)
    if "إيقاف" in t or "ايقاف" in t or "وقف" in t:
        s["on"] = False
        save(s)
        return "⏸️ أوقفت السكالبر الجانبي.\n" + summary(s)
    return summary(s)


CANCELLED = True   # the owner cancelled the side scalper (2026-12-17, Claude thread "Add T.S and the time to robot")


def run_once(features_fn) -> str | None:
    """Cloud round: one step on the latest closed 15m gold bar."""
    if CANCELLED:
        return None
    s = state()
    if not s["on"]:
        return None
    try:
        f = features_fn(SYMBOL, TF)
        r = f.iloc[-1]
        trend = 1 if r["close"] > r["ema20"] > r["ema50"] else -1 if r["close"] < r["ema20"] < r["ema50"] else 0
        ev = step(s, float(r["close"]), trend, float(r["atr"]), clock.now())
        save(s)
        return ev
    except Exception:
        log.warning("side robot failed\n%s", traceback.format_exc())
        return None
