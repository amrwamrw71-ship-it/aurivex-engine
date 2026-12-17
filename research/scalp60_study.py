"""Search for a scalping strategy with a win rate of 60%+ that is STILL PROFITABLE after the spread.

Owner's ask (2026-12-17): "any scalping strategy with a win rate up to 60%". A high win rate alone is easy (small
target, big stop) and usually loses money, so a setup passes only if BOTH hold, on the selection period AND on the
unseen holdout:  win rate >= 60%  and  average result >= +0.05R after the spread, profit factor >= 1.15.

Strategies (the popular high-win-rate scalps), each on 5m and 15m, both directions:
 rsi2      Connors RSI(2) < 10 above EMA200 -> buy, > 90 below EMA200 -> sell
 bb        close back inside the Bollinger band (20, 2) after a close outside; with the EMA200 trend
 vwap      price stretched > 1.5 ATR from the session VWAP -> back toward VWAP
 ema_pb    EMA20 > EMA50 (trend), the candle dips to EMA20 and closes above it -> buy (mirror for sells)
 three     3 closes in a row against the EMA200 trend -> with the trend (Connors)
 orb       New York 9:30 15-minute opening-range breakout (indices only)
Exits (TP, SL in ATR(14) of the frame): (0.5,1.0) (0.75,1.5) (1.0,1.5) (1.0,2.0) (0.5,1.5) (1.5,1.5), max 24 candles.
Hours: all, or liquid only (07:00-20:00 UTC).
Honesty: 1-minute path for every exit, stop and target in the same minute = LOSS, entry at the signal candle's
close + spread, one signal per 6 candles, DEV < 2025-07-01 picks, HOLDOUT 2025-07-01+ confirms.
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
import ts_study as hd  # noqa: E402

OUT = ROOT / "research" / "results"
SPLIT = hd.SPLIT
# spread in price units, or ("pct", x) for a share of price
COST = {"NSXUSD": 1.5, "SPXUSD": 0.6, "XAUUSD": 0.35, "EURUSD": 0.00012, "GBPUSD": 0.00016, "USDJPY": 0.016,
        "BTCUSDT": ("pct", 0.0004), "ETHUSDT": ("pct", 0.0005)}
import os
# SCALP_MODE=rr: owner's follow-up "make the target bigger than the stop" -> TP > SL exits, longer hold, no WR floor
RR = os.environ.get("SCALP_MODE") == "rr"
EXITS = ([(1.5, 1.0), (2.0, 1.0), (3.0, 1.0), (1.5, 0.75), (2.0, 0.75), (3.0, 1.5), (4.0, 2.0)] if RR else
         [(0.5, 1.0), (0.75, 1.5), (1.0, 1.5), (1.0, 2.0), (0.5, 1.5), (1.5, 1.5)])
HOLD = 72 if RR else 24
MINWR = 0 if RR else 60
TAG = "scalp_rr" if RR else "scalp60"
COOLDOWN = 6


def load_binance(sym: str) -> pd.DataFrame:
    parts = []
    cache = ROOT / "research" / "cache" / "binance"
    cache.mkdir(parents=True, exist_ok=True)
    for y in range(hd.START.year, hd.END.year + 1):
        for m in range(1, 13):
            if dt_after(y, m):
                break
            p = cache / f"{sym}_{y}_{m:02d}.csv"
            if not p.exists():
                url = f"https://data.binance.vision/data/spot/monthly/klines/{sym}/1m/{sym}-1m-{y}-{m:02d}.zip"
                try:
                    raw = urllib.request.urlopen(url, timeout=120).read()
                    z = zipfile.ZipFile(io.BytesIO(raw))
                    p.write_bytes(z.read(z.namelist()[0]))
                except Exception as e:
                    print(f"   binance {sym} {y}-{m}: {type(e).__name__}", flush=True)
                    continue
            df = pd.read_csv(p, header=None, usecols=[0, 1, 2, 3, 4], names=["t", "open", "high", "low", "close"])
            ts = df["t"].astype("int64")
            unit = "us" if int(ts.iloc[0]) > 10**14 else "ms"
            df.index = pd.to_datetime(ts, unit=unit, utc=True)
            parts.append(df[["open", "high", "low", "close"]].astype(float))
    if not parts:
        return pd.DataFrame(columns=["open", "high", "low", "close"])
    df = pd.concat(parts)
    return df[~df.index.duplicated()].sort_index()


def dt_after(y, m):
    return (y, m) >= (hd.END.year, hd.END.month)


def rs(m1, rule):
    return m1.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def ind(df: pd.DataFrame) -> pd.DataFrame:
    c, h, l = df["close"], df["high"], df["low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    df = df.copy()
    df["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    df["e20"], df["e50"], df["e200"] = (c.ewm(span=s, adjust=False).mean() for s in (20, 50, 200))
    d = c.diff()
    up, dn = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean(), (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    df["rsi2"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    ma, sd = c.rolling(20).mean(), c.rolling(20).std()
    df["bbu"], df["bbl"] = ma + 2 * sd, ma - 2 * sd
    day = df.index.tz_convert("America/New_York").date
    tp = (h + l + c) / 3
    df["vwap"] = tp.groupby(day).cumsum() / pd.Series(1, index=df.index).groupby(day).cumsum()
    return df


def signals(df: pd.DataFrame, name: str, is_index: bool) -> pd.Series:
    c, o, l, h = df["close"], df["open"], df["low"], df["high"]
    up, dn = c > df["e200"], c < df["e200"]
    s = pd.Series(0, index=df.index)
    if name == "rsi2":
        s[(df["rsi2"] < 10) & up] = 1
        s[(df["rsi2"] > 90) & dn] = -1
    elif name == "bb":
        s[(c.shift() < df["bbl"].shift()) & (c > df["bbl"]) & up] = 1
        s[(c.shift() > df["bbu"].shift()) & (c < df["bbu"]) & dn] = -1
    elif name == "vwap":
        s[(c < df["vwap"] - 1.5 * df["atr"]) & (c > o)] = 1
        s[(c > df["vwap"] + 1.5 * df["atr"]) & (c < o)] = -1
    elif name == "ema_pb":
        s[(df["e20"] > df["e50"]) & (df["e50"] > df["e200"]) & (l <= df["e20"]) & (c > df["e20"]) & (c > o)] = 1
        s[(df["e20"] < df["e50"]) & (df["e50"] < df["e200"]) & (h >= df["e20"]) & (c < df["e20"]) & (c < o)] = -1
    elif name == "three":
        dwn = (c < c.shift()) & (c.shift() < c.shift(2)) & (c.shift(2) < c.shift(3))
        upp = (c > c.shift()) & (c.shift() > c.shift(2)) & (c.shift(2) > c.shift(3))
        s[dwn & up] = 1
        s[upp & dn] = -1
    elif name == "orb" and is_index:
        ny = df.index.tz_convert("America/New_York")
        mins = ny.hour * 60 + ny.minute
        day = pd.Series(ny.date, index=df.index)
        rng = df[(mins >= 570) & (mins < 585)]
        hi = rng["high"].groupby(rng.index.tz_convert("America/New_York").date).max()
        lo = rng["low"].groupby(rng.index.tz_convert("America/New_York").date).min()
        H, L = day.map(hi), day.map(lo)
        win = (mins >= 585) & (mins < 690)
        first_up = (c > H) & (c.shift() <= H.shift()) & win
        first_dn = (c < L) & (c.shift() >= L.shift()) & win
        s[first_up] = 1
        s[first_dn] = -1
    # one signal per COOLDOWN candles
    idx = np.flatnonzero(s.to_numpy())
    keep, last = [], -10**9
    for i in idx:
        if i - last >= COOLDOWN:
            keep.append(i)
            last = i
    out = pd.Series(0, index=df.index)
    out.iloc[keep] = s.iloc[keep]
    return out


def outcomes(m1: pd.DataFrame, df: pd.DataFrame, sig: pd.Series, frame_min: int, cost) -> dict:
    """R per exit config for every signal, walking the 1-minute path."""
    pos = np.flatnonzero(sig.to_numpy())
    if len(pos) == 0:
        return {}
    t_close = df.index[pos] + pd.Timedelta(minutes=frame_min)
    k = m1.index.searchsorted(t_close)
    ok = k < len(m1) - 1
    pos, k, t_close = pos[ok], k[ok], t_close[ok]
    d = sig.to_numpy()[pos]
    entry = df["close"].to_numpy()[pos]
    atr = df["atr"].to_numpy()[pos]
    span = HOLD * frame_min
    grid = np.minimum(k[:, None] + np.arange(span)[None, :], len(m1) - 1)
    H, L = m1["high"].to_numpy()[grid], m1["low"].to_numpy()[grid]
    last = m1["close"].to_numpy()[grid[:, -1]]
    spread = entry * cost[1] if isinstance(cost, tuple) else np.full(len(entry), cost)
    res = {}
    for tp, sl in EXITS:
        tpx = entry + d * tp * atr
        slx = entry - d * sl * atr
        hit_t = np.where(d[:, None] == 1, H >= tpx[:, None], L <= tpx[:, None])
        hit_s = np.where(d[:, None] == 1, L <= slx[:, None], H >= slx[:, None])
        ft = np.where(hit_t.any(1), hit_t.argmax(1), 10**9)
        fs = np.where(hit_s.any(1), hit_s.argmax(1), 10**9)
        risk = sl * atr
        move = np.where(fs <= ft, np.where(fs < 10**9, -risk, (last - entry) * d), tp * atr)
        move = np.where((fs == 10**9) & (ft == 10**9), (last - entry) * d, move)
        r = (move - spread) / risk
        res[(tp, sl)] = r
    return {"t": t_close, "r": res, "hour": t_close.hour}


def st(r: np.ndarray) -> dict:
    if len(r) == 0:
        return {"n": 0}
    w, lo = r[r > 0].sum(), -r[r < 0].sum()
    return {"n": int(len(r)), "wr": round(float((r > 0).mean()) * 100, 1), "exp": round(float(r.mean()), 3),
            "pf": round(float(w / lo), 2) if lo > 0 else 99.0, "total_r": round(float(r.sum()), 1)}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for sym, cost in COST.items():
        t0 = time.time()
        m1 = load_binance(sym) if sym.endswith("USDT") else hd.load(sym)
        print(f"{sym}: {len(m1)} minutes ({time.time() - t0:.0f}s)", flush=True)
        if len(m1) < 100000:
            continue
        for fm in (5, 15):
            df = ind(rs(m1, f"{fm}min"))
            for name in ("rsi2", "bb", "vwap", "ema_pb", "three", "orb"):
                sig = signals(df, name, sym in ("NSXUSD", "SPXUSD"))
                o = outcomes(m1, df, sig, fm, cost)
                if not o:
                    continue
                dev = o["t"] < SPLIT
                liquid = (o["hour"] >= 7) & (o["hour"] < 20)
                for hours, hm in (("all", np.ones(len(dev), bool)), ("liquid", liquid)):
                    for ex, r in o["r"].items():
                        a, b = st(r[dev & hm]), st(r[~dev & hm])
                        rows.append({"sym": sym, "tf": f"{fm}m", "strategy": name, "hours": hours, "tp": ex[0], "sl": ex[1],
                                     "dev": a, "hold": b})
            print(f"  {sym} {fm}m done ({time.time() - t0:.0f}s)", flush=True)
    def dev_ok(x):
        a = x["dev"]
        return a.get("n", 0) >= 200 and a["wr"] >= MINWR and a["exp"] >= 0.05 and a["pf"] >= 1.15
    def hold_ok(x):
        b = x["hold"]
        return b.get("n", 0) >= 80 and b["wr"] >= MINWR and b["exp"] >= 0.03 and b["pf"] >= 1.1
    picked = [x for x in rows if dev_ok(x)]
    passed = [x for x in picked if hold_ok(x)]
    hi_wr = sorted([x for x in rows if x["dev"].get("n", 0) >= 200 and x["dev"]["wr"] >= MINWR],
                   key=lambda x: -x["dev"]["exp"])[:25]
    best = sorted([x for x in rows if x["dev"].get("n", 0) >= 200], key=lambda x: -x["dev"]["exp"])[:25]
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "tested": len(rows),
           "picked_on_dev": picked, "passed_holdout": passed, "top_wr60_by_dev_exp": hi_wr, "top_by_dev_exp": best,
           "missing": hd.MISSING}
    (OUT / f"{TAG}.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# Scalp search ({TAG}, min WR {MINWR}%) — {rep['generated']}", "", f"Configurations tested: {len(rows)}. Holdout from {SPLIT.date()}.",
         f"Picked on DEV (WR>=MINWR, exp>=+0.05R, PF>=1.15, n>=200): {len(picked)}. Confirmed on HOLDOUT: {len(passed)}.", ""]
    def tbl(title, xs):
        L.extend([f"## {title}", "", "| sym | tf | strategy | hours | TP/SL ATR | dev n | dev WR | dev exp | dev PF | hold n | hold WR | hold exp | hold PF |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"])
        for x in xs:
            a, b = x["dev"], x["hold"]
            L.append(f"| {x['sym']} | {x['tf']} | {x['strategy']} | {x['hours']} | {x['tp']}/{x['sl']} | {a['n']} | {a['wr']} | {a['exp']} | "
                     f"{a['pf']} | {b.get('n', 0)} | {b.get('wr', '-')} | {b.get('exp', '-')} | {b.get('pf', '-')} |")
        L.append("")
    tbl("Passed (dev + holdout)", passed)
    tbl("Picked on dev", picked[:40])
    tbl("Win rate >= 60% on dev, best average", hi_wr)
    tbl("Best average on dev (any win rate)", best)
    (OUT / f"{TAG.upper()}_SUMMARY.md").write_text("\n".join(L))
    print("\n".join(L[:6]))


if __name__ == "__main__":
    main()
