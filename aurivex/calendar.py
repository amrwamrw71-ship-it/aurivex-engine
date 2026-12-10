"""Economic calendar (free weekly feed) -> stored events, Arabic titles, market mapping, news risk.

Source: Fair Economy weekly JSON feed (public, no key; personal use). Events are upserted into
SQLite, so history accumulates week after week even though the feed only covers the current week.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from datetime import datetime, timezone

import httpx

from . import clock, db
from .config import INSTRUMENTS, Instrument

log = logging.getLogger("aurivex.calendar")

FEEDS = [
    "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
    "https://nfs.faireconomy.media/ff_calendar_nextweek.json",  # published late in the week
]
REFRESH_SECONDS = 3 * 3600

# News-risk windows (minutes). Entries are blocked inside the high-impact window.
HIGH_BEFORE, HIGH_AFTER = 60, 30
MED_BEFORE, MED_AFTER = 20, 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, ts REAL, currency TEXT, impact TEXT, title TEXT,
  forecast TEXT, previous TEXT, updated_at REAL);
CREATE INDEX IF NOT EXISTS ix_events_ts ON events(ts);
"""

CURRENCY_AR = {"USD": "الدولار الأمريكي", "EUR": "اليورو", "GBP": "الجنيه الإسترليني", "JPY": "الين الياباني",
               "AUD": "الدولار الأسترالي", "CAD": "الدولار الكندي", "CHF": "الفرنك السويسري",
               "NZD": "الدولار النيوزيلندي", "CNY": "اليوان الصيني", "All": "كل الأسواق"}
IMPACT_AR = {"High": "قوي", "Medium": "متوسط", "Low": "ضعيف", "Holiday": "عطلة"}

# Arabic names for the most common events (longest match first). Unknown titles stay in English.
TITLE_AR = [
    ("ADP Non-Farm Employment Change", "توظيف القطاع الخاص (ADP)"),
    ("Non-Farm Employment Change", "الوظائف غير الزراعية (NFP)"),
    ("FOMC Statement", "بيان الفيدرالي (FOMC)"),
    ("FOMC Press Conference", "مؤتمر الفيدرالي الصحفي"),
    ("FOMC Meeting Minutes", "محضر اجتماع الفيدرالي"),
    ("Federal Funds Rate", "قرار الفائدة الأمريكية"),
    ("Main Refinancing Rate", "قرار فائدة البنك الأوروبي"),
    ("Official Bank Rate", "قرار فائدة بنك إنجلترا"),
    ("BOJ Policy Rate", "قرار فائدة بنك اليابان"),
    ("Cash Rate", "قرار فائدة أستراليا"),
    ("Overnight Rate", "قرار فائدة كندا"),
    ("SNB Policy Rate", "قرار فائدة سويسرا"),
    ("Monetary Policy Statement", "بيان السياسة النقدية"),
    ("Press Conference", "مؤتمر صحفي للبنك المركزي"),
    ("Core PCE Price Index", "مؤشر PCE الأساسي (تضخم)"),
    ("Core CPI", "التضخم الأساسي (Core CPI)"),
    ("CPI", "مؤشر أسعار المستهلك (التضخم)"),
    ("Core PPI", "أسعار المنتجين الأساسية"),
    ("PPI", "مؤشر أسعار المنتجين"),
    ("Unemployment Claims", "طلبات إعانة البطالة"),
    ("Unemployment Rate", "معدل البطالة"),
    ("Employment Change", "تغير التوظيف"),
    ("Average Hourly Earnings", "متوسط الأجور بالساعة"),
    ("JOLTS Job Openings", "الوظائف الشاغرة (JOLTS)"),
    ("Advance GDP", "الناتج المحلي (القراءة الأولى)"),
    ("Prelim GDP", "الناتج المحلي (أولية)"),
    ("Final GDP", "الناتج المحلي (نهائية)"),
    ("GDP", "الناتج المحلي الإجمالي"),
    ("Core Retail Sales", "مبيعات التجزئة الأساسية"),
    ("Retail Sales", "مبيعات التجزئة"),
    ("ISM Manufacturing PMI", "مؤشر ISM الصناعي"),
    ("ISM Services PMI", "مؤشر ISM للخدمات"),
    ("Manufacturing PMI", "مؤشر مديري المشتريات الصناعي"),
    ("Services PMI", "مؤشر مديري المشتريات للخدمات"),
    ("Flash Manufacturing PMI", "مؤشر PMI الصناعي (أولي)"),
    ("Flash Services PMI", "مؤشر PMI للخدمات (أولي)"),
    ("Consumer Confidence", "ثقة المستهلك"),
    ("Prelim UoM Consumer Sentiment", "معنويات المستهلك (ميشيغان)"),
    ("Durable Goods Orders", "طلبيات السلع المعمرة"),
    ("Crude Oil Inventories", "مخزونات النفط الخام"),
    ("Trade Balance", "الميزان التجاري"),
    ("Bank Holiday", "عطلة رسمية"),
    ("Speaks", "خطاب"),
]

# Which currencies move which instruments.
CLASS_CURRENCIES = {"metal": {"USD"}, "commodity": {"USD", "CAD"}, "index": {"USD"}, "stock": {"USD"},
                    "etf": {"USD"}, "crypto": {"USD"}, "meme": {"USD"}}
SYMBOL_CURRENCIES = {"GER40": {"EUR"}}

_lock = threading.Lock()
_last_refresh = 0.0


def title_ar(title: str) -> str:
    for en, ar in TITLE_AR:
        if en.lower() in title.lower():
            if en == "Speaks":
                who = re.sub(r"\s*Speaks\s*", "", title).strip()
                return f"خطاب {who}" if who else "خطاب"
            return ar
    return title


def currencies_for(inst: Instrument) -> set[str]:
    if inst.symbol in SYMBOL_CURRENCIES:
        return SYMBOL_CURRENCIES[inst.symbol]
    if inst.asset_class == "forex":
        return {inst.symbol[:3], inst.symbol[3:6]}
    return CLASS_CURRENCIES.get(inst.asset_class, {"USD"})


def affected_symbols(currency: str) -> list[str]:
    if currency == "All":
        return [i.symbol for i in INSTRUMENTS]
    return [i.symbol for i in INSTRUMENTS if currency in currencies_for(i)]


def init() -> None:
    with db.tx() as c:
        c.executescript(SCHEMA)


def parse(items: list[dict]) -> list[dict]:
    out = []
    for e in items:
        try:
            ts = datetime.fromisoformat(e["date"]).astimezone(timezone.utc).timestamp()
        except (KeyError, ValueError):
            continue
        cur = (e.get("country") or "").upper() if e.get("country") != "All" else "All"
        title = (e.get("title") or "").strip()
        eid = hashlib.sha1(f"{cur}|{title}|{int(ts)}".encode()).hexdigest()[:16]
        out.append({"id": eid, "ts": ts, "currency": cur, "impact": e.get("impact") or "Low", "title": title,
                    "forecast": e.get("forecast") or "", "previous": e.get("previous") or ""})
    return out


def refresh(force: bool = False) -> int:
    global _last_refresh
    with _lock:
        if not force and time.time() - _last_refresh < REFRESH_SECONDS:
            return 0
        _last_refresh = time.time()
    init()
    n = 0
    for url in FEEDS:
        try:
            r = httpx.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 AurivexPrivate/0.1"})
            if r.status_code != 200:
                continue
            events = parse(r.json())
        except Exception as ex:
            log.warning("calendar fetch failed %s: %s", url, type(ex).__name__)
            continue
        now = clock.now()
        with db.tx() as c:
            for e in events:
                c.execute("INSERT INTO events(id,ts,currency,impact,title,forecast,previous,updated_at) VALUES(?,?,?,?,?,?,?,?) "
                          "ON CONFLICT(id) DO UPDATE SET impact=excluded.impact, forecast=excluded.forecast, "
                          "previous=excluded.previous, updated_at=excluded.updated_at",
                          (e["id"], e["ts"], e["currency"], e["impact"], e["title"], e["forecast"], e["previous"], now))
        n += len(events)
    return n


def decorate(e: dict, now: float | None = None) -> dict:
    now = now or clock.now()
    e = dict(e)
    e["title_ar"] = title_ar(e["title"])
    e["currency_ar"] = CURRENCY_AR.get(e["currency"], e["currency"])
    e["impact_ar"] = IMPACT_AR.get(e["impact"], e["impact"])
    e["minutes"] = round((e["ts"] - now) / 60)
    e["affects"] = affected_symbols(e["currency"])
    return e


def events_between(t0: float, t1: float, min_impact: str = "Low") -> list[dict]:
    init()
    levels = {"Low": ("Low", "Medium", "High"), "Medium": ("Medium", "High"), "High": ("High",)}[min_impact]
    q = f"SELECT * FROM events WHERE ts BETWEEN ? AND ? AND impact IN ({','.join('?' * len(levels))}) ORDER BY ts"
    return db.q(q, (t0, t1, *levels))


def upcoming(hours: float = 168, min_impact: str = "Low", back_hours: float = 12) -> list[dict]:
    now = clock.now()
    return [decorate(e, now) for e in events_between(now - back_hours * 3600, now + hours * 3600, min_impact)]


def news_risk(symbol: str, at: float | None = None, horizon_hours: float = 0) -> dict:
    """Risk for `symbol` at time `at`.
    blocked: a high-impact event is within [-HIGH_AFTER, +HIGH_BEFORE] minutes.
    caution: a medium event is close, or a high event falls inside the holding horizon."""
    from .config import INSTRUMENT_MAP
    at = at or clock.now()
    curs = currencies_for(INSTRUMENT_MAP[symbol]) | {"All"}
    window_end = at + max(HIGH_BEFORE * 60, horizon_hours * 3600)
    evs = [e for e in events_between(at - HIGH_AFTER * 60, window_end, "Medium") if e["currency"] in curs]
    blocked, caution, ahead = [], [], []
    for e in evs:
        m = (e["ts"] - at) / 60
        d = decorate(e, at)
        if e["impact"] == "High" and -HIGH_AFTER <= m <= HIGH_BEFORE:
            blocked.append(d)
        elif e["impact"] == "Medium" and -MED_AFTER <= m <= MED_BEFORE:
            caution.append(d)
        elif e["impact"] == "High" and m > HIGH_BEFORE:
            ahead.append(d)
    return {"blocked": blocked, "caution": caution, "ahead": ahead}
