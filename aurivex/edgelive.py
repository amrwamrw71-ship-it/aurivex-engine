"""Edge strategies (built from scratch 2026-12-17, research/edge_study.py + edge_confirm.py), an ADDITION to the robot.

Two rules, daily signals, holding hours to days (so the spread is small next to the move):
  index_pullback («شراء الهبوط في الاتجاه الصاعد»): on the daily close (New York 17:00), RSI(2) < 5 while the close is
      above SMA200 -> buy; RSI(2) > 95 under SMA200 -> sell. Stop 2 x ATR(20 daily). Exit when a daily close crosses
      back over SMA5, or after 10 days.
  trend_nr7 («انفجار اليوم الأضيق مع الاتجاه»): the narrowest daily range of 7 days -> next day, the first break of its
      high (if the close is above SMA50) buys, of its low (if below SMA50) sells. Stop = that day's range (min 0.5 ATR),
      target 3R, 5 days max.
Markets and mode come from aurivex/data/edge_pass.json. mode "paper" (default) = follow the trade with no order and
report it on Telegram as an experiment. mode "real" = publish the signal through the normal path (signals table,
Telegram, accounts.on_signal: same risk %, 3 open trades, daily stop, broker checks); the SMA5 / time exits then
close the real positions at market. Nothing existing is removed or changed.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from . import brokerscan, clock, db, notify
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.edgelive")
KEY = "edge_strategies"
PASS_FILE = Path(__file__).resolve().parent / "data" / "edge_pass.json"
# 24h feeds so the daily bar ends at New York 17:00 like the backtest (the broker price is shifted at execution)
FEED = {"US500": "ES=F", "NAS100": "NQ=F", "US30": "YM=F"}
NAME_AR = {"index_pullback": "شراء الهبوط في الاتجاه (مؤشرات)", "trend_nr7": "انفجار اليوم الأضيق مع الاتجاه"}
MAX_DAYS = {"index_pullback": 10, "trend_nr7": 5}


def passed() -> dict:
    try:
        return json.loads(PASS_FILE.read_text()).get("rules", {})
    except Exception:
        return {}


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)
    s.setdefault("open", [])       # trades being followed (paper and real)
    s.setdefault("closed", [])
    s.setdefault("done", [])       # setup ids already handled
    return s


def save(s: dict) -> None:
    s["closed"] = s["closed"][-300:]
    s["done"] = s["done"][-400:]
    db.kv_set(KEY, s)


# ------------------------------------------------------------------ data + indicators (same as research/edge_study.py)
def daily(h1: pd.DataFrame, crypto: bool = False) -> pd.DataFrame:
    ny = h1.index.tz_convert("America/New_York")
    key = h1.index.date if crypto else (ny + pd.Timedelta(hours=7)).date
    g = h1.groupby(np.asarray(key))
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last(),
                      "end": g.apply(lambda x: x.index[-1]), "nbars": g.size()})
    d = d[d["nbars"] >= 4]
    c, h, l = d["close"], d["high"], d["low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 20, adjust=False, min_periods=20).mean()
    for n in (5, 50, 200):
        d[f"sma{n}"] = c.rolling(n).mean()
    x = c.diff()
    up, dn = x.clip(lower=0).ewm(alpha=0.5, adjust=False).mean(), (-x.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    d["rsi2"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    rng = h - l
    d["nr7"] = rng <= rng.rolling(7).min()
    return d


def day_closed(d: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """Only days that are over (New York 17:00 roll)."""
    ny = now.tz_convert("America/New_York")
    today = (ny + pd.Timedelta(hours=7)).date()
    return d[[k < today for k in d.index]]


# ------------------------------------------------------------------ setups
def pullback_setup(d: pd.DataFrame) -> dict | None:
    if len(d) < 205:
        return None
    r = d.iloc[-1]
    if not np.isfinite(r["sma200"]) or not np.isfinite(r["atr"]):
        return None
    if r["close"] > r["sma200"] and r["rsi2"] < 5:
        dr = 1
    elif r["close"] < r["sma200"] and r["rsi2"] > 95:
        dr = -1
    else:
        return None
    return {"dir": dr, "day": str(d.index[-1]), "stop_dist": 2.0 * float(r["atr"]), "target_dist": 0.0}


def nr7_setup(d: pd.DataFrame, h1_today: pd.DataFrame) -> dict | None:
    """Yesterday was NR7; today's first touch of its high/low in the SMA50 direction (ambiguous bar = skip)."""
    if len(d) < 60 or h1_today.empty:
        return None
    r = d.iloc[-1]
    if not bool(r["nr7"]) or not np.isfinite(r["sma50"]):
        return None
    rng = max(float(r["high"] - r["low"]), 0.5 * float(r["atr"]))
    for t, b in h1_today.iterrows():
        up, dn = b["high"] >= r["high"], b["low"] <= r["low"]
        if up and dn:
            return None
        if up or dn:
            dr = 1 if up else -1
            if (dr > 0) != (r["close"] > r["sma50"]):
                return None
            lvl = float(r["high"] if up else r["low"])
            return {"dir": dr, "day": str(d.index[-1]), "level": lvl, "touch": t.isoformat(), "stop_dist": rng,
                    "target_dist": 3.0 * rng}
    return None


# ------------------------------------------------------------------ engine round
def _h1(symbol: str) -> pd.DataFrame:
    from .data.providers import YahooProvider
    inst = INSTRUMENT_MAP[symbol]
    df = YahooProvider().fetch_symbol(FEED.get(symbol, inst.provider_symbol), "1h")
    return df[["open", "high", "low", "close"]] if len(df) else df


def run_once() -> list[str]:
    s = state()
    if not s["on"]:
        return []
    rules = passed()
    if not rules:
        return []
    now = pd.Timestamp(clock.now(), unit="s", tz="UTC")
    ev: list[str] = []
    cache: dict[str, pd.DataFrame] = {}
    syms = {sym for r in rules.values() for sym in r.get("symbols", {})} | {t["symbol"] for t in s["open"]}
    for sym in sorted(syms):
        try:
            h1 = _h1(sym)
            if len(h1) > 300:
                cache[sym] = h1
        except Exception:
            log.warning("edge data %s failed", sym, exc_info=True)
    for t in list(s["open"]):
        h1 = cache.get(t["symbol"])
        if h1 is not None:
            line = follow(t, h1, now)
            if line:
                s["open"].remove(t)
                s["closed"].append(t)
                ev.append(line)
    for rule, cfg in rules.items():
        for sym, scfg in cfg.get("symbols", {}).items():
            h1 = cache.get(sym)
            if h1 is None or sym not in INSTRUMENT_MAP:
                continue
            if any(t["symbol"] == sym and t["rule"] == rule for t in s["open"]):
                continue
            try:
                d = day_closed(daily(h1), now)
                if rule == "index_pullback":
                    st = pullback_setup(d)
                    entry_px = float(h1["close"].iloc[-1]) if st else 0.0
                    # enter at the start of the next day like the backtest; later than 6h after the close = missed
                    if st and now > pd.Timestamp(d["end"].iloc[-1]) + pd.Timedelta(hours=7):
                        st = None
                else:
                    ny = now.tz_convert("America/New_York")
                    start = pd.Timestamp((ny + pd.Timedelta(hours=7)).date(), tz="America/New_York") - pd.Timedelta(hours=7)
                    st = nr7_setup(d, h1[h1.index >= start.tz_convert("UTC")])
                    entry_px = float(st["level"]) if st else 0.0
                    if st:   # skip if price already ran more than 0.3R past the level (missed)
                        last = float(h1["close"].iloc[-1])
                        if (last - st["level"]) * st["dir"] > 0.3 * st["stop_dist"]:
                            st = None
                if not st:
                    continue
                sid = hashlib.sha1(f"{rule}:{sym}:{st['day']}:{st['dir']}".encode()).hexdigest()[:14]
                if sid in s["done"]:
                    continue
                s["done"].append(sid)
                tr = {"id": sid, "rule": rule, "symbol": sym, "dir": st["dir"], "entry": entry_px,
                      "stop": entry_px - st["dir"] * st["stop_dist"],
                      "target": entry_px + st["dir"] * st["target_dist"] if st["target_dist"] else None,
                      "t": now.isoformat(), "mode": scfg.get("mode", "paper"), "days": MAX_DAYS[rule]}
                if tr["mode"] == "real":
                    tr["signal_id"] = publish(tr, scfg)
                s["open"].append(tr)
                ev.append(open_line(tr))
            except Exception:
                log.warning("edge %s %s failed", rule, sym, exc_info=True)
    save(s)
    for e in ev:
        try:
            notify.tg_send(e, silent=True)
        except Exception:
            pass
    return ev


def open_line(tr: dict) -> str:
    inst = INSTRUMENT_MAP[tr["symbol"]]
    side = "شراء" if tr["dir"] == 1 else "بيع"
    tag = "حقيقي" if tr["mode"] == "real" else "تجريبي بدون مال"
    tgt = f" · هدف {tr['target']:.5g}" if tr.get("target") else " · الخروج عند رجوع السعر فوق/تحت متوسط 5 أيام"
    return f"🧠 {NAME_AR[tr['rule']]} ({tag}): {side} {inst.name_ar} عند {tr['entry']:.5g} · وقف {tr['stop']:.5g}{tgt}"


def follow(tr: dict, h1: pd.DataFrame, now: pd.Timestamp) -> str | None:
    """Close on 1h bars: stop first, then target, then the rule's exit on a closed day, then the time limit."""
    after = h1[h1.index >= pd.Timestamp(tr["t"]).floor("h")]
    dr, res = tr["dir"], None
    for _, b in after.iterrows():
        if (dr == 1 and b["low"] <= tr["stop"]) or (dr == -1 and b["high"] >= tr["stop"]):
            res = ("stop", tr["stop"])
            break
        if tr.get("target") and ((dr == 1 and b["high"] >= tr["target"]) or (dr == -1 and b["low"] <= tr["target"])):
            res = ("target", tr["target"])
            break
    if res is None and tr["rule"] == "index_pullback":
        d = day_closed(daily(h1), now)
        d = d[d["end"] > pd.Timestamp(tr["t"])]
        if len(d):
            r = d.iloc[-1]
            if (dr == 1 and r["close"] > r["sma5"]) or (dr == -1 and r["close"] < r["sma5"]):
                res = ("sma5", float(h1["close"].iloc[-1]))
    if res is None and now > pd.Timestamp(tr["t"]) + pd.Timedelta(days=tr["days"] * 7 / 5):
        res = ("time", float(h1["close"].iloc[-1]))
    if res is None:
        return None
    why, px = res
    inst = INSTRUMENT_MAP[tr["symbol"]]
    risk = abs(tr["entry"] - tr["stop"]) or 1
    tr["r"] = round((px - tr["entry"]) * dr / risk - brokerscan.real_spread(inst) / risk, 2)
    tr["exit"], tr["why"], tr["closed_t"] = px, why, now.isoformat()
    if tr["mode"] == "real" and tr.get("signal_id"):
        close_real(tr, px, why)
    word = {"stop": "ضرب الوقف", "target": "وصل الهدف", "sma5": "خروج المتوسط 5", "time": "انتهت المدة"}[why]
    tag = "" if tr["mode"] == "real" else " (تجريبي)"
    return f"🧠 {NAME_AR[tr['rule']]}{tag} {inst.name_ar}: {word} · {'✅ ربح' if tr['r'] > 0 else '❌ خسارة'} {tr['r']:+.2f}R"


# ------------------------------------------------------------------ real mode
def publish(tr: dict, scfg: dict) -> str:
    from . import accounts, ledger
    inst = INSTRUMENT_MAP[tr["symbol"]]
    st = scfg.get("stats") or {}
    sid = "edge" + tr["id"]
    now = clock.now()
    d = tr["dir"]
    target = tr["target"] or tr["entry"] + d * 3 * abs(tr["entry"] - tr["stop"])   # far safety target; the rule exits first
    why = ("سحب قوي (RSI2) عكس الاتجاه الكبير (متوسط 200 يوم)، والخروج عند رجوع السعر لمتوسط 5 أيام."
           if tr["rule"] == "index_pullback" else
           "أضيق يوم في 7 أيام ثم كسر قمته/قاعه مع اتجاه متوسط 50 يوماً، الهدف 3 أضعاف الوقف.")
    sig = {
        "id": sid, "symbol": tr["symbol"], "name_ar": inst.name_ar, "timeframe": "1d", "strategy": "edge_" + tr["rule"],
        "strategy_ar": NAME_AR[tr["rule"]], "direction": d, "entry": tr["entry"],
        "entry_zone": sorted([tr["entry"], tr["entry"]]), "stop": tr["stop"], "target": target,
        "rr": round(abs(target - tr["entry"]) / abs(tr["entry"] - tr["stop"]), 2), "tp1": target, "tp2": target,
        "valid_until": now + 6 * 3600, "invalidation": tr["stop"], "expires_bars": tr["days"],
        "bar_time": pd.Timestamp(tr["t"]).isoformat(), "score": 1.0, "grade": scfg.get("grade", "A"),
        "stats": {"n": st.get("n", 0), "win_rate": st.get("win_rate", 0), "expectancy": st.get("expectancy", 0),
                  "profit_factor": st.get("profit_factor", 0), "max_dd": st.get("max_dd", 0)},
        "agents": {"score": 1.0, "note": "edge study rules"}, "regime": "",
        "explanation": f"{'شراء' if d == 1 else 'بيع'} {inst.name_ar}: {why}", "timemachine": None, "source": inst.provider,
        "published_at": now, "news_ahead": [], "levels": None, "obstacle": None,
        "warning": "تحليل آلي وليس نصيحة استثمارية. الأداء السابق لا يضمن النتائج. التزم بإدارة المخاطر.",
        "profile": "edge", "shift_to_broker": True,
    }
    h = ledger.append("signal", sid, {k: sig[k] for k in (
        "id", "symbol", "timeframe", "strategy", "direction", "entry", "stop", "target", "rr", "bar_time", "grade", "score")})
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO signals(id,symbol,timeframe,strategy,direction,entry,stop,target,rr,score,grade,bar_time,"
                  "published_at,expires_bars,status,data,ledger_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (sid, tr["symbol"], "1d", sig["strategy"], d, tr["entry"], tr["stop"], target, sig["rr"], 1.0, sig["grade"],
                   sig["bar_time"], now, tr["days"], "ACTIVE", json.dumps(sig, ensure_ascii=False), h))
    notify.signal(sig, tr["entry"])
    accounts.on_signal(sig)
    return sid


def close_real(tr: dict, px: float, why: str) -> None:
    """The rule's own exit (SMA5 / time): close the signal and its open broker positions at market."""
    from . import accounts, ledger
    sid = tr["signal_id"]
    try:
        with db.tx() as c:
            c.execute("UPDATE signals SET status=?, closed_at=?, exit_price=?, r_result=?, outcome=? WHERE id=? AND status='ACTIVE'",
                      ("COMPLETED", clock.now(), px, tr["r"], "win" if tr["r"] > 0 else "loss", sid))
        ledger.append("outcome", sid, {"id": sid, "status": "COMPLETED", "outcome": "win" if tr["r"] > 0 else "loss",
                                       "exit": px, "r": tr["r"], "why": why})
        row = db.q1("SELECT * FROM signals WHERE id=?", (sid,))
        if row:
            accounts.on_outcome(row, px, tr["r"])
        if why in ("sma5", "time") and accounts.executes_here():
            for p in db.q("SELECT p.*, b.broker FROM account_positions p JOIN broker_accounts b ON b.id=p.account_id "
                          "WHERE p.signal_id=? AND p.status='OPEN'", (sid,)):
                if p["broker"] == "paper":
                    continue
                a = db.q1("SELECT * FROM broker_accounts WHERE id=?", (p["account_id"],))
                if a:
                    res = accounts.close_position(a["id"], a["user_id"], p["id"])
                    log.info("edge close %s: %s", sid, res)
    except Exception:
        log.warning("edge close_real failed", exc_info=True)


def command(text: str) -> str | None:
    """Telegram: «استراتيجية جديدة» / «الاستراتيجيات الجديدة» shows the live results."""
    t = text.strip()
    if "استراتيجي" not in t or "جديد" not in t:
        return None
    s = state()
    rules = passed()
    lines = ["🧠 الاستراتيجيات الجديدة (مبنية من الصفر 17 ديسمبر 2026)"]
    for rule, cfg in rules.items():
        mk = ", ".join(f"{INSTRUMENT_MAP[k].name_ar if k in INSTRUMENT_MAP else k} ({'حقيقي' if v.get('mode') == 'real' else 'تجريبي'})"
                       for k, v in cfg.get("symbols", {}).items())
        lines.append(f"• {NAME_AR.get(rule, rule)}: {mk}")
        if cfg.get("backtest"):
            lines.append(f"   الاختبار: {cfg['backtest']}")
    closed = s["closed"]
    if closed:
        w = sum(1 for x in closed if x["r"] > 0)
        lines.append(f"النتائج الحية: {len(closed)} صفقة · فوز {w} ({w / len(closed):.0%}) · مجموع {sum(x['r'] for x in closed):+.2f}R")
    else:
        lines.append("لا توجد صفقات مغلقة بعد (الإشارات يومية، قليلة لكنها أقوى).")
    if s["open"]:
        lines.append(f"مفتوحة الآن: {len(s['open'])}")
    return "\n".join(lines)
