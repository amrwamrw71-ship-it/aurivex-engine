"""Watch ("رصد"): one call that ranks a group of markets (gold, forex, crypto, meme, ...) by how
ready they are, with a plain Arabic explanation, the validated strategies, and any approved
signal (each with its Time Machine odds). Also the plain-text report used by the CLI/plugin.

Nothing here invents a trade: a market's "readiness" is a ranking of conditions, and only
approved signals (validated strategy + agent vote, sealed in the ledger) carry entries/stops.
"""
from __future__ import annotations

import json

from . import clock, db, engine, ledger
from .config import INSTRUMENT_MAP, WATCH_GROUPS, group_symbols
from .quant import timemachine
from .quant.metrics import summarize
from .strategies import STRATEGIES

GRADE_PTS = {"A": 1.5, "B": 1.0, "C": 0.5}


def signal_rows(where: str, args: tuple = (), limit: int = 100) -> list[dict]:
    rows = db.q(f"SELECT * FROM signals {where} ORDER BY published_at DESC LIMIT ?", args + (limit,))
    out = []
    for r in rows:
        d = json.loads(r.pop("data"))
        d.update({k: r[k] for k in ("status", "closed_at", "exit_price", "r_result", "outcome", "ledger_hash")})
        from .risk import quality
        d["quality"] = quality(d)
        out.append(d)
    return out


def time_machine_for(sig: dict) -> dict | None:
    """Time Machine odds for a signal (stored at publish time; computed on demand for old ones)."""
    if sig.get("timemachine"):
        return sig["timemachine"]
    try:
        f = engine.features(sig["symbol"], sig["timeframe"], max_age=600)
        return timemachine.run(f, int(sig["direction"]), float(sig["entry"]), float(sig["stop"]),
                               float(sig["target"]), max_bars=int(sig.get("expires_bars", 48)))
    except Exception:
        return None


def _readiness(w: dict, validated: list[dict], active: int) -> tuple[float, int, list[str]]:
    """Score 0..10, a bias (+1 buy side, -1 sell side, 0 none) and Arabic reasons."""
    st = w.get("status", "unknown")
    if st in ("closed", "unknown"):
        return 0.0, 0, list(w.get("reasons") or ["لا توجد بيانات كافية الآن."])
    score = {"good": 5.0, "caution": 2.5, "bad": 0.5}.get(st, 0)
    why: list[str] = []
    trend, htf = int(w.get("trend", 0)), int(w.get("htf_trend", 0))
    bias = trend if trend and trend == htf else 0
    if bias:
        score += 1.5
        why.append(("الاتجاه صاعد" if bias == 1 else "الاتجاه هابط") + " على الإطارين الحالي والأعلى معاً.")
    elif trend and htf and trend != htf:
        why.append("الإطار الحالي يعاكس الإطار الأعلى، فالصورة غير محسومة.")
    elif w.get("regime") not in ("range", "quiet"):
        why.append("لا يوجد اتجاه واضح الآن.")
    adx = w.get("adx") or 0
    if adx >= 25:
        score += 0.8
        why.append(f"قوة الاتجاه جيدة (ADX = {adx:.0f}).")
    rsi = w.get("rsi")
    if rsi is not None:
        if rsi >= 75:
            why.append(f"تشبع شرائي (RSI = {rsi:.0f}): الشراء الآن متأخر.")
            score -= 0.5
        elif rsi <= 25:
            why.append(f"تشبع بيعي (RSI = {rsi:.0f}): البيع الآن متأخر.")
            score -= 0.5
    pts = sum(GRADE_PTS.get(v["grade"], 0) for v in validated)
    score += min(3.0, pts * 0.6)
    if validated:
        why.append(f"استراتيجيات اجتازت الاختبار الصارم على هذا السوق: {len(validated)}.")
    else:
        why.append("لا توجد استراتيجية مُثبتة على هذا السوق حتى الآن، فلن تظهر له إشارات.")
    if active:
        score += 2.0
        why.insert(0, f"إشارات معتمدة الآن: {active}.")
    return round(max(0.0, min(10.0, score)), 1), bias, (w.get("reasons") or [])[:2] + why


def watch(group: str, fresh: bool = False) -> dict:
    """Rank the markets of a group. fresh=True recomputes the weather now (CLI), otherwise uses
    the engine's background board (UI, never blocks)."""
    symbols = group_symbols(group)
    board = {x["symbol"]: x for x in engine.weather_board["items"]}
    vals = db.q("SELECT symbol, timeframe, strategy, grade, data FROM validations WHERE passed=1")
    by_sym: dict[str, list] = {}
    for v in vals:
        st = json.loads(v["data"])["stats"]
        by_sym.setdefault(v["symbol"], []).append({
            "tf": v["timeframe"], "strategy": v["strategy"], "strategy_ar": STRATEGIES[v["strategy"]].name_ar,
            "grade": v["grade"], "win_rate": st["win_rate"], "profit_factor": st["profit_factor"], "n": st["n"]})
    active = signal_rows("WHERE status='ACTIVE'", limit=300)
    items = []
    for sym in symbols:
        inst = INSTRUMENT_MAP[sym]
        w = board.get(sym)
        if fresh or not w:
            try:
                w = engine.weather(sym)
            except Exception as e:
                w = {"symbol": sym, "name_ar": inst.name_ar, "asset_class": inst.asset_class, "status": "unknown",
                     "label": "غير متاح", "reasons": [f"تعذّر جلب البيانات ({type(e).__name__})"]}
        validated = sorted(by_sym.get(sym, []), key=lambda v: (v["grade"], -v["win_rate"]))
        sigs = [s for s in active if s["symbol"] == sym]
        for s in sigs:
            s["timemachine"] = time_machine_for(s)
        score, bias, why = _readiness(w, validated, len(sigs))
        items.append({**w, "name_ar": inst.name_ar, "name_en": inst.name_en, "readiness": score, "bias": bias,
                      "why": why, "validated": validated, "signals": sigs})
    items.sort(key=lambda x: (-x["readiness"], -len(x["signals"]), -len(x["validated"]), x["symbol"]))
    return {"group": group, "name_ar": WATCH_GROUPS[group]["name_ar"], "items": items,
            "updated": engine.weather_board["updated"], "now": clock.now()}


def track_record() -> dict:
    closed = db.q("SELECT r_result FROM signals WHERE status IN ('COMPLETED','EXPIRED') ORDER BY closed_at")
    return summarize([c["r_result"] for c in closed])


# ----------------------------------------------------------------- plain-text output (CLI)
def _px(sym: str, v) -> str:
    if v is None:
        return "-"
    pip = INSTRUMENT_MAP[sym].pip
    dec = 0 if pip >= 1 else max(0, len(f"{pip:.10f}".rstrip("0").split(".")[1]))
    return f"{v:,.{dec}f}"


def format_watch(res: dict, top: int = 10) -> str:
    lines = [f"رصد: {res['name_ar']}  ({len(res['items'])} سوق)", ""]
    for i, x in enumerate(res["items"][:top], 1):
        side = {1: "ميل للشراء", -1: "ميل للبيع", 0: "بلا ميل"}[x["bias"]]
        lines.append(f"{i}. {x['name_ar']} ({x['symbol']})  الجاهزية {x['readiness']}/10  "
                     f"[{x.get('label', '-')}]  {side}  السعر {_px(x['symbol'], x.get('price'))}")
        for r in x["why"][:4]:
            lines.append(f"   - {r}")
        for s in x["signals"]:
            d = "شراء" if s["direction"] == 1 else "بيع"
            lines.append(f"   >> إشارة معتمدة: {d} {s['timeframe']} | دخول {_px(x['symbol'], s['entry'])} | "
                         f"وقف {_px(x['symbol'], s['stop'])} | هدف {_px(x['symbol'], s['target'])} | R:R {s['rr']}")
            tm = s.get("timemachine")
            if tm:
                wr = (s.get("stats") or {}).get("win_rate")
                edge = f" الاستراتيجية فازت تاريخياً {wr:.0%} مقابل أساس {tm['p_target']:.0%}." if wr is not None else ""
                lines.append(f"      آلة الزمن (الأساس، {tm['paths']} مسار): الهدف أولاً {tm['p_target']:.0%}، "
                             f"الوقف أولاً {tm['p_stop']:.0%}، نقطة التعادل {tm['breakeven']:.0%}.{edge} {tm['verdict']['ar']}")
        lines.append("")
    lines.append("تحليل آلي وليس نصيحة استثمارية. لا يوجد ضمان لأي نسبة ربح.")
    return "\n".join(lines)


def report_text() -> str:
    tr = track_record()
    v = ledger.verify()
    active = signal_rows("WHERE status='ACTIVE'")
    passed = db.q("SELECT symbol, timeframe, strategy, grade, data FROM validations WHERE passed=1")
    lines = ["تقرير Aurivex", "=" * 30,
             f"السجل المختوم: {'سليم' if v['ok'] else 'تالف!'} ({v['entries']} قيد)",
             f"الإشارات المغلقة: {tr['n']}  | نسبة الفوز {tr['win_rate']:.0%} "
             f"(المدى المحتمل {tr['wr_low']:.0%} إلى {tr['wr_high']:.0%})  | التوقع {tr['expectancy']:+.2f}R  "
             f"| معامل الربح {tr['profit_factor']:.2f}",
             f"الإشارات النشطة الآن: {len(active)}",
             f"الاستراتيجيات المُثبتة: {len(passed)}", ""]
    if tr["n"] < 100:
        lines.append(f"ملاحظة: الحكم الحقيقي يحتاج 100 إشارة مغلقة على الأقل. الموجود {tr['n']} فقط.")
    for s in active[:15]:
        d = "شراء" if s["direction"] == 1 else "بيع"
        lines.append(f"- {s['name_ar']} {s['timeframe']} {d}: دخول {_px(s['symbol'], s['entry'])} "
                     f"وقف {_px(s['symbol'], s['stop'])} هدف {_px(s['symbol'], s['target'])} (درجة {s['grade']})")
    top = sorted(passed, key=lambda r: -json.loads(r["data"])["stats"]["win_rate"])[:10]
    if top:
        lines += ["", "أفضل ما اجتاز المختبر (خارج العينة، بعد التكاليف):"]
        for r in top:
            st = json.loads(r["data"])["stats"]
            lines.append(f"- {INSTRUMENT_MAP[r['symbol']].name_ar} {r['timeframe']} «{STRATEGIES[r['strategy']].name_ar}»: "
                         f"فوز {st['win_rate']:.0%} في {st['n']} صفقة، معامل ربح {st['profit_factor']:.2f} (درجة {r['grade']})")
    lines += ["", "نتائج تاريخية وليست وعداً بالربح."]
    return "\n".join(lines)
