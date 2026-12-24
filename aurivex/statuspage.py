"""STATUS.md: a public, always-fresh page in the engine repo that shows the owner (on his phone, no login) that the
24/7 engine and the real MT5 link are alive. GitHub renders it at github.com/<owner>/aurivex-engine/blob/main/STATUS.md.

Public repo, so it shows NO money: no balance, no lot size, no profit, no account number, no password, no IP.
Only: is it running, is MT5 connected, is auto-execution on, how many trades are open (symbol + direction), and the
robot's last actions in words. Usage: python -m aurivex.statuspage <out.md>  (AURIVEX_DB points at the cloud db)."""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

ADEN = timezone(timedelta(hours=3))


def _t(ts) -> str:
    try:
        return datetime.fromtimestamp(float(ts), ADEN).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return "—"


def _ago(ts) -> str:
    try:
        m = int((time.time() - float(ts)) // 60)
    except (TypeError, ValueError):
        return ""
    if m < 1:
        return "الآن"
    if m < 60:
        return f"قبل {m} دقيقة"
    h = m // 60
    return f"قبل {h} ساعة" if h < 48 else f"قبل {h // 24} يوم"


def _mt5_logins() -> list[str]:
    """Logins of the linked MT5 accounts, main (first) account first. Used on the runner only, never printed."""
    try:
        from . import accounts, db
        accounts.init()
        out = []
        for r in db.q("SELECT secret FROM broker_accounts WHERE broker='mt5_cloud' AND secret IS NOT NULL ORDER BY id"):
            lg = "".join(ch for ch in str(accounts._open(r["secret"]).get("login") or "") if ch.isdigit())
            if lg and lg not in out:
                out.append(lg)
        return out
    except Exception:
        return []


def _bridge(login: str | None = None) -> dict:
    from . import mt5file
    d = mt5file.bridge_dir()
    if not d:
        return {}
    if login is None:
        logins = _mt5_logins()
        login = logins[0] if logins else None
    st = mt5file.FileBridge(mt5file.folder_for(login, d) if login else d).status()
    return st or {}


def _others() -> tuple[int, int]:
    """(other linked MT5 accounts, how many of them are connected now): counts only, public page."""
    logins = _mt5_logins()[1:]
    ok = 0
    for lg in logins:
        st = _bridge(lg)
        acc = st.get("account", {})
        ok += int(bool(st) and st.get("age", 1e9) < 60 and acc.get("connected") == "1" and acc.get("login") == lg)
    return len(logins), ok


def _clean(msg: str) -> str:
    """Exec-log words only: drop any number that looks like money/lots and any line break."""
    import re
    msg = (msg or "").replace("\n", " ").replace("|", "/")
    msg = re.sub(r"\$?\d+(\.\d+)?\s*(USC|USD|\$|لوت|وحدة)", "…", msg)
    return msg[:140]


def scorecard(db, now: float) -> list[str]:
    """Wins and losses of EVERY published signal (traded or not), so the owner sees the system's real strength.
    Counts and R only: no money."""
    out = ["## 📊 نتائج كل الإشارات (حتى التي لم تُفتح كصفقات)", ""]
    for label, since in (("آخر 24 ساعة", now - 86400), ("آخر 7 أيام", now - 7 * 86400), ("منذ البداية", 0)):
        rows = db.q("SELECT outcome, r_result FROM signals WHERE status!='ACTIVE' AND r_result IS NOT NULL AND closed_at>=?",
                    (since,))
        w = sum(1 for r in rows if r["outcome"] == "win")
        n = len(rows)
        if not n:
            out.append(f"- {label}: لا توجد إشارات مغلقة بعد")
            continue
        tot = sum(r["r_result"] for r in rows)
        out.append(f"- {label}: ✅ {w} رابحة · ❌ {n - w} خاسرة · نسبة الفوز {w / n:.0%} · المجموع {tot:+.1f}R")
    act = db.q1("SELECT COUNT(*) n FROM signals WHERE status='ACTIVE'")
    out += [f"- مفتوحة الآن (تنتظر النتيجة): {act['n'] if act else 0}",
            "- R = مقدار المخاطرة. +2R تعني ربح ضعف ما كنت ستخسره.", ""]
    out += by_strategy(db)
    return out


def by_strategy(db) -> list[str]:
    """All-time wins/losses per strategy (best first), so the owner sees which one is strongest. Counts and R only."""
    from . import daily3
    from .strategies import STRATEGIES
    plan = {"daily3_" + p["slot"]: f"الخطة اليومية: صفقة {p['ar']}" for p in daily3.PLAN}
    rows = db.q("SELECT strategy, outcome, r_result FROM signals WHERE status!='ACTIVE' AND r_result IS NOT NULL")
    if not rows:
        return []
    agg: dict = {}
    for r in rows:
        a = agg.setdefault(r["strategy"], [0, 0, 0.0])
        a[0] += r["outcome"] == "win"
        a[1] += 1
        a[2] += r["r_result"] or 0.0
    out = ["### حسب الاستراتيجية (منذ البداية، الأقوى أولاً)", ""]
    for k, (w, n, tot) in sorted(agg.items(), key=lambda kv: kv[1][2], reverse=True):
        base = k.removeprefix("scalp_")
        name = ("سكالبينج: " if base != k else "") + STRATEGIES[base].name_ar if base in STRATEGIES else plan.get(base, k)
        out.append(f"- {name}: ✅ {w} · ❌ {n - w} · فوز {w / n:.0%} · {tot:+.1f}R")
    return out + [""]


def monitoring(db, now: float) -> list[str]:
    """Last 24 h in counts: opportunities, rejections and why, executions, spread, slippage. No money (public page)."""
    from collections import Counter
    from . import brokerscan, daily3, forensics, scalper
    since = now - 86400
    pub = db.q("SELECT id, timeframe FROM signals WHERE published_at>=?", (since,))
    rej = db.q("SELECT data FROM no_trade WHERE created_at>=?", (since,))
    why = Counter(x for r in rej for x in forensics.reasons(forensics._j(r["data"])))
    opened = db.q("SELECT p.symbol, p.direction, p.entry, p.stop, s.entry + p.stop - s.stop AS want, b.mode FROM account_positions p JOIN broker_accounts b ON b.id=p.account_id "
                  "LEFT JOIN signals s ON s.id=p.signal_id WHERE p.opened_at>=?", (since,))
    failed = db.q("SELECT message FROM exec_log WHERE ts>=? AND ok=0 AND kind IN ('order','skip')", (since,))
    demo = sum(o["mode"] == "paper" for o in opened)
    out = ["## 🔎 المراقبة (آخر 24 ساعة)", "",
           f"- فرص فُحصت: {len(pub) + len(rej)} (بمعدل {(len(pub) + len(rej)) / 24:.1f} في الساعة) · نُشرت: {len(pub)} · رُفضت: {len(rej)}",
           f"- إشارات سكالبينج منشورة: {sum(p['timeframe'] in forensics.SCALP for p in pub)}",
           f"- صفقات فُتحت: تجريبية {demo} · حقيقية {len(opened) - demo} · لم تُنفذ أو تُخطيت: {len(failed)}"]
    if why:
        out.append("- أكثر أسباب الرفض: " + "، ".join(f"{k} ({n})" for k, n in why.most_common(4)))
    slip = sorted((o["entry"] - o["want"]) * o["direction"] / abs(o["want"] - o["stop"]) for o in opened if o["want"] and o["stop"] and o["want"] != o["stop"])
    if slip:
        out.append(f"- فرق سعر التنفيذ عن سعر الإشارة (وسيط): {slip[len(slip) // 2]:+.2f}R")
    sp = {k: sorted(x[1] for x in v["samples"]) for k, v in brokerscan.load_costs().items() if v.get("samples")}
    if sp:
        out.append("- السبريد المقاس عند الوسيط: " + "، ".join(f"{k} {v[len(v) // 2]:.3%}" for k, v in sorted(sp.items())[:14]))
    s = scalper.summary()
    out.append(f"- محرك السكالبينج: إعدادات مسموح لها بالتداول {s['trade_setups']}، تحت المراقبة {s['watch_setups']}، نتائج مراقبة {s['closed']} "
               f"(ربح {s['wins']}، المجموع {s['sum_r']:+.2f}R)")
    out += ["  - " + x for x in scalper.lines()]
    out.append("- خطة 3 صفقات في اليوم، صباح وظهر وعصر (على الحقيقي، وتُفتح فوق حد الثلاث صفقات):")
    out += ["  - " + x for x in daily3.lines()]
    return out + [""]


def render() -> str:
    from . import accounts, config, db
    db.init()
    accounts.init()
    now = time.time()
    lines = ["# 🟢 حالة روبوت Aurivex", "",
             f"آخر تحديث لهذه الصفحة: **{_t(now)}** بتوقيت اليمن/السعودية. تتحدث وحدها كل 5 دقائق تقريباً.", ""]
    br = _bridge()
    acc = br.get("account", {})
    if br:
        fresh = br.get("age", 1e9) < 60
        ok = fresh and acc.get("connected") == "1" and acc.get("login") not in (None, "", "0")
        lines += ["## منصة MT5 السحابية (Headway)", "",
                  f"- المنصة: {'✅ تعمل ومتصلة بحسابك الحقيقي' if ok else '⚠️ غير متصلة الآن (تُعاد تلقائياً)'}",
                  f"- التداول الآلي داخل المنصة: {'✅ مسموح' if acc.get('trade_allowed') == '1' else '⛔ غير مسموح'}",
                  f"- الصفقات المفتوحة الآن على الحساب: **{len(br.get('positions', []))}**"]
        for p in br.get("positions", [])[:10]:
            lines.append(f"  - {p.get('symbol')} {'🟢 شراء' if p.get('type') == '0' else '🔴 بيع'}"
                         f"{' (من الروبوت)' if p.get('magic') == '20261212' else ''}")
        n_other, n_ok = _others()
        if n_other:
            lines.append(f"- حسابات MT5 أخرى مربوطة بالسحابة (ممولة/إضافية): **{n_other}**، المتصل منها الآن: **{n_ok}**")
        lines.append("")
    else:
        lines += ["## منصة MT5 السحابية", "", "- المحرك يعمل ✅. تفاصيل المنصة الحية (الاتصال والصفقات المفتوحة) تظهر هنا من الدورة القادمة للمحرك.", ""]

    rows = db.q("SELECT * FROM broker_accounts WHERE broker IN ('mt5_cloud','mt5') ORDER BY id")
    if rows:
        lines += ["## حسابك في التطبيق", ""]
        for r in rows:
            a = accounts._row(r)
            real = accounts.real_status(a["user_id"]).get("enabled")
            lines += [f"- «{a['name']}»: الاتصال {'✅ جاهز' if a['status'] == 'ready' else '⏳ ' + str(a['status'])}"
                      f" · آخر تحقق {_ago(a.get('verified_at'))}",
                      f"- التنفيذ التلقائي: {'🟢 مفعّل: الروبوت يفتح الصفقات بنفسه' if a['auto_on'] else '⚪ مطفأ: الروبوت يرسل الإشارات فقط'}"
                      f" · التداول الحقيقي: {'مطفأ' if not real else 'مفعّل' if config.live_trading() else '🔒 مقفل (لا تُفتح صفقات حقيقية جديدة)'}",
                      f"- الحماية: مخاطرة {min(a['risk'].get('risk_pct', 1), accounts.LIVE_MAX_RISK_PCT):g}% كحد أقصى للصفقة، "
                      f"{accounts.LIVE_MAX_OPEN} صفقات مفتوحة كحد أقصى، والوقف والهدف محفوظان عند الوسيط.", ""]
        ids = tuple(r["id"] for r in rows)
        log = db.q(f"SELECT ts, kind, ok, message FROM exec_log WHERE account_id IN ({','.join('?' * len(ids))}) "
                   "ORDER BY id DESC LIMIT 8", ids)
        if log:
            lines += ["### آخر ما فعله الروبوت على حساب MT5", ""]
            lines += [f"- {_t(e['ts'])} · {'✅' if e['ok'] else '⏭️'} {_clean(e['message'])}" for e in log]
            lines.append("")

    sig = db.q("SELECT symbol, timeframe, direction, published_at, status FROM signals ORDER BY published_at DESC LIMIT 5")
    if sig:
        lines += ["## آخر الإشارات", ""]
        lines += [f"- {_t(s['published_at'])} · {s['symbol']} {s['timeframe'] or ''} "
                  f"{'شراء' if s['direction'] == 1 else 'بيع'} · {s['status']}" for s in sig]
        lines.append("")
    try:
        from . import growth
        lines += growth.status_lines()
    except Exception as e:
        lines += [f"تعذر حساب خطة النمو هذه المرة ({type(e).__name__}).", ""]
    try:
        lines += monitoring(db, now)
    except Exception as e:
        lines += [f"تعذر حساب المراقبة هذه المرة ({type(e).__name__}).", ""]
    lines += scorecard(db, now)
    try:
        from . import learning
        rep = db.kv_get("learn_report", {}) or {}
        lines += ["## 🧠 التعلم الذاتي للوكلاء", ""]
        if rep.get("at"):
            src = rep.get("sources") or {}
            lines += [f"- آخر جولة تعلم: **{_t(rep['at'])}** ({_ago(rep['at'])}) · تتكرر كل يوم تلقائياً",
                      f"- تعلّم من {rep.get('n', 0)} صفقة: حقيقية {src.get('live', 0)}، مرفوضة تمت متابعتها "
                      f"{src.get('shadow', 0)}، تاريخية {src.get('replay', 0)}",
                      f"- النتيجة: {'✅ اعتُمدت أوزان جديدة بعد نجاحها في اختبار على صفقات لم ترها' if rep.get('adopted') else '⏸️ بقيت الأوزان الحالية'}"]
            if rep.get("test_r_new") is not None:
                lines.append(f"- الاختبار: الحالية {rep['test_r_current']:+.2f}R مقابل الجديدة {rep['test_r_new']:+.2f}R لكل صفقة")
            g = ((rep.get("weights") or {}).get("global") or {})
            if g:
                top = sorted(g.items(), key=lambda x: -x[1])
                lines.append("- أقوى الوكلاء الآن: " + "، ".join(f"{learning.NAME_AR.get(a, a)} ×{m:.2f}" for a, m in top[:3]))
                lines.append("- أضعفهم الآن: " + "، ".join(f"{learning.NAME_AR.get(a, a)} ×{m:.2f}" for a, m in top[-3:]))
            if rep.get("paused"):
                lines.append(f"- استراتيجيات أُوقفت مؤقتاً بعد خسائر: {len(rep['paused'])}")
        else:
            lines.append("- أول جولة تعلم تبدأ خلال دورة المحرك القادمة.")
        lines += ["- التعلم يجعل الفريق أكثر تشدداً فقط، وحراس الأمان لا يتغيرون.", ""]
    except Exception:
        pass
    lines += ["---", "Aurivex لا يضمن الربح. لإيقاف التنفيذ: التطبيق ← الحسابات ← أطفئ «تنفيذ تلقائي»."]
    return "\n".join(lines) + "\n"


def main(out: str) -> int:
    try:
        text = render()
    except Exception as e:     # never break the engine loop for a status page
        text = f"# حالة روبوت Aurivex\n\nتعذر تحديث الصفحة هذه المرة ({type(e).__name__}).\n"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "STATUS.md"))
