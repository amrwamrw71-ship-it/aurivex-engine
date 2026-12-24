"""The owner's growth plan (2026-12-24): cent account first, a funded account after strong results, then Binance and meme
coins. Shows where he stands from closed REAL trades only, and how the risked amount (so the lot) follows the balance.
It reads and reports; it never sends an order and never raises the risk percentage."""
from __future__ import annotations

import json

from . import accounts, clock, db

LIVE_FROM = 1798042320.0        # 2026-12-23 16:12 UTC: real trading opened on the rebuilt engine; older trades do not count
GATE = {"trades": 60, "days": 28, "exp_r": 0.05, "pf": 1.15, "dd_pct": 10.0}      # same gate as docs/SYSTEM.md
DAILY_GOAL_CENTS = 200.0        # the owner's wish, shown beside the real average; nothing trades more because of it
CENT = ("USC", "USX", "CENT")


def _main_account(user_id: int | None) -> dict | None:
    q = "SELECT * FROM broker_accounts WHERE mode='live'" + (" AND user_id=?" if user_id is not None else "") + " ORDER BY auto_on DESC, id"
    rows = [accounts._row(r) for r in db.q(q, (user_id,) if user_id is not None else ())]
    return next((a for a in rows if not a["prop"].get("enabled")), None)


def _stats(acc_id: int, balance: float) -> dict:
    from .riskengine import drawdown_pct
    rows = db.q("SELECT r, pnl, closed_at FROM account_positions WHERE account_id=? AND opened_at>=? AND status!='OPEN' AND r IS NOT NULL "
                "AND pnl IS NOT NULL ORDER BY closed_at", (acc_id, LIVE_FROM))
    rs = [x["r"] for x in rows]
    win, loss = sum(r for r in rs if r > 0), -sum(r for r in rs if r < 0)
    n = len(rs)
    return {"trades": n, "wins": sum(r > 0 for r in rs), "win_rate": sum(r > 0 for r in rs) / n if n else None, "sum_r": round(sum(rs), 2),
            "exp_r": round(sum(rs) / n, 3) if n else None, "pf": round(win / loss, 2) if loss else None, "no_loss": bool(n and not loss),
            "pnl": round(sum(x["pnl"] for x in rows), 2),
            "dd_pct": round(drawdown_pct(balance, [(x["closed_at"], x["pnl"]) for x in rows]), 1) if balance else None}


def _checks(s: dict, days: float) -> list[dict]:
    n = s["trades"]
    return [
        {"t": "صفقات حقيقية مغلقة", "now": str(n), "need": str(GATE["trades"]), "ok": n >= GATE["trades"], "frac": min(1.0, n / GATE["trades"])},
        {"t": "أيام تشغيل", "now": str(int(days)), "need": str(GATE["days"]), "ok": days >= GATE["days"], "frac": min(1.0, days / GATE["days"])},
        {"t": "متوسط نتيجة الصفقة", "now": f"\u2066{s['exp_r']:+.2f}R\u2069" if n else "—", "need": f"أكثر من \u2066+{GATE['exp_r']:.2f}R\u2069", "ok": bool(n) and s["exp_r"] > GATE["exp_r"]},
        {"t": "الأرباح مقابل الخسائر", "now": "بلا خسارة بعد" if s["no_loss"] else f"{s['pf']:.2f}" if s["pf"] is not None else "—", "need": f"أكثر من {GATE['pf']:.2f}",
         "ok": s["no_loss"] or (s["pf"] or 0) > GATE["pf"]},
        {"t": "أكبر نزول للحساب", "now": f"{s['dd_pct']:.1f}%" if s["dd_pct"] is not None else "—", "need": f"أقل من {GATE['dd_pct']:g}%", "ok": s["dd_pct"] is not None and s["dd_pct"] < GATE["dd_pct"]},
    ]


def plan(user_id: int | None = None) -> dict | None:
    """None when this person has no real account yet."""
    accounts.init()
    a = _main_account(user_id)
    if not a:
        return None
    bal = float(a.get("balance") or 0)
    rp = min(float(a["risk"]["risk_pct"]), accounts.LIVE_MAX_RISK_PCT)
    s = _stats(a["id"], bal)
    days = max(0.0, (clock.now() - LIVE_FROM) / 86400)
    checks = _checks(s, days)
    ready = all(c["ok"] for c in checks)
    funded = db.q("SELECT prop FROM broker_accounts WHERE mode='live' AND id!=? AND user_id=?", (a["id"], a["user_id"]))
    has_funded = any(json.loads(r["prop"] or "{}").get("enabled") for r in funded)
    base = bal - s["pnl"]                                   # the balance these trades started from (deposits are not profit)
    cent = str((a.get("info") or {}).get("currency") or "").upper() in CENT
    return {
        "account": a["name"], "unit": "سنت" if cent else "$", "balance": bal, "risk_pct": rp, "stats": s, "days": round(days, 1), "checks": checks, "ready": ready,
        "risk_now": round(bal * rp / 100, 2), "risk_start": round(base * rp / 100, 2), "growth_pct": round(s["pnl"] / base * 100, 1) if base > 0 else 0.0,
        "per_day": round(s["pnl"] / max(1.0, days), 2), "goal_day": DAILY_GOAL_CENTS if cent else None,
        "goal_pct": round(DAILY_GOAL_CENTS / bal * 100, 1) if cent and bal > 0 else None,
        "stages": [
            {"t": "حساب السنتات", "state": "done" if ready else "now", "d": "إثبات النتائج بصفقات حقيقية صغيرة، واللوت يكبر مع الرصيد."},
            {"t": "الحساب الممول", "state": "done" if has_funded else "next" if ready else "locked",
             "d": "مربوط ويعمل بقواعد الشركة." if has_funded else "يُفتح بعد نجاح كل الشروط أدناه. تشتريه أنت ثم تربطه من «إضافة حساب»."},
            {"t": "بايننس وعملات الميم", "state": "locked",
             "d": "بعد الممول. بايننس تمنع الاتصال من السحابة المجانية، ولا توجد حتى الآن طريقة سكالبينج رابحة للكريبتو بعد التكلفة."},
        ]}


def status_lines() -> list[str]:
    """Public page: counts, R and percentages only, never money."""
    p = plan()
    if not p:
        return []
    mark = {"done": "✅", "now": "🔵", "next": "🟢", "locked": "🔒"}
    s = p["stats"]
    out = ["## 🌱 خطة نمو الحساب", ""]
    out += [f"{i}. {mark[x['state']]} **{x['t']}**: {x['d']}" for i, x in enumerate(p["stages"], 1)]
    out += ["", f"- اللوت يُحسب من الرصيد قبل كل صفقة ({p['risk_pct']:g}%): يكبر مع الربح ويصغر مع الخسارة. حجم المخاطرة الآن مقارنة بالبداية: **{p['growth_pct']:+.1f}%**",
            f"- الصفقات الحقيقية منذ بدء الخطة: {s['trades']}" + (f"، نسبة الفوز {s['win_rate']:.0%}، المجموع {s['sum_r']:+.1f}R" if s["trades"] else ""), "",
            "### شروط الانتقال إلى الحساب الممول", ""]
    out += [f"- {'✅' if c['ok'] else '⏳'} {c['t']}: {c['now']} (المطلوب {c['need']})" for c in p["checks"]]
    return out + [""]
