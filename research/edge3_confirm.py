"""Confirm round 3's only consistent pass: LONG-ONLY crypto trend following (daily).

One FIXED rule, chosen before looking at the confirmation numbers (ensemble of the tested lookbacks, no per-coin fitting):
  weight = mean of [past 20/60/120-day return > 0] and [close > SMA50/SMA100]  -> 0..1, times 10%/yr vol target.
  Decided at the daily close (UTC), held flat otherwise. Long only.
Stress: (a) base costs, (b) spread x2 + swap 40%/yr, (c) (b) + entry ONE DAY LATE.
Markets: the 9 coins Headway offers (BTC ETH SOL XRP DOGE ADA BNB LINK AVAX) + fresh coins never used before
(DOT TRX ATOM ETC BCH XLM) as out-of-sample markets. Portfolio = equal weight of the coins live on each day.
Also: shift-randomised control on the portfolio, buy-and-hold comparison, and trade-level stats.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import edge_study as es  # noqa: E402
import edge3_study as e3  # noqa: E402

OUT = ROOT / "research" / "results"
HEADWAY = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "BNBUSDT", "LINKUSDT", "AVAXUSDT"]
FRESH = ["DOTUSDT", "TRXUSDT", "ATOMUSDT", "ETCUSDT", "BCHUSDT", "XLMUSDT"]
for s in ["AVAXUSDT"] + FRESH:
    es.MARKETS.setdefault(s, ("bn", 0.0012, "pct", 0.20))
SPLIT = es.SPLIT.tz_localize(None)


def weight(d: pd.DataFrame) -> pd.Series:
    c = d["close"]
    parts = [(c / c.shift(L) - 1 > 0).astype(float) for L in (20, 60, 120)]
    parts += [(c > c.rolling(n).mean()).astype(float) for n in (50, 100)]
    w = sum(parts) / len(parts)
    w[c.rolling(120).count() < 120] = 0.0
    return w * e3.vt(d)


def run(d, w, cost_mult=1.0, swap=0.20, lag=0):
    d = d.copy()
    d["cost_unit"] = d["cost_unit"] * cost_mult
    d["swap"] = swap / 365
    return e3.pnl(d, w.shift(lag).fillna(0))


def sh(r):
    return round(float(r.mean() / r.std() * np.sqrt(365)), 2) if len(r) > 30 and r.std() > 0 else 0.0


def summ(r):
    eq = (1 + r).cumprod()
    return {"sharpe": sh(r), "ann_ret_pct": round(float(r.mean() * 365 * 100), 1),
            "max_dd_pct": round(float((1 - eq / eq.cummax()).max() * 100), 1), "days": int(len(r))}


def trades(w: pd.Series, d: pd.DataFrame) -> dict:
    on = (w > 0).astype(int)
    st = on.diff().fillna(on.iloc[0])
    ent, ex = list(d.index[st == 1]), list(d.index[st == -1])
    rs = []
    for a in ent:
        b = next((x for x in ex if x > a), d.index[-1])
        rs.append(float(d["close"][b] / d["close"][a] - 1))
    rs = np.array(rs)
    if not len(rs):
        return {"n": 0}
    return {"n": int(len(rs)), "win_pct": round(float((rs > 0).mean() * 100), 1), "avg_win_pct": round(float(rs[rs > 0].mean() * 100), 1) if (rs > 0).any() else 0,
            "avg_loss_pct": round(float(rs[rs <= 0].mean() * 100), 1) if (rs <= 0).any() else 0,
            "per_year": round(len(rs) / max((d.index[-1] - d.index[0]).days / 365.25, 0.5), 1)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "coins": {}, "portfolio": {}}
    streams = {k: {} for k in ("base", "stress", "stress_late", "hold")}
    dw = {}
    for sym in HEADWAY + FRESH:
        h = es.load_bn(sym)
        if len(h) < 24 * 400:
            rep["coins"][sym] = {"error": f"{len(h)} bars"}
            continue
        m = es.Mkt(sym, h)
        d = e3.daily(m)
        d.index = pd.to_datetime(d.index)
        w = weight(d)
        rb, rs_, rl = run(d, w), run(d, w, 2.0, 0.40), run(d, w, 2.0, 0.40, 1)
        dw[sym] = (d, w)
        bh = d["ret"] * e3.vt(d).shift(1)              # vol-targeted buy and hold, same risk budget
        for k, r in (("base", rb), ("stress", rs_), ("stress_late", rl), ("hold", bh.fillna(0))):
            streams[k][sym] = r
        dv, ho = rl.index < SPLIT, rl.index >= SPLIT
        rep["coins"][sym] = {"fresh": sym in FRESH, "from": str(d.index[0].date()),
                             "stress_late_dev": summ(rl[dv]), "stress_late_hold": summ(rl[ho]),
                             "base_all": summ(rb), "buyhold_all": summ(bh.fillna(0)), "trades": trades(w, d)}
        print(sym, json.dumps(rep["coins"][sym]), flush=True)
    for grp, keep in (("headway", HEADWAY), ("fresh", FRESH), ("all", HEADWAY + FRESH)):
        out = {}
        for k, st in streams.items():
            sel = {s: v for s, v in st.items() if s in keep}
            if len(sel) < 3:
                continue
            df = pd.concat(sel, axis=1)
            port = df.mean(axis=1, skipna=True).fillna(0) * 2.0      # ~2x: equal-weight dilution of 10% per-coin vol
            port = port[port.index >= pd.Timestamp("2019-01-01")]
            out[k] = {"dev": summ(port[port.index < SPLIT]), "hold": summ(port[port.index >= SPLIT]),
                      "by_year_pct": {str(y): round(float(v * 100), 1) for y, v in port.groupby(port.index.year).sum().items()}}
            if k == "stress_late":
                # timing control: rotate each coin's weight series against its own returns (same exposure, random timing)
                rng = np.random.default_rng(11)
                want = sh(port)
                beat = 0
                for _ in range(100):
                    rr = []
                    for s in sel:
                        d, w = dw[s]
                        w2 = pd.Series(np.roll(w.to_numpy(), int(rng.integers(90, len(w) - 90))), index=w.index)
                        rr.append(run(d, w2, 2.0, 0.40, 1))
                    p2 = pd.concat(rr, axis=1).mean(axis=1, skipna=True).fillna(0) * 2.0
                    p2 = p2[p2.index >= pd.Timestamp("2019-01-01")]
                    beat += sh(p2) >= want
                out[k]["random_p"] = beat / 100
        rep["portfolio"][grp] = out
        print(grp, json.dumps(out), flush=True)
    sl = rep["portfolio"].get("headway", {}).get("stress_late", {})
    fr = rep["portfolio"].get("fresh", {}).get("stress_late", {})
    rep["verdict"] = bool(sl and fr and sl["dev"]["sharpe"] >= 0.5 and sl["hold"]["sharpe"] >= 0.4 and fr["hold"]["sharpe"] > 0
                          and fr["dev"]["sharpe"] > 0 and sl.get("random_p", 1) <= 0.05)
    (OUT / "edge3_confirm.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# Crypto long-only trend: confirmation — {rep['generated']}", "", f"VERDICT (stress + 1 day late, Headway coins and fresh coins): {rep['verdict']}", "",
         "## Portfolios"]
    for g, o in rep["portfolio"].items():
        for k, x in o.items():
            L.append(f"- {g} / {k}: dev {x['dev']} | hold {x['hold']} | by year {x['by_year_pct']}")
    L += ["", "## Coins (stress + late)", "| coin | fresh | dev Sharpe | hold Sharpe | hold ret% | hold DD% | trades/yr | win% | avg win% | avg loss% | B&H Sharpe |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, x in rep["coins"].items():
        if "error" in x:
            L.append(f"| {s} | {x['error']} |")
            continue
        t = x["trades"]
        L.append(f"| {s} | {x['fresh']} | {x['stress_late_dev']['sharpe']} | {x['stress_late_hold']['sharpe']} | {x['stress_late_hold']['ann_ret_pct']} | {x['stress_late_hold']['max_dd_pct']} | {t.get('per_year')} | {t.get('win_pct')} | {t.get('avg_win_pct')} | {t.get('avg_loss_pct')} | {x['buyhold_all']['sharpe']} |")
    (OUT / "EDGE3_CONFIRM.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
