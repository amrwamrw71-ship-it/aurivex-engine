"""Roadmap batch (v1.4): the remaining "next" and "later" items of the in-app roadmap.

- daily support/resistance levels for every signal card
- entry confirmation candle before «ادخل الآن»
- risk by quality (A full, B 3/4, C half)
- London/New York session-open alerts (gold), quiet hours, alert markets per phone
- volume-spike and pump-and-dump warnings (crypto/meme)
- manual price alerts set from the chart
- weekly strategy-mistakes report, monthly strategy comparison, correlation matrix, gold COT report
All analysis only. Nothing here places an order.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import time

import httpx
import numpy as np

from . import clock, db

log = logging.getLogger("aurivex.extras")
UA = {"User-Agent": "Aurivex/1.4 (private research)"}


# ------------------------------------------------------------------ levels + confirmation
def day_levels(symbol: str) -> dict | None:
    """Yesterday's high/low/close and the classic pivots: the nearest obstacles before the target."""
    try:
        from .data.market import get_bars
        d = get_bars(symbol, "1d")
        if d is None or len(d) < 3:
            return None
        y = d.iloc[-2]
        h, lo, c = float(y["high"]), float(y["low"]), float(y["close"])
        p = (h + lo + c) / 3
        return {"pdh": h, "pdl": lo, "pivot": p, "r1": 2 * p - lo, "s1": 2 * p - h, "r2": p + (h - lo), "s2": p - (h - lo)}
    except Exception:
        return None


def obstacle(sig: dict, lv: dict | None) -> dict | None:
    """The first daily level standing between the entry and TP2 (if any)."""
    if not lv:
        return None
    d, e, t = sig["direction"], sig["entry"], sig.get("tp2", sig["target"])
    names = {"pdh": "قمة أمس", "pdl": "قاع أمس", "pivot": "المحور اليومي", "r1": "مقاومة R1", "s1": "دعم S1", "r2": "مقاومة R2", "s2": "دعم S2"}
    inside = [(k, v) for k, v in lv.items() if (v - e) * d > 0 and (t - v) * d > 0]
    if not inside:
        return None
    k, v = min(inside, key=lambda kv: abs(kv[1] - e))
    return {"name": names[k], "price": v, "share": abs(v - e) / abs(t - e) if t != e else 0}


def confirmed(sig: dict) -> bool:
    """Entry confirmation: the last CLOSED 5-minute candle closes in the trade's direction."""
    try:
        from .data.market import get_bars
        df = get_bars(sig["symbol"], "5m")
        if df is None or len(df) < 3:
            return True   # no data: do not block the alert
        c = df.iloc[-2]
        return (float(c["close"]) - float(c["open"])) * sig["direction"] > 0
    except Exception:
        return True


def quality_factor(sig: dict) -> float:
    q = (sig.get("quality") or {}).get("score")
    if q is None:
        q = {"A": 85, "B": 70, "C": 55}.get(sig.get("grade"), 60)
    return 1.0 if q >= 80 else 0.75 if q >= 65 else 0.5


# ------------------------------------------------------------------ sessions, quiet hours, routing
def session_alert(now_utc: dt.datetime | None = None) -> str | None:
    """London opens 08:00 UK, New York 09:30 ET: warn 15 minutes before (weekdays). Uses fixed UTC
    windows for winter time (07:45 and 14:15 UTC); good enough for a heads-up."""
    n = now_utc or dt.datetime.fromtimestamp(clock.now(), dt.timezone.utc)
    if n.weekday() >= 5:
        return None
    hm = n.hour * 60 + n.minute
    if 7 * 60 + 45 <= hm < 7 * 60 + 50:
        return "london"
    if 14 * 60 + 15 <= hm < 14 * 60 + 20:
        return "newyork"
    return None


def maybe_session_alert() -> None:
    from . import notify
    k = session_alert()
    if not k:
        return
    key = f"session_sent:{k}:{dt.date.fromtimestamp(clock.now())}"
    if db.kv_get(key):
        return
    db.kv_set(key, True)
    title = "🔔 جلسة لندن تفتح بعد 15 دقيقة" if k == "london" else "🔔 جلسة نيويورك تفتح بعد 15 دقيقة"
    notify.push("session", title, "أقوى حركة للذهب والفوركس عادة في الساعة الأولى. انتبه للتوصيات والأخبار.", "XAUUSD")


def quiet_now(s: dict | None = None) -> bool:
    from . import settings
    s = s or settings.get()
    q = s.get("quiet") or {}
    if not q.get("on"):
        return False
    tz = float(q.get("tz", 3))
    h = (dt.datetime.fromtimestamp(clock.now(), dt.timezone.utc) + dt.timedelta(hours=tz)).hour
    a, b = int(q.get("from", 23)), int(q.get("to", 7))
    return (a <= h or h < b) if a > b else (a <= h < b)


def group_of(symbol: str | None) -> str | None:
    if not symbol:
        return None
    from .config import INSTRUMENT_MAP
    i = INSTRUMENT_MAP.get(symbol)
    if not i:
        return "crypto"
    return {"metal": "gold", "forex": "forex", "crypto": "crypto", "meme": "meme"}.get(i.asset_class, "indices")


# ------------------------------------------------------------------ volume spikes + pump detection
def pump_check(closes: list[float], bars_per_day: int) -> dict | None:
    """Pure: a vertical rise (+35% in a day) is a pump; entering after it is gambling."""
    if len(closes) <= bars_per_day:
        return None
    chg = closes[-1] / closes[-1 - bars_per_day] - 1
    if chg >= 0.35:
        return {"chg": chg, "text": f"صعد {chg:.0%} خلال يوم: ضخ مفاجئ، والدخول الآن مقامرة"}
    if chg <= -0.30:
        return {"chg": chg, "text": f"هبط {abs(chg):.0%} خلال يوم: تفريغ حاد"}
    return None


def volume_spikes() -> list[dict]:
    """Every 10 minutes: followed crypto/meme coins whose last hour volume is 5x their usual hour."""
    from . import notify
    from .config import INSTRUMENTS
    from .data.market import get_bars
    out = []
    for i in INSTRUMENTS:
        if i.asset_class not in ("crypto", "meme"):
            continue
        try:
            df = get_bars(i.symbol, "1h")
            if df is None or len(df) < 60:
                continue
            v = df["volume"].astype(float).values
            med = float(np.median(v[-50:-2]))
            last = float(v[-2])
            if med > 0 and last >= 5 * med:
                key = f"spike:{i.symbol}"
                if time.time() - (db.kv_get(key, 0) or 0) < 6 * 3600:
                    continue
                db.kv_set(key, time.time())
                closes = df["close"].astype(float).tolist()
                pump = pump_check(closes, 24)
                chg = closes[-2] / closes[-3] - 1
                txt = f"حجم الساعة الأخيرة {last / med:.1f} ضعف المعتاد، والسعر {'+' if chg >= 0 else ''}{chg:.1%}."
                if pump:
                    txt += "\n⚠️ " + pump["text"] + "."
                notify.push("spike", f"📈 حجم مفاجئ | {i.name_ar}", txt + "\nلا توصية بعد: Aurivex ينتظر حتى تجتاز الفرصة كل الفحوص.", i.symbol)
                out.append({"symbol": i.symbol, "x": last / med})
        except Exception:
            continue
    return out


# ------------------------------------------------------------------ manual price alerts (from the chart)
PA_KEY = "price_alerts"


def price_alerts() -> list[dict]:
    return db.kv_get(PA_KEY, []) or []


def add_price_alert(symbol: str, price: float, note: str = "") -> dict:
    from .data.providers import last_price
    from .config import INSTRUMENT_MAP
    now = last_price(INSTRUMENT_MAP[symbol])
    a = {"id": int(time.time() * 1000), "symbol": symbol, "price": float(price), "note": note[:80],
         "dir": 1 if (now is None or price >= now) else -1, "created": clock.now()}
    db.kv_set(PA_KEY, (price_alerts() + [a])[-50:])
    return a


def remove_price_alert(aid: int) -> None:
    db.kv_set(PA_KEY, [a for a in price_alerts() if a["id"] != aid])


def check_price_alerts(prices: dict[str, float]) -> None:
    from . import notify
    from .config import INSTRUMENT_MAP
    left, hit = [], []
    for a in price_alerts():
        p = prices.get(a["symbol"])
        if p is not None and (p - a["price"]) * a["dir"] >= 0:
            hit.append((a, p))
        else:
            left.append(a)
    if not hit:
        return
    db.kv_set(PA_KEY, left)
    for a, p in hit:
        name = INSTRUMENT_MAP[a["symbol"]].name_ar if a["symbol"] in INSTRUMENT_MAP else a["symbol"]
        notify.push("price", f"🎯 تنبيه سعر | {name}", f"وصل السعر إلى {a['price']:g} (الآن {p:g}).{(' ' + a['note']) if a['note'] else ''}", a["symbol"])


# ------------------------------------------------------------------ reports
def strategy_report(days: int) -> dict:
    """Closed signals of the last N days by strategy: results, mistakes, what to change."""
    from .strategies import STRATEGIES
    since = clock.now() - days * 86400
    rows = db.q("SELECT symbol, timeframe, strategy, outcome, data FROM signals WHERE status!='ACTIVE' AND published_at>=?", (since,))
    by: dict[str, dict] = {}
    import json as _j
    for r in rows:
        d = _j.loads(r["data"])
        b = by.setdefault(r["strategy"], {"strategy": r["strategy"], "name_ar": STRATEGIES[r["strategy"]].name_ar if r["strategy"] in STRATEGIES else r["strategy"],
                                         "n": 0, "wins": 0, "r": 0.0, "losses_regime": {}, "markets": {}})
        b["n"] += 1
        rr = float(d.get("r_result") or (1.0 if r["outcome"] == "win" else -1.0))
        b["r"] += rr
        if r["outcome"] == "win":
            b["wins"] += 1
        else:
            reg = d.get("regime") or "—"
            b["losses_regime"][reg] = b["losses_regime"].get(reg, 0) + 1
        b["markets"][r["symbol"]] = b["markets"].get(r["symbol"], 0) + rr
    out = []
    for b in by.values():
        b["win_rate"] = b["wins"] / b["n"] if b["n"] else 0
        worst = min(b["markets"].items(), key=lambda kv: kv[1]) if b["markets"] else None
        tips = []
        if b["n"] >= 3 and b["r"] < 0:
            tips.append("نتيجتها سالبة في الفترة: يكفي أن تطفئها من «التشغيل والتنبيهات» حتى يعيد المختبر اختبارها.")
        if b["losses_regime"]:
            reg = max(b["losses_regime"].items(), key=lambda kv: kv[1])
            if reg[1] >= 2:
                tips.append(f"أغلب خسائرها في حالة السوق «{reg[0]}».")
        if worst and worst[1] < -1:
            tips.append(f"أسوأ سوق لها: {worst[0]} ({worst[1]:+.1f}R).")
        if not tips:
            tips.append("لا خطأ متكرر واضح.")
        b["tips"] = tips
        out.append(b)
    out.sort(key=lambda b: b["r"], reverse=True)
    total = sum(b["n"] for b in out)
    return {"days": days, "n": total, "total_r": sum(b["r"] for b in out), "strategies": out}


def weekly_report_push() -> None:
    from . import notify
    n = dt.datetime.fromtimestamp(clock.now(), dt.timezone.utc)
    key = f"weekly_report:{n.isocalendar()[0]}-{n.isocalendar()[1]}"
    if n.weekday() != 6 or n.hour < 8 or db.kv_get(key):
        return
    db.kv_set(key, True)
    rep = strategy_report(7)
    if not rep["n"]:
        body = "لم تُغلق توصيات هذا الأسبوع."
    else:
        body = f"{rep['n']} توصية مغلقة، الصافي {rep['total_r']:+.1f}R.\n" + "\n".join(
            f"• {b['name_ar']}: {b['n']} صفقة، فوز {b['win_rate']:.0%}، {b['r']:+.1f}R. {b['tips'][0]}" for b in rep["strategies"][:6])
    notify.push("brief", "🗓️ تقرير الأسبوع: أخطاء الاستراتيجيات", body)


CORE = ["XAUUSD", "XAGUSD", "EURUSD", "USDJPY", "NAS100", "US500", "BTCUSD", "ETHUSD", "WTI"]


def correlations(days: int = 60) -> dict:
    """Daily-return correlation of the main markets: two trades in correlated markets are one bet."""
    from .config import INSTRUMENT_MAP
    from .data.market import get_bars
    rets = {}
    for s in CORE:
        try:
            d = get_bars(s, "1d")
            c = d["close"].astype(float)
            c.index = c.index.normalize()
            rets[s] = c.pct_change().dropna().tail(days)
        except Exception:
            continue
    syms = list(rets)
    m = []
    for a in syms:
        row = []
        for b in syms:
            j = rets[a].to_frame("a").join(rets[b].to_frame("b"), how="inner")
            row.append(round(float(j["a"].corr(j["b"])), 2) if len(j) > 10 else None)
        m.append(row)
    return {"symbols": syms, "names": [INSTRUMENT_MAP[s].name_ar for s in syms], "matrix": m, "days": days}


COT_URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"


def gold_cot() -> dict:
    """CFTC Commitments of Traders (free public data): large speculators' net position in gold futures
    and where it sits in its 3-year range (COT index). Extremes often come before turns."""
    cache = db.kv_get("cot_gold")
    if cache and clock.now() - cache.get("ts", 0) < 12 * 3600:
        return cache
    try:
        r = httpx.get(COT_URL, params={"$where": "market_and_exchange_names like 'GOLD - COMMODITY EXCHANGE%'",
                                       "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 160}, headers=UA, timeout=30)
        rows = r.json()
        net = [(x["report_date_as_yyyy_mm_dd"][:10], int(float(x["noncomm_positions_long_all"])) - int(float(x["noncomm_positions_short_all"]))) for x in rows]
        vals = [v for _, v in net]
        lo, hi = min(vals), max(vals)
        idx = round((vals[0] - lo) / (hi - lo) * 100) if hi > lo else 50
        verdict = ("مزدحم شراءً: الكبار مشترون بقوة، وارتداد الهبوط محتمل" if idx >= 85 else
                   "مزدحم بيعاً: نادر في الذهب، وارتداد الصعود محتمل" if idx <= 15 else "في المنتصف: لا ازدحام")
        out = {"ts": clock.now(), "date": net[0][0], "net": vals[0], "change": vals[0] - vals[1] if len(vals) > 1 else 0,
               "index": idx, "verdict": verdict, "history": net[:26][::-1]}
        db.kv_set("cot_gold", out)
        return out
    except Exception as e:
        return cache or {"error": type(e).__name__}


def tick(i: int) -> None:
    """Called by the price watcher every 20 s; spreads the slower jobs over time."""
    try:
        maybe_session_alert()
    except Exception:
        log.debug("session alert failed", exc_info=True)
    if i % 30 == 0:   # ~10 minutes
        try:
            volume_spikes()
        except Exception:
            log.debug("volume spikes failed", exc_info=True)
        try:
            weekly_report_push()
        except Exception:
            log.debug("weekly report failed", exc_info=True)


_ = math
