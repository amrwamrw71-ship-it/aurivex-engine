"""Why did the robot (not) trade? Aggregates only (no money, no account numbers): python -m aurivex.diag [hours]"""
from __future__ import annotations

import collections
import json
import sys
import time


def main(hours: float = 48) -> int:
    from . import accounts, db, settings
    from .config import INSTRUMENT_MAP
    db.init(); accounts.init()
    since = time.time() - hours * 3600
    s = settings.get()
    print("== settings")
    print({k: s.get(k) for k in ("scanner_on", "robot_on", "min_grade", "min_quality", "styles", "groups", "profile")})
    print("enabled symbols:", sorted(settings.enabled_symbols(s)))
    off = [k for k, v in (s.get("strategies") or {}).items() if not v]
    print("strategies switched off:", off)
    print("== validation (passed per symbol/tf)")
    passed = collections.Counter(); total = collections.Counter(); upd = []
    for r in db.q("SELECT key, passed, updated_at FROM validations"):
        k = r["key"].split("|")
        total[(k[0], k[1])] += 1
        passed[(k[0], k[1])] += 1 if r["passed"] else 0
        upd.append(r["updated_at"] or 0)
    for key in sorted(total):
        print(f"  {key[0]:8s} {key[1]:4s} passed {passed[key]}/{total[key]}")
    if upd:
        print("  validations last updated (h ago): newest", round((time.time() - max(upd)) / 3600, 1), "oldest", round((time.time() - min(upd)) / 3600, 1))
    print("== signals published since", hours, "h")
    for r in db.q("SELECT symbol, timeframe, strategy, direction, status, published_at FROM signals WHERE published_at>=? ORDER BY published_at", (since,)):
        print("  ", time.strftime("%m-%d %H:%M", time.gmtime(r["published_at"])), r["symbol"], r["timeframe"], r["strategy"], r["direction"], r["status"])
    print("== rejected candidates since", hours, "h, by first blocker")
    why = collections.Counter(); per = collections.Counter()
    for r in db.q("SELECT symbol, timeframe, data FROM no_trade WHERE created_at>=?", (since,)):
        try:
            d = json.loads(r["data"])
        except Exception:
            d = {}
        b = (d.get("blocked_by") or ["(score too low)"])
        for x in b[:3]:
            why[str(x)[:70]] += 1
        per[(r["symbol"], r["timeframe"])] += 1
    for k, n in why.most_common(20):
        print(f"  {n:5d}  {k}")
    print("  by market:", dict(per.most_common(15)))
    print("== accounts")
    for r in db.q("SELECT id, broker, mode, market, status, auto_on, signals_on FROM broker_accounts"):
        print("  ", dict(r), "classes:", sorted(accounts.MARKET_CLASSES.get(r["market"], [])))
        x = db.q1("SELECT info, verified_at FROM broker_accounts WHERE id=?", (r["id"],)) or {}
        try:
            inf = json.loads(x.get("info") or "{}")
        except Exception:
            inf = {}
        lv = x.get("verified_at")
        print("     sizing base:", inf.get("sizing_base", "balance"), "· bonus credit present:", bool(inf.get("credit")),
              "· verified:", time.strftime("%m-%d %H:%M", time.gmtime(lv)) if lv else "?")
    print("== parts that failed, by day (place, kind of error, times)")
    from . import db as _db
    for day, d in (_db.kv_get("round_faults", {}) or {}).items():
        print("  ", day, d)
    print("== hourly scalps: feed, cost and whether the smallest lot fits the risk cap")
    from . import scalper
    from .accounts import LIVE_MAX_RISK_PCT
    print("   checks today:", scalper.summary()["checks_today"], "· last judged candles:", scalper.state()["last"])
    bal = (db.q1("SELECT balance FROM broker_accounts WHERE mode='live' AND auto_on=1") or {}).get("balance") or 0
    for x in scalper.setups("trade"):
        if x["tf"] != 60:
            continue
        try:
            df, m5 = scalper.candles24(x["sym"])
            c = scalper.brokerscan.load_costs()[x["sym"]]
            stop = x["sl"] * float(df["atr"].iloc[-1])
            loss = stop / c["tick_size"] * c["tick_value"] * c["vmin"]
            print("  ", x["sym"], "last hour", df.index[-1], "· last 5m", m5.index[-1], "· cost of stop", round(scalper.spread_of(x["sym"], float(df["close"].iloc[-1])) / stop, 3),
                  "· smallest lot fits:", loss <= bal * LIVE_MAX_RISK_PCT / 100, "· can close half:", bal * 0.015 >= 2 * loss)
        except Exception as e:
            print("  ", x["sym"], "failed:", type(e).__name__, e)
    print("== three trades a day: would each account take them, and does the smallest lot fit the risk cap")
    from . import accounts, daily3
    for r in db.q("SELECT id FROM broker_accounts WHERE auto_on=1 AND signals_on=1"):
        acc = accounts.get(r["id"])
        for x in daily3.PLAN:
            try:
                c = scalper.brokerscan.load_costs()[x["sym"]]
                stop = x["stop"] * c["price"]
                sig = {"id": "diag", "symbol": x["sym"], "direction": 1, "timeframe": "5m", "grade": "C", "stats": {"win_rate": x["wr"]}, "strategy": "scalp_daily3_" + x["slot"], "plan": daily3.KEY}
                print("  ", acc["id"], acc["mode"], x["slot"], "· owner's account:", acc["user_id"] == accounts.owner_id(), "· filters:", accounts.quality_check(acc["risk"], sig) or "pass",
                      "· smallest lot:", f"{stop / c['tick_size'] * c['tick_value'] * c['vmin'] / (acc['balance'] or 1):.2%} of the balance", "· two trades on one market:", (acc.get("info") or {}).get("hedging"))
            except Exception as e:
                print("  ", acc["id"], x["slot"], "failed:", type(e).__name__, e)
    try:
        import pandas as pd
        m5 = scalper.candles24("XAUUSD")[1]
        body = (m5["close"] - m5["open"]) / (m5["high"] - m5["low"]).rolling(24).mean()
        for day in sorted(set(m5.index.normalize()))[-4:]:
            w = body[(m5.index >= day + pd.Timedelta(hours=4, minutes=55)) & (m5.index < day + pd.Timedelta(hours=8, minutes=55))]
            hit = w[w.abs() > 1.5]
            print("   gold morning", day.date(), "candles", len(w), "· strongest body", round(float(w.abs().max()), 2) if len(w) else "-", "(needs 1.5) · first signal", hit.index[0].strftime("%H:%M") if len(hit) else "none")
    except Exception as e:
        print("   gold morning failed:", type(e).__name__, e)
    print("   plan trades:", [{k: p.get(k) for k in ("id", "dir", "status", "r", "t", "from", "sid")} for p in daily3.state()["trades"][-6:]])
    print("== exec log since", hours, "h")
    for r in db.q("SELECT ts, account_id, kind, ok, message FROM exec_log WHERE ts>=? AND kind!='verify' ORDER BY id", (since,)):
        print("  ", time.strftime("%m-%d %H:%M", time.gmtime(r["ts"])), r["account_id"], r["kind"], r["ok"], (r["message"] or "")[:90])
    sym_cls = {sym: INSTRUMENT_MAP[sym].asset_class for sym in settings.enabled_symbols(s) if sym in INSTRUMENT_MAP}
    print("asset classes of enabled:", collections.Counter(sym_cls.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main(float(sys.argv[1]) if len(sys.argv) > 1 else 48))
