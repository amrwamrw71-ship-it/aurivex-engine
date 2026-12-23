"""TS Strategy live (استراتيجية سحب السيولة في الوقت — MR ROBIN), an ADDITION to the robot.

Every engine round (cloud.py) this looks at today's golden hours (2:00/2:30, 7:00/7:30, 9:00/9:30 New York)
for the markets listed in aurivex/data/ts_pass.json (from research/ts_study.py). mode "real" = publish signals
to the accounts like any other strategy; mode "paper" (default, used when the backtest did not pass) = record
and follow the trade with no order, and report it on Telegram as an experiment.
When a golden candle swept the candle before it inside a 30m/1h zone, the lower frame (3m gold, 1m forex)
made the MSS, and price has come back to the entry zone (OB/FVG/IFVG), it publishes ONE signal through the
normal path: the signals table, Telegram, and accounts.on_signal (the same risk rules and guards as every
other signal: 1.5% risk, 3 open trades, daily stop, broker checks). Nothing existing is removed or changed.

Signals use the timeframe label "30m" (the strategy's main frame). The engine does not scan 30m, so this
module follows its own signals on 1-minute bars and closes them itself (same win/loss rules as the backtest).
"""
from __future__ import annotations

import hashlib
import json
import logging
import traceback
from pathlib import Path

import pandas as pd

from . import brokerscan, clock, db, ledger, notify
from . import tsstrategy as ts
from .config import INSTRUMENT_MAP

log = logging.getLogger("aurivex.tslive")
KEY = "ts_strategy"
STRATEGY = "ts_time"
NAME_AR = "سحب السيولة في الوقت (TS)"
PASS_FILE = Path(__file__).resolve().parent / "data" / "ts_pass.json"
TF_LABEL = "30m"
HOLD_HOURS = 12


def passed() -> dict:
    """{symbol: {"params": {...}, "stats": {...}, "grade": "A"|"B"}} — only markets that passed the backtest."""
    try:
        return json.loads(PASS_FILE.read_text()).get("symbols", {})
    except Exception:
        return {}


def state() -> dict:
    s = db.kv_get(KEY) or {}
    s.setdefault("on", True)
    s.setdefault("done", [])        # setup ids already handled (published or skipped)
    s.setdefault("log", [])
    return s


def save(s: dict) -> None:
    s["done"] = s["done"][-300:]
    s["log"] = s["log"][-100:]
    db.kv_set(KEY, s)


def _frames(symbol: str) -> dict | None:
    from .data.providers import YahooProvider
    inst = INSTRUMENT_MAP[symbol]
    yp = YahooProvider()
    m1 = yp.fetch_symbol(inst.provider_symbol, "1m")
    m30 = yp.fetch_symbol(inst.provider_symbol, "30m")
    h1 = yp.fetch_symbol(inst.provider_symbol, "1h")
    if len(m1) < 200 or len(m30) < 100 or len(h1) < 100:
        return None
    m1, m30, h1 = (x[["open", "high", "low", "close"]] for x in (m1, m30, h1))
    ltf = ts.resample(m1, "3min") if inst.asset_class == "metal" else m1
    h4 = ts.resample(h1, "4h")
    hi, lo = ts.fractals(h1, 2)
    return {"m1": m1, "m30": m30, "ltf": ltf, "h1": h1, "h4": h4, "h1hi": hi, "h1lo": lo,
            "zs30": ts.zones(m30, 240), "zs60": ts.zones(h1, 240)}


def _params(cfg: dict) -> ts.Params:
    p = ts.Params()
    for k, v in (cfg.get("params") or {}).items():
        if hasattr(p, k):
            setattr(p, k, v)
    return p


def find_ready(symbol: str, fr: dict, p: ts.Params, now: pd.Timestamp) -> list[dict]:
    """Setups of today (New York day) whose entry is due now: MSS done, price back at the entry, inside the
    fill window, and neither the stop nor the target touched since the MSS."""
    inst = INSTRUMENT_MAP[symbol]
    day = now.tz_convert(p.tz).normalize()
    out = []
    for hh, mm in p.blocks:
        s = ts.block_setups(day, fr["m30"], fr["ltf"], fr["zs30"], fr["zs60"], fr["h1"], fr["h1hi"], fr["h1lo"],
                            p, hh, mm, fr["h4"] if p.htf_filter else None)
        if not s:
            continue
        tr = ts.plan(s, fr["h1"], fr["h1hi"], fr["h1lo"], p, brokerscan.real_spread(inst))
        if not tr:
            continue
        if now < tr["ready_t"] or now > tr["ready_t"] + pd.Timedelta(minutes=p.fill_minutes):
            continue
        after = fr["m1"][fr["m1"].index >= tr["ready_t"]]
        if after.empty:
            continue
        d = tr["dir"]
        touched = (after["high"] >= tr["entry"]).any() if d == -1 else (after["low"] <= tr["entry"]).any()
        dead = ((after["high"] >= tr["stop"]).any() or (after["low"] <= tr["target"]).any()) if d == -1 else \
               ((after["low"] <= tr["stop"]).any() or (after["high"] >= tr["target"]).any())
        if touched and not dead:
            tr["id"] = hashlib.sha1(f"{symbol}:{tr['mss_t']}:{d}".encode()).hexdigest()[:16]
            tr["price_now"] = float(after["close"].iloc[-1])
            out.append(tr)
    return out


def publish(symbol: str, tr: dict, cfg: dict) -> dict:
    inst = INSTRUMENT_MAP[symbol]
    st = cfg.get("stats") or {}
    d = tr["dir"]
    entry, stop, target = float(tr["entry"]), float(tr["stop"]), float(tr["target"])
    risk = abs(entry - stop)
    sid = "ts" + tr["id"]
    now = clock.now()
    side = "بيع" if d == -1 else "شراء"
    why = (f"شمعة {tr['golden']} (توقيت نيويورك) سحبت {'قمة' if d == -1 else 'قاع'} شمعة {tr['prev']} داخل منطقة اهتمام "
           f"({tr['poi']})، ثم على الفريم الصغير: Sweep ثم كسر هيكل (MSS) ثم رجوع لمنطقة الدخول ({tr['zone']}). "
           f"الوقف خلف قمة/قاع السحب، والهدف أقرب سيولة على فريم الساعة.")
    sig = {
        "id": sid, "symbol": symbol, "name_ar": inst.name_ar, "timeframe": TF_LABEL, "strategy": STRATEGY,
        "strategy_ar": NAME_AR, "direction": d, "entry": entry, "entry_zone": sorted([entry, float(tr["zone_far"])]),
        "stop": stop, "target": target, "rr": round(float(tr["rr"]), 2),
        "tp1": target, "tp2": target,          # one target: the nearest liquidity (as the strategy says)
        "valid_until": now + HOLD_HOURS * 3600, "invalidation": stop, "expires_bars": HOLD_HOURS * 2,
        "bar_time": pd.Timestamp(tr["ready_t"]).isoformat(), "score": 1.0, "grade": cfg.get("grade", "B"),
        "stats": {"n": st.get("n", 0), "win_rate": st.get("win_rate", 0), "wr_low": st.get("wr_low", 0),
                  "wr_high": st.get("wr_high", 0), "expectancy": st.get("expectancy", 0),
                  "profit_factor": st.get("profit_factor", 0), "max_dd": st.get("max_dd", 0)},
        "agents": {"score": 1.0, "note": "TS strategy rules (book + video)"}, "regime": "",
        "explanation": f"{side} {inst.name_ar}: {why}", "timemachine": None, "source": inst.provider,
        "published_at": now, "news_ahead": [], "levels": None, "obstacle": None,
        "warning": "تحليل آلي وليس نصيحة استثمارية. الأداء السابق لا يضمن النتائج. التزم بإدارة المخاطر.",
        "profile": "ts", "shift_to_broker": True, "ts": {k: str(v) for k, v in tr.items()},
    }
    h = ledger.append("signal", sid, {k: sig[k] for k in (
        "id", "symbol", "timeframe", "strategy", "direction", "entry", "stop", "target", "rr", "bar_time", "grade", "score")})
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO signals(id,symbol,timeframe,strategy,direction,entry,stop,target,rr,score,grade,bar_time,"
                  "published_at,expires_bars,status,data,ledger_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (sid, symbol, TF_LABEL, STRATEGY, d, entry, stop, target, sig["rr"], sig["score"], sig["grade"],
                   sig["bar_time"], now, sig["expires_bars"], "ACTIVE", json.dumps(sig, ensure_ascii=False), h))
    notify.signal(sig, tr.get("price_now"))
    from . import accounts
    accounts.on_signal(sig)
    return sig


def track(symbol: str, m1: pd.DataFrame) -> None:
    """Close this strategy's ACTIVE signals on 1-minute bars (stop first if both in one minute)."""
    inst = INSTRUMENT_MAP[symbol]
    for s in db.q("SELECT * FROM signals WHERE status='ACTIVE' AND symbol=? AND strategy=?", (symbol, STRATEGY)):
        t0 = pd.Timestamp(s["bar_time"])
        after = m1[m1.index >= t0]
        d, stop, tgt = s["direction"], s["stop"], s["target"]
        res = None
        for t, r in after.iterrows():
            if (d == 1 and r["low"] <= stop) or (d == -1 and r["high"] >= stop):
                res = ("loss", stop, t)
                break
            if (d == 1 and r["high"] >= tgt) or (d == -1 and r["low"] <= tgt):
                res = ("win", tgt, t)
                break
        if res is None and clock.now() > t0.timestamp() + HOLD_HOURS * 3600 and len(after):
            res = ("expired", float(after["close"].iloc[-1]), after.index[-1])
        if not res:
            continue
        outcome, px, t = res
        risk = abs(s["entry"] - stop)
        rr = (px - s["entry"]) * d / risk - brokerscan.real_spread(inst) / risk
        status = "EXPIRED" if outcome == "expired" else "COMPLETED"
        out = "win" if rr > 0 else "loss"
        with db.tx() as c:
            c.execute("UPDATE signals SET status=?, closed_at=?, exit_price=?, r_result=?, outcome=? WHERE id=?",
                      (status, t.timestamp(), px, rr, out, s["id"]))
        ledger.append("outcome", s["id"], {"id": s["id"], "status": status, "outcome": out, "exit": px,
                                           "r": round(rr, 4), "exit_time": t.isoformat()})
        notify.outcome(s, status, out, rr)
        from . import accounts
        accounts.on_outcome(s, px, rr)


def paper_open(s: dict, symbol: str, tr: dict) -> str:
    """Paper mode (backtest did not pass): the trade is recorded and followed, NO order and NO signal to accounts."""
    s.setdefault("paper", [])
    s["paper"].append({"id": tr["id"], "symbol": symbol, "dir": tr["dir"], "entry": float(tr["entry"]), "stop": float(tr["stop"]),
                       "target": float(tr["target"]), "rr": round(float(tr["rr"]), 2), "golden": tr["golden"],
                       "t": pd.Timestamp(tr["ready_t"]).isoformat(), "status": "open"})
    s["paper"] = s["paper"][-300:]
    side = "بيع" if tr["dir"] == -1 else "شراء"
    line = (f"🧪 TS تجريبي (بدون مال): {side} {INSTRUMENT_MAP[symbol].name_ar} عند {tr['entry']:g} · وقف {tr['stop']:g} · "
            f"هدف {tr['target']:g} ({tr['rr']:.1f}R) · شمعة {tr['golden']} نيويورك")
    try:
        notify.tg_send(line, silent=True)
    except Exception:
        pass
    return line


def paper_track(s: dict, symbol: str, m1: pd.DataFrame) -> list[str]:
    out = []
    spread = brokerscan.real_spread(INSTRUMENT_MAP[symbol])
    for p in s.get("paper", []):
        if p["status"] != "open" or p["symbol"] != symbol:
            continue
        after = m1[m1.index >= pd.Timestamp(p["t"])]
        d, res = p["dir"], None
        for t, r in after.iterrows():
            if (d == 1 and r["low"] <= p["stop"]) or (d == -1 and r["high"] >= p["stop"]):
                res = p["stop"]
                break
            if (d == 1 and r["high"] >= p["target"]) or (d == -1 and r["low"] <= p["target"]):
                res = p["target"]
                break
        if res is None and clock.now() > pd.Timestamp(p["t"]).timestamp() + HOLD_HOURS * 3600 and len(after):
            res = float(after["close"].iloc[-1])
        if res is None:
            continue
        risk = abs(p["entry"] - p["stop"])
        p["r"] = round((res - p["entry"]) * d / risk - spread / risk, 2)
        p["status"] = "win" if p["r"] > 0 else "loss"
        out.append(f"🧪 TS تجريبي {symbol}: {'✅ ربح' if p['r'] > 0 else '❌ خسارة'} {p['r']:+.2f}R")
        try:
            notify.tg_send(out[-1], silent=True)
        except Exception:
            pass
    return out


CANCELLED = True   # the owner cancelled the TS strategy (2026-12-17) after its backtests failed


def run_once() -> list[str]:
    """One cloud round. Returns short Arabic event lines (for the log / Telegram)."""
    if CANCELLED:
        return []
    s = state()
    events: list[str] = []
    if not s["on"]:
        return events
    now = pd.Timestamp(clock.now(), unit="s", tz="UTC")
    for symbol, cfg in passed().items():
        if symbol not in INSTRUMENT_MAP:
            continue
        try:
            fr = _frames(symbol)
            if fr is None:
                continue
            track(symbol, fr["m1"])
            for ev in paper_track(s, symbol, fr["m1"]):
                events.append(ev)
            for tr in find_ready(symbol, fr, _params(cfg), now):
                if tr["id"] in s["done"]:
                    continue
                s["done"].append(tr["id"])
                if cfg.get("mode", "paper") == "real":
                    sig = publish(symbol, tr, cfg)
                    line = f"TS {symbol} {'بيع' if tr['dir'] == -1 else 'شراء'} {sig['entry']:g} وقف {sig['stop']:g} هدف {sig['target']:g}"
                else:
                    line = paper_open(s, symbol, tr)
                s["log"].append({"at": clock.now(), "msg": line})
                events.append(line)
        except Exception:
            log.warning("TS strategy failed on %s\n%s", symbol, traceback.format_exc())
    save(s)
    return events


def command(text: str) -> str | None:
    """Telegram: «تي اس حالة» / «تي اس تشغيل» / «تي اس إيقاف»."""
    t = text.strip().replace("ـ", "").lower()
    if not (t.startswith("تي اس") or t.startswith("ts")):
        return None
    if CANCELLED:
        return "⛔ استراتيجية TS أُلغيت بطلبك (17 ديسمبر) بعد أن خسرت في الاختبار."
    s = state()
    if "تشغيل" in t or "شغل" in t or " on" in t:
        s["on"] = True
    elif "إيقاف" in t or "ايقاف" in t or "وقف" in t or " off" in t:
        s["on"] = False
    save(s)
    ps = passed()
    lines = [f"⏱️ استراتيجية سحب السيولة في الوقت (TS): {'🟢 تعمل' if s['on'] else '⏸️ متوقفة'}",
             "الأوقات الذهبية (نيويورك): 2:00 · 2:30 · 7:00 · 7:30 · 9:00 · 9:30"]
    for sym, cfg in ps.items():
        st = cfg.get("stats") or {}
        mode = "حقيقي" if cfg.get("mode") == "real" else "تجريبي بدون مال"
        lines.append(f"• {sym} ({mode}): الباكتست فوز {st.get('win_rate', 0):.0%} · متوسط {st.get('expectancy', 0):+.2f}R · {st.get('n', 0)} صفقة")
    if not ps:
        lines.append("لا يوجد سوق مفعّل.")
    closed = [p for p in s.get("paper", []) if p["status"] != "open"]
    if closed:
        w = sum(1 for p in closed if p["status"] == "win")
        lines.append(f"🧪 النتائج التجريبية الحية: {len(closed)} صفقة · ربح {w} · مجموع {sum(p['r'] for p in closed):+.1f}R")
    for e in s["log"][-3:]:
        lines.append("آخر إشارة: " + e["msg"])
    lines.append("أوامر: تي اس حالة · تي اس تشغيل · تي اس إيقاف")
    return "\n".join(lines)
