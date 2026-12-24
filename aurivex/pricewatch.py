"""Price watcher: every ~20 s, checks the live price of markets that have an ACTIVE signal and
sends the "get ready" (approaching the entry) and "enter now" (inside the entry zone) alerts.

Signals are published at the close of a bar with an entry zone of +/-0.1 ATR around the close.
When price drifts away and comes back, the owner gets:  ⏳ استعد  ->  ✅ ادخل الآن.
Each alert fires once per approach (it re-arms only after price moves well away again), and
nothing fires for a signal older than its validity window.
"""
from __future__ import annotations

import logging
import threading
import time

from . import clock, db, notify, settings
from .config import MIN_RR, INSTRUMENT_MAP
from .data.providers import last_price

log = logging.getLogger("aurivex.pricewatch")
INTERVAL = 20
_ticks = 0
STATE_KEY = "pricewatch_state"
_stop = threading.Event()
_thread: threading.Thread | None = None
last_prices: dict[str, dict] = {}


def zone_atr(sig: dict) -> float:
    z = sig.get("entry_zone") or [sig["entry"], sig["entry"]]
    w = abs(z[1] - z[0])
    return w / 0.2 if w > 0 else abs(sig["entry"] - sig["stop"]) / 2


def classify(sig: dict, price: float, approach_atr: float) -> str:
    """'in_zone' | 'near' | 'far' | 'invalid' (price already beyond the stop)."""
    d = sig["direction"]
    if (d == 1 and price <= sig["stop"]) or (d == -1 and price >= sig["stop"]):
        return "invalid"
    z = sig["entry_zone"]
    if z[0] <= price <= z[1]:
        return "in_zone"
    dist = min(abs(price - z[0]), abs(price - z[1]))
    return "near" if dist <= approach_atr * zone_atr(sig) else "far"


def halfway(sig: dict, price: float) -> bool:
    """Price has covered half the way from entry to target: time to protect the trade."""
    d = sig["direction"]
    return (price - sig["entry"]) * d >= 0.5 * abs(sig["target"] - sig["entry"])


def step(sig: dict, price: float, st: dict, approach_atr: float) -> tuple[str | None, dict]:
    """Pure state machine (unit-tested). Returns (alert to send or None, new state)."""
    if st.get("entries") and not st.get("manage_sent") and halfway(sig, price):
        st["manage_sent"] = True
        st["cls"] = classify(sig, price, approach_atr)
        return "manage", st
    cls = classify(sig, price, approach_atr)
    prev = st.get("cls")
    alert = None
    if cls == "invalid" and not st.get("entries") and not st.get("cancel_sent"):
        st["cancel_sent"] = True  # price broke the stop before anyone could enter: the idea is void
        st["cls"] = cls
        return "cancel", st
    if cls == "in_zone" and prev not in ("in_zone", None) and st.get("entries", 0) < 3:
        alert = "in_zone"
        st["entries"] = st.get("entries", 0) + 1
    elif cls == "near" and prev == "far" and not st.get("near_sent"):
        alert = "approach"
        st["near_sent"] = True
    if cls == "far":
        st["near_sent"] = False  # re-arm after moving well away
    st["cls"] = cls
    return alert, st


def check_once() -> None:
    from . import cloudhost
    if cloudhost.standby():
        return
    from .watch import signal_rows
    s = settings.get()
    active = signal_rows("WHERE status='ACTIVE'", limit=200)
    state = db.kv_get(STATE_KEY, {}) or {}
    live_ids = {x["id"] for x in active}
    state = {k: v for k, v in state.items() if k in live_ids}
    prices: dict[str, float | None] = {}
    for sig in active:
        sym = sig["symbol"]
        if sym not in prices:
            prices[sym] = last_price(INSTRUMENT_MAP[sym])
            if prices[sym] is not None:
                last_prices[sym] = {"price": prices[sym], "ts": clock.now()}
        px = prices[sym]
        if sig.get("profile") == "scalp":
            continue        # entered by the robot at once and managed by its own rules, on another price feed
        if px is None or not sig.get("entry_zone"):
            continue
        if (sig.get("rr") or 0) < MIN_RR and sig.get("profile") != "high_acc":
            continue  # published before the reward >= risk rule: never prompt an entry for it
        if s.get("confirm_entry", True) and classify(sig, px, s["approach_atr"]) == "in_zone" \
                and not (state.get(sig["id"]) or {}).get("entries"):
            from .extras import confirmed
            if not confirmed(sig):
                continue  # in the zone, but wait for a 5-minute candle that closes our way
        alert, state[sig["id"]] = step(sig, px, state.get(sig["id"], {}), s["approach_atr"])
        if alert == "approach":
            notify.approach(sig, px)
        elif alert == "in_zone":
            notify.in_zone(sig, px)
        elif alert == "manage":
            notify.manage(sig, px)
        elif alert == "cancel":
            notify.cancel(sig, px)
    db.kv_set(STATE_KEY, state)
    maybe_daily_brief()
    from . import extras
    try:
        pas = extras.price_alerts()
        if pas:
            for a in pas:
                if a["symbol"] not in prices and a["symbol"] in INSTRUMENT_MAP:
                    prices[a["symbol"]] = last_price(INSTRUMENT_MAP[a["symbol"]])
            extras.check_price_alerts({k: v for k, v in prices.items() if v is not None})
    except Exception:
        log.debug("price alerts failed", exc_info=True)
    global _ticks
    _ticks += 1
    extras.tick(_ticks)


def fear_greed() -> dict | None:
    """Crypto Fear & Greed index (alternative.me, free, no key)."""
    try:
        import httpx
        d = httpx.get("https://api.alternative.me/fng/?limit=1", timeout=10).json()["data"][0]
        return {"value": int(d["value"]), "label": d["value_classification"]}
    except Exception:
        return None


FG_AR = {"Extreme Fear": "خوف شديد", "Fear": "خوف", "Neutral": "محايد", "Greed": "طمع", "Extreme Greed": "طمع شديد"}


def maybe_daily_brief() -> None:
    """Once a day at 06:00 UTC (09:00 in Riyadh/Sana'a): the morning brief on Telegram."""
    import time as _t
    now = clock.now()
    day = _t.strftime("%Y-%m-%d", _t.gmtime(now))
    if _t.gmtime(now).tm_hour < 6 or db.kv_get("brief_day") == day:
        return
    db.kv_set("brief_day", day)
    from . import calendar, watch
    lines = ["☀️ صباح الخير من Aurivex: ملخص اليوم"]
    try:
        allw = watch.watch("all")["items"][:5]
        lines.append("الأسواق الأجهز الآن:")
        for x in allw:
            side = {1: "ميل للشراء", -1: "ميل للبيع", 0: "بلا ميل"}[x["bias"]]
            lines.append(f"• {x['name_ar']}: {x['readiness']}/10، {side}")
    except Exception:
        pass
    act = watch.signal_rows("WHERE status='ACTIVE'")
    lines.append(f"الإشارات النشطة: {len(act)}")
    try:
        ev = [e for e in calendar.upcoming(hours=24, min_impact="High") if e["minutes"] >= 0][:5]
        if ev:
            lines.append("أخبار قوية اليوم (لا دخول قبلها بساعة):")
            lines += [f"• {e['title_ar']} ({e['currency_ar']}) بعد {e['minutes'] // 60} س {e['minutes'] % 60} د" for e in ev]
    except Exception:
        pass
    fg = fear_greed()
    if fg:
        lines.append(f"مزاج الكريبتو: {fg['value']}/100 ({FG_AR.get(fg['label'], fg['label'])})")
    tr = watch.track_record()
    if tr["n"]:
        lines.append(f"السجل المختوم: {tr['n']} إشارة مغلقة، فوز {tr['win_rate']:.0%}، التوقع {tr['expectancy']:+.2f}R")
    notify.push("brief", "☀️ ملخص Aurivex اليومي", "\n".join(lines[1:]))


def _loop() -> None:
    while not _stop.is_set():
        try:
            check_once()
        except Exception:
            log.warning("price watch failed", exc_info=True)
        _stop.wait(INTERVAL)


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="aurivex-pricewatch", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
