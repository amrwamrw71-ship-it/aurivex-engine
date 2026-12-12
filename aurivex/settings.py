"""App switches (on/off) stored in the local database: the scanner, each market group, each
strategy, and each kind of alert. One shared settings object for the whole app (this computer)."""
from __future__ import annotations

import copy

from . import db
from .config import INSTRUMENTS, WATCH_GROUPS, group_symbols

KEY = "app_settings"
SCAN_GROUPS = [g for g in WATCH_GROUPS if g != "all"]

ALERT_KINDS = {
    "new_signal": "إشارة جديدة (كل التفاصيل)",
    "approach": "«استعد»: السعر يقترب من الدخول",
    "in_zone": "«ادخل الآن»: السعر داخل منطقة الدخول",
    "outcome": "نتيجة الصفقة (هدف أو وقف)",
    "news": "تحذير قبل الأخبار القوية",
    "manage": "TP1: أغلق النصف وانقل الوقف إلى الدخول",
    "cancel": "إلغاء التوصية إذا بطلت شروطها قبل الدخول",
    "brief": "الملخص اليومي صباحاً (الأسواق الأجهز، الأخبار، مزاج الكريبتو)",
    "health": "تنبيه عند أي عطل (تيليجرام، مصادر البيانات، الماسح السحابي)",
    "session": "قبل افتتاح جلستي لندن ونيويورك بربع ساعة",
    "spike": "حجم تداول مفاجئ وضخ أو تفريغ في الكريبتو والميم",
    "price": "تنبيهات السعر التي تضعها من الشارت",
    "trade": "صفقات الروبوت: دخول، إدارة الوقف، إغلاق",
    "skip": "لماذا لم يدخل الروبوت (مرة لكل سوق كل 6 ساعات)",
    "system": "رسائل النظام (حسابات، ربط، تغييرات من الجوال)",
}


def defaults() -> dict:
    from .strategies import STRATEGIES
    return {
        "scanner_on": True,
        "robot_on": True,         # the robot places DEMO orders on accounts with auto on (real ones need the real switch)
        "ntfy_push": False,       # also push every alert to the ntfy app (arrives with Aurivex closed)
        "groups": {g: True for g in SCAN_GROUPS},
        "styles": {"scalp": True, "day": True, "swing": True},
        "strategies": {k: True for k in STRATEGIES},
        "alerts": {k: True for k in ALERT_KINDS},
        "sound": True,
        "approach_atr": 0.6,     # "get ready" when price is within this many ATRs of the entry
        "min_grade": "C",        # publish only signals whose strategy grade is at least this
        "balance": 1000.0,       # account size used for the suggested lot in every alert
        "risk_pct": 1.0,         # % of the balance lost if the stop is hit
        "min_quality": 0,        # send only signals with a quality score at least this (0 = all that pass)
        "daily_loss_pct": 3.0,   # stop taking trades for the day after losing this % of the balance
        "max_open_risk_pct": 3.0,  # total risk of all open trades together
        "risk_by_quality": True,  # A/80+ full risk, 65+ three quarters, below half
        "confirm_entry": True,    # «ادخل الآن» only after a 5-minute candle closes in the trade's direction
        "quiet": {"on": False, "from": 23, "to": 7, "tz": 3},  # silent alerts at night (except «ادخل الآن»)
        "profile": {"risk": "balanced", "exp": "new"},  # trader profile chosen in the settings
    }


def get() -> dict:
    base = defaults()
    saved = db.kv_get(KEY, {}) or {}
    for k, v in saved.items():
        if k == "profile" and isinstance(v, dict):
            base[k].update({kk: v[kk] for kk in ("risk", "exp") if kk in v})
        elif k == "quiet" and isinstance(v, dict):
            base[k].update({kk: v[kk] for kk in ("on", "from", "to", "tz") if kk in v})
        elif isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k].update({kk: bool(vv) for kk, vv in v.items() if kk in base[k]})
        elif k in base:
            base[k] = v
    return base


def update(patch: dict) -> dict:
    cur = get()
    for k, v in (patch or {}).items():
        if k not in cur:
            continue
        if k == "profile" and isinstance(v, dict):
            cur["profile"].update({kk: str(vv)[:12] for kk, vv in v.items() if kk in ("risk", "exp")})
            continue
        if k == "quiet" and isinstance(v, dict):
            q = cur["quiet"]
            if "on" in v:
                q["on"] = bool(v["on"])
            for kk, lo, hi in (("from", 0, 23), ("to", 0, 23), ("tz", -12, 14)):
                if kk in v:
                    q[kk] = int(min(hi, max(lo, float(v[kk]))))
        elif k in ("risk_by_quality", "confirm_entry"):
            cur[k] = bool(v)
        elif isinstance(cur[k], dict) and isinstance(v, dict):
            cur[k].update({kk: bool(vv) for kk, vv in v.items() if kk in cur[k]})
        elif k in ("scanner_on", "sound", "robot_on", "ntfy_push"):
            cur[k] = bool(v)
        elif k == "approach_atr":
            cur[k] = min(3.0, max(0.1, float(v)))
        elif k == "balance":
            cur[k] = min(1e9, max(10.0, float(v)))
        elif k == "risk_pct":
            cur[k] = min(5.0, max(0.1, float(v)))
        elif k == "min_quality":
            cur[k] = int(min(95, max(0, float(v))))
        elif k in ("daily_loss_pct", "max_open_risk_pct"):
            cur[k] = min(20.0, max(0.5, float(v)))
        elif k == "min_grade" and v in ("A", "B", "C"):
            cur[k] = v
    db.kv_set(KEY, cur)
    return cur


def enabled_symbols(s: dict | None = None) -> set[str]:
    s = s or get()
    out: set[str] = set()
    for g, on in s["groups"].items():
        if on:
            out |= set(group_symbols(g))
    return out


def style_allows(tf: str, s: dict) -> bool:
    from .config import STYLE_TFS
    styles = s.get("styles") or {}
    owners = [st for st, tfs in STYLE_TFS.items() if tf in tfs]
    return not owners or any(styles.get(st, True) for st in owners)


def scan_allowed(symbol: str, strategy: str, grade: str, s: dict | None = None, tf: str | None = None) -> bool:
    s = s or get()
    if tf and not style_allows(tf, s):
        return False
    if not s["scanner_on"] or symbol not in enabled_symbols(s):
        return False
    if not s["strategies"].get(strategy, True):
        return False
    return "ABC".index(grade) <= "ABC".index(s["min_grade"]) if grade in "ABC" else False


def all_symbols() -> list[str]:
    return [i.symbol for i in INSTRUMENTS]


def snapshot() -> dict:
    return copy.deepcopy(get())
