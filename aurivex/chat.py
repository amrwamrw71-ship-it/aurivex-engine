"""In-app chat (شات المراسلة): the alerts arrive as messages, and the owner can ask in plain Arabic.

answer(text) understands: market groups (الذهب، الفوركس، الكريبتو، الميم، المؤشرات), a market's
name (بيتكوين، يورو/دولار ...), «إشارات»، «تقرير»، «مخاطري»، «عملات جديدة»، «تشغيل/إيقاف»، «مساعدة».
Each reply is text plus optional cards the UI draws (signal cards, market cards). No AI model is
needed: everything comes from the engine's own numbers, so answers are instant and free."""
from __future__ import annotations

from . import clock, db, settings
from .config import INSTRUMENT_MAP, WATCH_GROUPS

LOG_KEY = "chat_log"
GROUPS = {"الذهب": "gold", "ذهب": "gold", "المعادن": "gold", "الفوركس": "forex", "فوركس": "forex", "العملات": "forex",
          "الكريبتو": "crypto", "كريبتو": "crypto", "المشفرة": "crypto", "الميم": "meme", "ميم": "meme",
          "المؤشرات": "indices", "مؤشرات": "indices", "الأسهم": "indices", "الكل": "all", "كل الأسواق": "all"}
HELP = ("أنا مساعد Aurivex. اكتب لي مثلاً:\n• الذهب، الفوركس، الكريبتو، الميم: أرتب لك الأسواق الأجهز\n"
        "• اسم سوق مثل «بيتكوين» أو «يورو/دولار»: وضعه الآن\n• إشارات: التوصيات النشطة\n• تقرير: الأداء الحقيقي\n"
        "• مخاطري: مخاطرتك الآن\n• عملات جديدة: نتيجة مراقب العملات\n• تشغيل أو إيقاف: الماسح")


def _log(role: str, text: str, cards: list | None = None) -> dict:
    msg = {"role": role, "ts": clock.now(), "text": text, "cards": cards or []}
    log = (db.kv_get(LOG_KEY, []) or []) + [msg]
    db.kv_set(LOG_KEY, log[-200:])
    return msg


def _market_card(x: dict) -> dict:
    return {"type": "market", "symbol": x["symbol"], "name_ar": x.get("name_ar"), "price": x.get("price"),
            "chg": x.get("change_pct"), "ready": x.get("readiness"), "bias": x.get("bias"),
            "label": x.get("label"), "why": (x.get("why") or [])[:3], "signals": [s["id"] for s in x.get("signals") or []]}


def _find_symbol(t: str) -> str | None:
    tl = t.lower().replace(" ", "")
    for sym, inst in INSTRUMENT_MAP.items():
        names = {sym.lower(), inst.name_ar.replace(" ", ""), inst.name_en.lower().replace(" ", ""),
                 inst.name_ar.replace(" ", "").replace("/", "")}
        if any(n and n in tl for n in names):
            return sym
    return None


def answer(text: str, user_id: int | None = None) -> list[dict]:
    from . import paper, watch
    t = (text or "").strip()
    out = [_log("me", t)]
    low = t.replace("؟", "").replace("?", "").strip()
    if not low or low in ("مساعدة", "help", "اوامر", "أوامر", "start"):
        out.append(_log("bot", HELP))
        return out
    if any(w in low for w in ("إشارات", "اشارات", "توصيات", "signals")):
        act = watch.signal_rows("WHERE status='ACTIVE'", limit=12)
        out.append(_log("bot", f"التوصيات النشطة الآن: {len(act)}" if act else
                        "لا توجد توصية نشطة الآن. الماسح يعمل، وسأرسل لك فور ظهور فرصة تجتاز كل الفحوص.",
                        [{"type": "signal", "id": s["id"]} for s in act]))
        return out
    if any(w in low for w in ("تقرير", "الأداء", "report")):
        out.append(_log("bot", watch.report_text()))
        return out
    if any(w in low for w in ("مخاطري", "مخاطرة", "risk")):
        r = paper.risk_state(user_id or 1)
        out.append(_log("bot", f"مخاطرة صفقاتك المفتوحة {r['open_risk_pct']}% من {r['max_open_risk_pct']}%، "
                                f"وخسارة اليوم {r['day_loss_pct']}% من {r['daily_limit_pct']}%."
                                + (" وصلت حد اليوم: لا صفقات جديدة حتى الغد." if r["daily_blocked"] else "")))
        return out
    if "عملات جديدة" in low or "جديدة" in low:
        from . import newcoins
        res = newcoins.last()
        rows = res.get("rows", [])[:6]
        if not rows:
            out.append(_log("bot", "لم يكتمل أول فحص للعملات الجديدة بعد. افتح صفحة «العملات الجديدة» واضغط «افحص الآن»."))
        else:
            out.append(_log("bot", "آخر فحص للعملات الجديدة:\n" + "\n".join(
                f"• {r['base']}: {r['verdict_ar']} ({r['score']}/100){' ✓ داخل النظام' if r.get('added') else ''}" for r in rows)))
        return out
    if low in ("تشغيل", "شغل", "on"):
        settings.update({"scanner_on": True})
        out.append(_log("bot", "▶️ شغّلت الماسح."))
        return out
    if low in ("إيقاف", "ايقاف", "وقف", "off"):
        settings.update({"scanner_on": False})
        out.append(_log("bot", "⏸ أوقفت الماسح. أرسل «تشغيل» متى شئت."))
        return out
    for word, g in GROUPS.items():
        if word in low:
            res = watch.watch(g)
            items = res["items"][:5]
            n = sum(len(x.get("signals") or []) for x in res["items"])
            out.append(_log("bot", f"{WATCH_GROUPS[g]['name_ar']}: " + (f"فيها {n} توصية نشطة." if n else "لا توصية نشطة الآن، وهذا ترتيب الأجهز:"),
                            [_market_card(x) for x in items]))
            return out
    sym = _find_symbol(low)
    if sym:
        inst = INSTRUMENT_MAP[sym]
        grp = next((g for g, v in WATCH_GROUPS.items() if g != "all" and (sym in v.get("symbols", []) or
                                                                          inst.asset_class in (v.get("classes") or []))), "all")
        res = watch.watch(grp)
        x = next((i for i in res["items"] if i["symbol"] == sym), None)
        if x:
            out.append(_log("bot", f"وضع {inst.name_ar} الآن:", [_market_card(x)]))
            return out
    out.append(_log("bot", "لم أفهم تماماً. " + HELP))
    return out


def history(limit: int = 80) -> list[dict]:
    return (db.kv_get(LOG_KEY, []) or [])[-limit:]
