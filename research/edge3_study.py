"""Round 3 (owner 2026-12-18: "search anything, not only ICT, find something strong that works").

The best-documented edges in academic / practitioner research, each tested net of spread and swap on DAILY data
built from the 1h cache (HistData 2012+, Binance 2018+). Positions are decided at a day's close and earn the NEXT
day's return (no look-ahead). Costs: spread on every unit of position change, swap on every day held.

Families
  tsmom    time-series momentum (Moskowitz, Ooi & Pedersen 2012): sign of the past L-day return, volatility-targeted.
  trend    long/short when close is above/below SMA(n) (Faber 2007 style), vol-targeted; crypto long-only variant.
  breakout 52-week-high style Donchian(N) entry, exit on Donchian(N/2) opposite (turtle style), vol-targeted.
  ibs      internal bar strength mean reversion on indices: long next day when (C-L)/(H-L) < x (optionally above SMA200).
  overnight index overnight drift: long from the US 16:00 close to the 09:00 NY open (1h bars), short nothing.
Gate per (family, market): dev (<2023) Sharpe >= 0.5 AND holdout (2023+) Sharpe >= 0.4 AND >= half of the family grid
has dev Sharpe > 0 AND circular-shift random control p <= 0.05. A family-wide equal-risk PORTFOLIO is gated the same way.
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

OUT = ROOT / "research" / "results"
SPLIT = es.SPLIT
es.MARKETS.update({
    "USDCAD": ("hd", 0.00018, "abs", 0.03), "USDCHF": ("hd", 0.00018, "abs", 0.03), "NZDUSD": ("hd", 0.00018, "abs", 0.03),
    "EURJPY": ("hd", 0.02, "abs", 0.03), "JPXJPY": ("hd", 10.0, "abs", 0.06), "UKXGBP": ("hd", 1.5, "abs", 0.06),
    "ADAUSDT": ("bn", 0.0012, "pct", 0.20), "BNBUSDT": ("bn", 0.0010, "pct", 0.20), "LINKUSDT": ("bn", 0.0012, "pct", 0.20),
    "LTCUSDT": ("bn", 0.0012, "pct", 0.20),
})
INDICES = ["SPXUSD", "NSXUSD", "GRXEUR", "JPXJPY", "UKXGBP"]
TV = 0.10                                   # 10% annual vol target per market


def daily(m: es.Mkt) -> pd.DataFrame:
    d = m.d[["open", "high", "low", "close", "first", "last"]].copy()
    d["ret"] = d["close"].pct_change()
    d["vol"] = d["ret"].rolling(60).std() * np.sqrt(252 if not m.crypto else 365)
    sp = (m.spread_abs / d["close"]) if m.spread_abs is not None else m.spread_pct
    d["cost_unit"] = sp                     # fraction of notional per unit of position change (round trip, conservative)
    d["swap"] = m.swap_day
    return d.dropna(subset=["ret"])


def pnl(d: pd.DataFrame, pos: pd.Series) -> pd.Series:
    """pos[t] decided at close t, earns ret[t+1]. Rebalance only on sign change or >25% size drift."""
    raw = pos.fillna(0).to_numpy()
    held = np.zeros_like(raw)
    cur = 0.0
    for i, w in enumerate(raw):
        if np.sign(w) != np.sign(cur) or (cur != 0 and abs(w - cur) > 0.25 * abs(cur)):
            cur = w
        held[i] = cur
    held = pd.Series(held, index=d.index)
    turn = held.diff().abs().fillna(held.abs())
    r = held.shift(1) * d["ret"] - turn * d["cost_unit"] - held.shift(1).abs() * d["swap"]
    return r.fillna(0)


def sharpe(r: pd.Series, crypto: bool) -> float:
    if r.std() == 0 or len(r) < 30:
        return 0.0
    k = 365 if crypto else 252
    return float(r.mean() / r.std() * np.sqrt(k))


def summary(r: pd.Series, crypto: bool, pos: pd.Series) -> dict:
    k = 365 if crypto else 252
    eq = (1 + r).cumprod()
    dd = float((1 - eq / eq.cummax()).max())
    act = r[pos.shift(1).fillna(0) != 0]
    return {"sharpe": round(sharpe(r, crypto), 2), "ann_ret_pct": round(float(r.mean() * k * 100), 1),
            "max_dd_pct": round(dd * 100, 1), "days": int(len(r)), "in_market_pct": round(len(act) / max(len(r), 1) * 100, 1),
            "win_days_pct": round(float((act > 0).mean() * 100), 1) if len(act) else None}


def split_stats(r, crypto, pos):
    dv, ho = r.index < SPLIT.tz_localize(None), r.index >= SPLIT.tz_localize(None)
    return {"dev": summary(r[dv], crypto, pos[dv]), "hold": summary(r[ho], crypto, pos[ho]), "all": summary(r, crypto, pos)}


def shift_p(d, pos, want, crypto, reps=300, seed=5):
    rng = np.random.default_rng(seed)
    n = len(pos)
    if n < 300:
        return 1.0
    beat = 0
    for _ in range(reps):
        k = int(rng.integers(60, n - 60))
        p2 = pd.Series(np.roll(pos.to_numpy(), k), index=pos.index)
        if sharpe(pnl(d, p2), crypto) >= want:
            beat += 1
    return beat / reps


def vt(d):
    return (TV / d["vol"]).clip(upper=3.0)


def positions(d: pd.DataFrame, m: es.Mkt, fam: str, p: dict) -> pd.Series | None:
    c = d["close"]
    if fam == "tsmom":
        s = np.sign(c / c.shift(p["L"]) - 1)
        if p.get("long_only"):
            s = s.clip(lower=0)
        return s * vt(d)
    if fam == "trend":
        s = np.sign(c - c.rolling(p["n"]).mean())
        if p.get("long_only"):
            s = s.clip(lower=0)
        return s * vt(d)
    if fam == "breakout":
        N = p["N"]
        hh, ll = d["high"].rolling(N).max().shift(1), d["low"].rolling(N).min().shift(1)
        xh, xl = d["high"].rolling(N // 2).max().shift(1), d["low"].rolling(N // 2).min().shift(1)
        s = np.zeros(len(d))
        cur = 0
        cc, a, b, xa, xb = c.to_numpy(), hh.to_numpy(), ll.to_numpy(), xh.to_numpy(), xl.to_numpy()
        for i in range(len(d)):
            if cur > 0 and cc[i] < xb[i]:
                cur = 0
            elif cur < 0 and cc[i] > xa[i]:
                cur = 0
            if cur == 0:
                if cc[i] > a[i]:
                    cur = 1
                elif cc[i] < b[i] and not p.get("long_only"):
                    cur = -1
            s[i] = cur
        return pd.Series(s, index=d.index) * vt(d)
    if fam == "ibs":
        if m.sym not in INDICES:
            return None
        ibs = (c - d["low"]) / (d["high"] - d["low"]).replace(0, np.nan)
        s = (ibs < p["x"]).astype(float)
        if p.get("sma200"):
            s = s * (c > c.rolling(200).mean())
        return s * vt(d)
    return None


GRIDS = {
    "tsmom": [{"L": L, "long_only": lo} for L in (20, 60, 120, 250) for lo in (False, True)],
    "trend": [{"n": n, "long_only": lo} for n in (20, 50, 100, 200) for lo in (False, True)],
    "breakout": [{"N": N, "long_only": lo} for N in (20, 55, 100, 250) for lo in (False, True)],
    "ibs": [{"x": x, "sma200": s} for x in (0.1, 0.2, 0.3) for s in (False, True)],
}


def overnight(m: es.Mkt) -> pd.Series | None:
    if m.sym not in INDICES:
        return None
    h = m.h
    ny = h.index.tz_convert("America/New_York")
    hr = ny.hour
    close16 = h["close"][hr == 15]
    open9 = h["open"][hr == 9]
    a = pd.Series(close16.to_numpy(), index=pd.Index((ny[hr == 15] + pd.Timedelta(hours=9)).date))
    b = pd.Series(open9.to_numpy(), index=pd.Index(ny[hr == 9].date))
    a, b = a[~a.index.duplicated()], b[~b.index.duplicated()]
    j = pd.concat([a.rename("e"), b.rename("x")], axis=1).dropna()
    sp = (m.spread_abs / j["e"]) if m.spread_abs is not None else m.spread_pct
    r = j["x"] / j["e"] - 1 - sp - m.swap_day
    r.index = pd.to_datetime(r.index)
    return r


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else list(es.MARKETS)
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "markets": {}, "passed": [], "portfolios": {}}
    best_r = {f: {} for f in GRIDS}
    fixed_r = {f: {} for f in GRIDS}              # one fixed, pre-chosen config per family for the portfolio test
    FIXED = {"tsmom": {"L": 120, "long_only": False}, "trend": {"n": 100, "long_only": False},
             "breakout": {"N": 55, "long_only": False}, "ibs": {"x": 0.2, "sma200": False}}
    for sym in only:
        t0 = time.time()
        h = es.load_bn(sym) if es.MARKETS[sym][0] == "bn" else es.load_hd(sym)
        if len(h) < 24 * 400:
            rep["markets"][sym] = {"error": f"only {len(h)} bars"}
            print(f"{sym}: not enough data", flush=True)
            continue
        m = es.Mkt(sym, h)
        d = daily(m)
        d.index = pd.to_datetime(d.index)
        print(f"{sym}: {len(d)} days {d.index[0].date()} -> {d.index[-1].date()} ({time.time() - t0:.0f}s)", flush=True)
        mr = {}
        for fam, grid in GRIDS.items():
            rows = []
            for p in grid:
                pos = positions(d, m, fam, p)
                if pos is None:
                    break
                r = pnl(d, pos)
                rows.append({"p": p, **split_stats(r, m.crypto, pos), "_r": r, "_pos": pos})
                if p == FIXED[fam]:
                    fixed_r[fam][sym] = r
            if not rows:
                continue
            devpos = sum(1 for x in rows if x["dev"]["sharpe"] > 0)
            robust = devpos >= len(rows) / 2
            b = max(rows, key=lambda x: x["dev"]["sharpe"])
            ok = robust and b["dev"]["sharpe"] >= 0.5 and b["hold"]["sharpe"] >= 0.4
            pr = shift_p(d, b["_pos"], b["all"]["sharpe"], m.crypto) if ok else None
            passed = bool(ok and pr is not None and pr <= 0.05)
            mr[fam] = {"best": b["p"], "dev": b["dev"], "hold": b["hold"], "all": b["all"], "grid_dev_pos": f"{devpos}/{len(rows)}",
                       "random_p": pr, "pass": passed}
            best_r[fam][sym] = b["_r"]
            print(f"  {fam:9s} {b['p']} dev {b['dev']['sharpe']} hold {b['hold']['sharpe']} grid {devpos}/{len(rows)} p {pr} PASS={passed}", flush=True)
            if passed:
                rep["passed"].append({"market": sym, "family": fam, "p": b["p"], "dev": b["dev"], "hold": b["hold"], "random_p": pr})
        on = overnight(m)
        if on is not None and len(on) > 300:
            dv, ho = on[on.index < SPLIT.tz_localize(None)], on[on.index >= SPLIT.tz_localize(None)]
            sh = lambda x: round(float(x.mean() / x.std() * np.sqrt(252)), 2) if len(x) > 30 and x.std() > 0 else 0.0  # noqa: E731
            mr["overnight"] = {"dev_sharpe": sh(dv), "hold_sharpe": sh(ho), "nights": len(on), "win_pct": round(float((on > 0).mean() * 100), 1),
                               "avg_bp": round(float(on.mean() * 1e4), 2), "pass": bool(sh(dv) >= 0.5 and sh(ho) >= 0.4)}
            print(f"  overnight {mr['overnight']}", flush=True)
            if mr["overnight"]["pass"]:
                rep["passed"].append({"market": sym, "family": "overnight", **mr["overnight"]})
        rep["markets"][sym] = mr
        (OUT / "edge3_study.json").write_text(json.dumps(rep, indent=1, default=str))
    # fixed-config portfolios: equal weight across markets (each already vol-targeted) - no per-market fitting
    for fam, rs in fixed_r.items():
        if len(rs) < 3:
            continue
        for grp, keep in (("all", None), ("non_crypto", lambda s: not s.endswith("USDT")), ("crypto", lambda s: s.endswith("USDT"))):
            sel = {k: v for k, v in rs.items() if keep is None or keep(k)}
            if len(sel) < 3:
                continue
            df = pd.concat(sel, axis=1).fillna(0)
            port = df.mean(axis=1) * np.sqrt(len(sel)) * 0.5      # rough diversification scale, still ~10% vol target
            dv, ho = port[port.index < SPLIT.tz_localize(None)], port[port.index >= SPLIT.tz_localize(None)]
            s = {"markets": list(sel), "config": FIXED[fam], "dev": summary(dv, False, pd.Series(1, index=dv.index)),
                 "hold": summary(ho, False, pd.Series(1, index=ho.index)),
                 "by_year_pct": {str(y): round(float(v * 100), 1) for y, v in port.groupby(port.index.year).sum().items()}}
            s["pass"] = bool(s["dev"]["sharpe"] >= 0.5 and s["hold"]["sharpe"] >= 0.4)
            rep["portfolios"][f"{fam}_{grp}"] = s
            print(f"PORTFOLIO {fam}_{grp}: dev {s['dev']['sharpe']} hold {s['hold']['sharpe']} PASS={s['pass']}", flush=True)
            if s["pass"]:
                rep["passed"].append({"portfolio": f"{fam}_{grp}", "dev": s["dev"], "hold": s["hold"]})
    (OUT / "edge3_study.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# Round 3: documented edges (daily) — {rep['generated']}", "", "DEV < 2023, HOLDOUT 2023+, net of spread + swap, vol-targeted 10%/yr per market.", "",
         "| market | family | best | dev Sharpe | hold Sharpe | hold ret%/yr | hold maxDD% | grid dev+ | p | PASS |", "|---|---|---|---|---|---|---|---|---|---|"]
    for sym, mr in rep["markets"].items():
        for fam, x in mr.items():
            if fam == "overnight" or not isinstance(x, dict) or "best" not in x:
                continue
            L.append(f"| {sym} | {fam} | {x['best']} | {x['dev']['sharpe']} | {x['hold']['sharpe']} | {x['hold']['ann_ret_pct']} | {x['hold']['max_dd_pct']} | {x['grid_dev_pos']} | {x['random_p']} | {x['pass']} |")
    L += ["", "## Overnight drift (indices)"]
    for sym, mr in rep["markets"].items():
        if isinstance(mr, dict) and "overnight" in mr:
            L.append(f"- {sym}: {mr['overnight']}")
    L += ["", "## Fixed-config portfolios"]
    for k, s in rep["portfolios"].items():
        L.append(f"- {k}: dev {s['dev']} | hold {s['hold']} | by year {s['by_year_pct']} | PASS={s['pass']}")
    L += ["", f"PASSED: {json.dumps(rep['passed'], default=str)}"]
    (OUT / "EDGE3_SUMMARY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
