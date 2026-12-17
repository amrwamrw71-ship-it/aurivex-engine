"""«Edge study»: search for a strategy that is profitable AFTER costs, built from scratch, tested the strict way.

Why hold hours-to-days: every earlier Aurivex study died on spread (scalps, TS, Fair Pricing). On 1h/daily
holding, the spread is a small part of the move, so only a real edge can show up.

Families (pre-declared, small grids, no peeking at the holdout):
  F1 donchian   : N-day breakout, chandelier trailing stop (time-series momentum).
  F2 pullback   : buy dips in an uptrend / sell rips in a downtrend (RSI2 vs SMA200), exit on SMA5.
  F3 nr7        : narrowest day of 7 -> stop-order breakout next day, fixed R target.
  F4 session    : the strongest hour-of-day window found on DEV only (NY local time), traded every day.
  F5 tom        : turn-of-month long (last days of month -> 3rd day of next month).
Data: HistData.com 1-minute -> 1h bars (2012 -> now) for gold/silver/oil/forex/indices; data.binance.vision 1h
klines (2018 -> now) for crypto. DEV = before 2023-01-01, HOLDOUT = 2023-01-01 onward.
Honesty rules:
  - spread on every trade + overnight swap (both directions, conservative), stop and target in the same 1h bar = LOSS,
  - entries at the next bar's open after the daily close (or at the stop-order price, gaps filled at the open),
  - selection uses DEV only; HOLDOUT is reported as it comes out,
  - random-timing control: 300 runs with random entry days, same directions mix, same exits and costs.
PASS = dev exp >= 0.05R (n>=30) AND >= half of that family's grid positive on dev AND holdout exp >= 0.05R
       (n>=15) AND PF(all) >= 1.1 AND random-timing p <= 0.05.
Run: python research/edge_study.py      -> research/results/edge_study.json + EDGE_SUMMARY.md
"""
from __future__ import annotations

import concurrent.futures as cf
import io
import json
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from numba import njit
except Exception:  # pragma: no cover - local fallback
    def njit(*a, **k):
        return (lambda f: f) if not a or not callable(a[0]) else a[0]

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research"))
OUT = ROOT / "research" / "results"
CACHE = ROOT / "research" / "cache_h1"
SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
START_YEAR = 2012
TODAY = pd.Timestamp.utcnow().normalize()

# symbol: (source, round-trip spread, spread kind, swap per year as fraction of price)
MARKETS = {
    "XAUUSD": ("hd", 0.35, "abs", 0.06), "XAGUSD": ("hd", 0.035, "abs", 0.06), "WTIUSD": ("hd", 0.05, "abs", 0.06),
    "EURUSD": ("hd", 0.00012, "abs", 0.03), "GBPUSD": ("hd", 0.00016, "abs", 0.03), "USDJPY": ("hd", 0.016, "abs", 0.03),
    "AUDUSD": ("hd", 0.00014, "abs", 0.03), "GBPJPY": ("hd", 0.03, "abs", 0.03),
    "NSXUSD": ("hd", 1.5, "abs", 0.06), "SPXUSD": ("hd", 0.5, "abs", 0.06), "GRXEUR": ("hd", 2.0, "abs", 0.06),
    "BTCUSDT": ("bn", 0.0008, "pct", 0.20), "ETHUSDT": ("bn", 0.0008, "pct", 0.20), "SOLUSDT": ("bn", 0.0010, "pct", 0.20),
    "XRPUSDT": ("bn", 0.0010, "pct", 0.20), "DOGEUSDT": ("bn", 0.0012, "pct", 0.20),
}
NAMES = {"XAUUSD": "gold", "XAGUSD": "silver", "WTIUSD": "oil", "NSXUSD": "NAS100", "SPXUSD": "US500", "GRXEUR": "GER40"}


# ------------------------------------------------------------------ data
def _rs1h(df: pd.DataFrame) -> pd.DataFrame:
    return df.resample("1h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def _hd_year(sym: str, y: int, months: list[int | None]) -> pd.DataFrame | None:
    import ts_study as hd
    p = CACHE / f"{sym}_{y}.csv"
    final = y < TODAY.year
    if p.exists() and final:
        return pd.read_csv(p, index_col=0, parse_dates=True)
    parts = []
    for m in months:
        txt = hd._hd_get(sym.lower(), y, m)
        raw = hd.CACHE.parent / "histdata" / f"{sym.lower()}_{y}_{m or 0}.csv"
        if not txt:
            continue
        df = pd.read_csv(io.StringIO(txt), sep=";", header=None, names=["t", "open", "high", "low", "close", "v"])
        df.index = pd.to_datetime(df["t"], format="%Y%m%d %H%M%S").dt.tz_localize("UTC") + pd.Timedelta(hours=5)
        parts.append(_rs1h(df[["open", "high", "low", "close"]].astype(float)))
        raw.unlink(missing_ok=True)                       # keep only the 1h cache (small)
    if not parts:
        return None
    out = pd.concat(parts)
    out = out[~out.index.duplicated()].sort_index()
    if final:
        CACHE.mkdir(parents=True, exist_ok=True)
        out.to_csv(p)
    return out


def load_hd(sym: str) -> pd.DataFrame:
    jobs = [(y, [None]) for y in range(START_YEAR, TODAY.year)]
    jobs.append((TODAY.year, list(range(1, TODAY.month + 1))))
    with cf.ThreadPoolExecutor(3) as ex:
        parts = [x for x in ex.map(lambda j: _hd_year(sym, *j), jobs) if x is not None and len(x)]
    if not parts:
        return pd.DataFrame(columns=["open", "high", "low", "close"])
    df = pd.concat(parts).sort_index()
    df.index = pd.to_datetime(df.index, utc=True)
    return df[~df.index.duplicated()]


def load_bn(sym: str) -> pd.DataFrame:
    CACHE.mkdir(parents=True, exist_ok=True)

    def month(ym):
        y, m = ym
        p = CACHE / f"{sym}_{y}_{m:02d}.csv"
        if p.exists():
            return pd.read_csv(p, index_col=0, parse_dates=True)
        url = f"https://data.binance.vision/data/spot/monthly/klines/{sym}/1h/{sym}-1h-{y}-{m:02d}.zip"
        try:
            raw = urllib.request.urlopen(url, timeout=120).read()
        except Exception:
            return None
        z = zipfile.ZipFile(io.BytesIO(raw))
        df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), header=None, usecols=[0, 1, 2, 3, 4],
                         names=["t", "open", "high", "low", "close"])
        ts = df["t"].astype("int64")
        df.index = pd.to_datetime(ts, unit="us" if int(ts.iloc[0]) > 10**14 else "ms", utc=True)
        df = df[["open", "high", "low", "close"]].astype(float)
        df.to_csv(p)
        return df
    yms = [(y, m) for y in range(2018, TODAY.year + 1) for m in range(1, 13) if (y, m) < (TODAY.year, TODAY.month)]
    with cf.ThreadPoolExecutor(6) as ex:
        parts = [x for x in ex.map(month, yms) if x is not None and len(x)]
    if not parts:
        return pd.DataFrame(columns=["open", "high", "low", "close"])
    df = pd.concat(parts).sort_index()
    df.index = pd.to_datetime(df.index, utc=True)
    return df[~df.index.duplicated()]


# ------------------------------------------------------------------ market model
class Mkt:
    def __init__(self, sym: str, h: pd.DataFrame):
        src, spread, kind, swap = MARKETS[sym]
        self.sym, self.crypto = sym, src == "bn"
        self.h = h
        self.o, self.hi, self.lo, self.c = (h[k].to_numpy(np.float64) for k in ("open", "high", "low", "close"))
        ny = h.index.tz_convert("America/New_York")
        self.nyhour = ny.hour.to_numpy()
        # trading day: crypto = UTC date; others = NY 17:00 roll (Sunday evening belongs to Monday)
        key = h.index.date if self.crypto else (ny + pd.Timedelta(hours=7)).date
        codes, uniq = pd.factorize(pd.Index(key))
        self.dayid = codes.astype(np.int64)
        g = h.assign(d=codes).groupby("d")
        d = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"))
        fl = _first_last(codes)
        d["first"], d["last"] = fl[0], fl[1]
        d["nbars"] = d["last"] - d["first"] + 1
        d.index = pd.to_datetime(list(uniq))
        d = d[d["nbars"] >= 4]
        self.d = add_ind(d)
        self.spread_abs = None if kind == "pct" else spread
        self.spread_pct = spread if kind == "pct" else 0.0
        self.swap_day = swap / 365.0
        self.split_bar = int(np.searchsorted(h.index.values, SPLIT.to_datetime64()))

    def cost_r(self, entry: float, sd: float, nights: int) -> float:
        sp = self.spread_abs if self.spread_abs is not None else self.spread_pct * entry
        return (sp + self.swap_day * entry * nights) / sd


def _first_last(codes: np.ndarray):
    n = codes.max() + 1
    first = np.full(n, -1, np.int64)
    last = np.full(n, -1, np.int64)
    for i in range(len(codes)):  # codes are monotone by construction (sorted index)
        if first[codes[i]] < 0:
            first[codes[i]] = i
        last[codes[i]] = i
    return first, last


def add_ind(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    c, h, l = d["close"], d["high"], d["low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 20, adjust=False, min_periods=20).mean()
    for n in (5, 50, 200):
        d[f"sma{n}"] = c.rolling(n).mean()
    x = c.diff()
    up, dn = x.clip(lower=0).ewm(alpha=0.5, adjust=False).mean(), (-x.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    d["rsi2"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    for n in (20, 50, 100):
        d[f"hh{n}"] = h.rolling(n).max().shift(1)
        d[f"ll{n}"] = l.rolling(n).min().shift(1)
    rng = h - l
    d["nr7"] = rng <= rng.rolling(7).min()
    return d


# ------------------------------------------------------------------ trade simulator (1h bars)
@njit(cache=True)
def sim(o, hi, lo, c, ei, d, entry, sd, td, trail, mb, xflag):
    """One trade. Returns (exit_bar, exit_price). Stop+target in one bar = stop. xflag[i]=1 -> exit at close of bar i."""
    n = len(c)
    stop = entry - d * sd
    best = entry
    end = min(n - 1, ei + mb)
    for i in range(ei, end + 1):
        if i > ei and trail > 0:
            if d > 0:
                best = max(best, hi[i - 1])
                stop = max(stop, best - trail)
            else:
                best = min(best, lo[i - 1])
                stop = min(stop, best + trail)
        if d > 0:
            if lo[i] <= stop:
                return i, min(o[i], stop) if i > ei else stop
            if td > 0 and hi[i] >= entry + td:
                return i, entry + td
        else:
            if hi[i] >= stop:
                return i, max(o[i], stop) if i > ei else stop
            if td > 0 and lo[i] <= entry - td:
                return i, entry - td
        if xflag[i] != 0 and (xflag[i] == d or xflag[i] == 2):
            return i, c[i]
    return end, c[end]


def run_trade(m: Mkt, ei: int, d: int, sd: float, td: float, trail: float, mb: int, xflag: np.ndarray,
              entry: float | None = None) -> dict | None:
    if ei >= len(m.c) or sd <= 0 or not np.isfinite(sd):
        return None
    e = m.o[ei] if entry is None else entry
    xb, xp = sim(m.o, m.hi, m.lo, m.c, ei, d, e, sd, td, trail, mb, xflag)
    nights = int(m.dayid[xb] - m.dayid[ei])
    r = (xp - e) * d / sd - m.cost_r(e, sd, nights)
    return {"bar": ei, "xbar": int(xb), "d": d, "r": float(r)}


# ------------------------------------------------------------------ strategy families
def fam_grid(fam: str):
    if fam == "donchian":
        return [{"n": n, "k": k} for n in (20, 50, 100) for k in (3.0, 5.0)]
    if fam == "pullback":
        return [{"th": th, "sk": sk} for th in (5, 10, 20) for sk in (2.0, 4.0)]
    if fam == "nr7":
        return [{"rr": rr, "trend": t} for rr in (1.0, 2.0, 3.0) for t in (False, True)]
    if fam == "session":
        return [{"trend": t} for t in (False, True)]
    if fam == "tom":
        return [{"enter": e} for e in (-1, -2, -3)]
    raise KeyError(fam)


FAMILIES = ["donchian", "pullback", "nr7", "session", "tom"]


def signals(m: Mkt, fam: str, p: dict, sess: dict | None = None) -> list[dict]:
    """Return candidate trades (not yet de-overlapped): dict(day_pos, ei, d, sd, td, trail, mb, flag, entry)."""
    D = m.d
    out = []
    first, last = D["first"].to_numpy(), D["last"].to_numpy()
    atr = D["atr"].to_numpy()
    close = D["close"].to_numpy()
    nd = len(D)
    zero = np.zeros(len(m.c), np.int8)
    if fam == "donchian":
        hh, ll = D[f"hh{p['n']}"].to_numpy(), D[f"ll{p['n']}"].to_numpy()
        for i in range(p["n"] + 20, nd - 1):
            d = 1 if close[i] > hh[i] else -1 if close[i] < ll[i] else 0
            if d:
                out.append(dict(ei=int(last[i] + 1), d=d, sd=2.0 * atr[i], td=0.0, trail=p["k"] * atr[i],
                                mb=24 * 90, flag=zero))
    elif fam == "pullback":
        s200, s5, rsi = D["sma200"].to_numpy(), D["sma5"].to_numpy(), D["rsi2"].to_numpy()
        flag = np.zeros(len(m.c), np.int8)                 # exit long when close > SMA5, short when close < SMA5
        for i in range(nd):
            if np.isfinite(s5[i]):
                flag[last[i]] = 1 if close[i] > s5[i] else (-1 if close[i] < s5[i] else 0)
        for i in range(200, nd - 1):
            if close[i] > s200[i] and rsi[i] < p["th"]:
                d = 1
            elif close[i] < s200[i] and rsi[i] > 100 - p["th"]:
                d = -1
            else:
                continue
            out.append(dict(ei=int(last[i] + 1), d=d, sd=p["sk"] * atr[i], td=0.0, trail=0.0, mb=24 * 10, flag=flag))
    elif fam == "nr7":
        nr7, s50 = D["nr7"].to_numpy(), D["sma50"].to_numpy()
        hi, lo = D["high"].to_numpy(), D["low"].to_numpy()
        for i in range(60, nd - 1):
            if not nr7[i]:
                continue
            rng = max(hi[i] - lo[i], 0.5 * atr[i])
            j0, j1 = first[i + 1], last[i + 1]
            for j in range(j0, j1 + 1):                    # first touch of either side on the next day
                up, dn = m.hi[j] >= hi[i], m.lo[j] <= lo[i]
                if up and dn:
                    break                                  # ambiguous bar: skip the day
                if up or dn:
                    d = 1 if up else -1
                    if p["trend"] and ((d > 0) != (close[i] > s50[i])):
                        break
                    lvl = hi[i] if up else lo[i]
                    e = max(m.o[j], lvl) if up else min(m.o[j], lvl)
                    out.append(dict(ei=int(j), d=d, sd=rng, td=p["rr"] * rng, trail=0.0, mb=24 * 5, flag=zero, entry=e))
                    break
    elif fam == "session":
        if not sess:
            return out
        s, L, dd = sess["start"], sess["len"], sess["d"]
        s50 = D["sma50"].to_numpy()
        flag = np.zeros(len(m.c), np.int8)
        hrs = m.nyhour
        for i in range(60, nd):
            bars = np.arange(first[i], last[i] + 1)
            st = bars[hrs[bars] == s]
            if not len(st):
                continue
            ei = int(st[0])
            endh = (s + L - 1) % 24
            ex = bars[(bars >= ei) & (hrs[bars] == endh)]
            if not len(ex):
                continue
            if p["trend"] and ((dd > 0) != (close[i - 1] > s50[i - 1])):
                continue
            flag[ex[0]] = 2
            out.append(dict(ei=ei, d=dd, sd=0.25 * atr[i - 1], td=0.0, trail=0.0, mb=L + 1, flag=flag))
    elif fam == "tom":
        idx = D.index
        mon = idx.to_period("M")
        pos_in_month = pd.Series(range(nd)).groupby(np.asarray(mon)).cumcount().to_numpy()
        size = pd.Series(np.asarray(mon)).map(pd.Series(np.asarray(mon)).value_counts()).to_numpy()
        from_end = pos_in_month - size                     # -1 = last day of month
        flag = np.zeros(len(m.c), np.int8)
        for i in range(nd):
            if pos_in_month[i] == 2:                       # close of the 3rd trading day
                flag[last[i]] = 2
        for i in range(30, nd - 1):
            if from_end[i + 1] == p["enter"]:              # enter at the open of that day
                out.append(dict(ei=int(first[i + 1]), d=1, sd=3.0 * atr[i], td=0.0, trail=0.0, mb=24 * 12, flag=flag))
    return out


def find_session(m: Mkt) -> dict | None:
    """Best NY-hour window on DEV only (t-stat of the mean hourly log return over the window)."""
    lr = np.log(m.c / m.o)
    dev = np.arange(len(lr)) < m.split_bar
    best = None
    days = m.dayid[dev]
    for s in range(24):
        for L in (1, 2, 3, 4, 6):
            hset = [(s + k) % 24 for k in range(L)]
            mask = dev & np.isin(m.nyhour, hset)
            if mask.sum() < 500:
                continue
            per_day = pd.Series(lr[mask]).groupby(m.dayid[mask]).sum()
            if len(per_day) < 300:
                continue
            t = per_day.mean() / (per_day.std() / np.sqrt(len(per_day)))
            if best is None or abs(t) > abs(best["t"]):
                best = {"start": s, "len": L, "d": 1 if t > 0 else -1, "t": float(t), "days": int(len(per_day))}
    _ = days
    return best if best and abs(best["t"]) >= 3 else None


def backtest(m: Mkt, cands: list[dict]) -> list[dict]:
    """One position at a time per (family, market)."""
    tr, free = [], -1
    for s in sorted(cands, key=lambda x: x["ei"]):
        if s["ei"] <= free:
            continue
        t = run_trade(m, s["ei"], s["d"], s["sd"], s["td"], s["trail"], s["mb"], s["flag"], s.get("entry"))
        if t:
            t["time"] = str(m.h.index[t["bar"]])
            tr.append(t)
            free = t["xbar"]
    return tr


def random_control(m: Mkt, cands: list[dict], trades: list[dict], reps: int = 300, seed: int = 7) -> float:
    """p-value: share of random-entry runs whose mean R >= the strategy's mean R."""
    if len(trades) < 10:
        return 1.0
    rng = np.random.default_rng(seed)
    D = m.d
    first = D["first"].to_numpy()
    atr = D["atr"].to_numpy()
    ok = np.where(np.isfinite(atr))[0][:-2]
    tmpl = [c for c in cands if any(c["ei"] == t["bar"] for t in trades)] or cands
    dirs = np.array([t["d"] for t in trades])
    want = float(np.mean([t["r"] for t in trades]))
    # scale stops/targets by the ATR of the random day so the risk shape is the same
    ratios = []
    for c in tmpl:
        dpos = int(np.searchsorted(first, c["ei"], side="right") - 1)
        a = atr[max(dpos - 1, 0)]
        if a > 0 and np.isfinite(a):
            ratios.append((c["sd"] / a, c["td"] / a, c["trail"] / a, c["mb"], c["flag"], c["ei"] - first[dpos]))
    if not ratios:
        return 1.0
    beat = 0
    n = len(trades)
    for _ in range(reps):
        days = rng.choice(ok, n)
        rs = []
        for k, dy in enumerate(days):
            sdr, tdr, trr, mb, flag, off = ratios[rng.integers(len(ratios))]
            a = atr[dy]
            ei = int(first[dy + 1] + min(off, 2))
            t = run_trade(m, ei, int(dirs[rng.integers(n)]), sdr * a, tdr * a, trr * a, mb, flag)
            if t:
                rs.append(t["r"])
        if rs and np.mean(rs) >= want:
            beat += 1
    return beat / reps


# ------------------------------------------------------------------ stats
def stats(tr: list[dict]) -> dict:
    if not tr:
        return {"n": 0}
    r = np.array([x["r"] for x in tr])
    w, lo = r[r > 0].sum(), -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(eq) - eq).max())
    yrs = max((pd.Timestamp(tr[-1]["time"]) - pd.Timestamp(tr[0]["time"])).days / 365.25, 0.5)
    return {"n": int(len(r)), "wr": round(float((r > 0).mean()) * 100, 1), "exp": round(float(r.mean()), 3),
            "pf": round(float(w / lo), 2) if lo > 0 else None, "total_r": round(float(r.sum()), 1),
            "max_dd_r": round(dd, 1), "per_year": round(len(r) / yrs, 1), "avg_win": round(float(r[r > 0].mean()), 2) if (r > 0).any() else 0,
            "avg_loss": round(float(r[r < 0].mean()), 2) if (r < 0).any() else 0}


def split(tr):
    dev = [x for x in tr if pd.Timestamp(x["time"]) < SPLIT]
    hold = [x for x in tr if pd.Timestamp(x["time"]) >= SPLIT]
    return {"all": stats(tr), "dev": stats(dev), "holdout": stats(hold)}


def portfolio(trs: list[dict]) -> dict:
    hold = sorted([x for x in trs if pd.Timestamp(x["time"]) >= SPLIT], key=lambda x: x["time"])
    if not hold:
        return {}
    s = stats(hold)
    mon = pd.Series([x["r"] for x in hold], index=pd.to_datetime([x["time"] for x in hold])).resample("ME").sum()
    s["months"] = int(len(mon))
    s["green_months_pct"] = round(float((mon > 0).mean()) * 100, 1)
    s["worst_month_r"] = round(float(mon.min()), 1)
    s["best_month_r"] = round(float(mon.max()), 1)
    s["by_year"] = {str(k): round(float(v), 1) for k, v in mon.groupby(mon.index.year).sum().items()}
    return s


# ------------------------------------------------------------------ main
def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else list(MARKETS)
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "split": str(SPLIT.date()),
           "markets": {}, "passed": [], "tested_configs": 0}
    passed_trades = []
    for sym in only:
        t0 = time.time()
        h = load_bn(sym) if MARKETS[sym][0] == "bn" else load_hd(sym)
        if len(h) < 24 * 400:
            print(f"{sym}: not enough data ({len(h)})", flush=True)
            rep["markets"][sym] = {"error": f"only {len(h)} bars"}
            continue
        m = Mkt(sym, h)
        print(f"{sym}: {len(h)} 1h bars {h.index[0]} -> {h.index[-1]}, {len(m.d)} days ({time.time() - t0:.0f}s)", flush=True)
        mr = {"bars": len(h), "from": str(h.index[0]), "to": str(h.index[-1]), "families": {}}
        sess = find_session(m)
        mr["session_window"] = sess
        for fam in FAMILIES:
            grid = fam_grid(fam)
            rows = []
            for p in grid:
                cands = signals(m, fam, p, sess)
                tr = backtest(m, cands)
                s = split(tr)
                rows.append({"p": p, **s, "_tr": tr, "_c": cands})
                rep["tested_configs"] += 1
            devpos = [r for r in rows if r["dev"].get("n", 0) >= 30 and r["dev"]["exp"] > 0]
            robust = len(devpos) >= max(1, len(rows) / 2)
            best = max(rows, key=lambda r: (r["dev"].get("n", 0) >= 30, r["dev"].get("exp", -9)))
            d, hd_, a = best["dev"], best["holdout"], best["all"]
            ok_dev = d.get("n", 0) >= 30 and d.get("exp", -9) >= 0.05 and robust
            ok_hold = hd_.get("n", 0) >= 15 and hd_.get("exp", -9) >= 0.05 and (a.get("pf") or 0) >= 1.1
            p_rand = random_control(m, best["_c"], best["_tr"]) if (ok_dev and ok_hold) else None
            ok = bool(ok_dev and ok_hold and p_rand is not None and p_rand <= 0.05)
            mr["families"][fam] = {
                "chosen": best["p"], "dev": d, "holdout": hd_, "all": a, "robust_grid": f"{len(devpos)}/{len(rows)}",
                "random_p": p_rand, "pass": ok,
                "long": stats([x for x in best["_tr"] if x["d"] > 0]), "short": stats([x for x in best["_tr"] if x["d"] < 0]),
                "grid": [{"p": r["p"], "dev": (r["dev"].get("n"), r["dev"].get("exp")), "hold": (r["holdout"].get("n"), r["holdout"].get("exp"))}
                         for r in rows]}
            print(f"  {sym} {fam} {best['p']} dev {d} | hold {hd_} | robust {len(devpos)}/{len(rows)} | p {p_rand} | PASS={ok}", flush=True)
            if ok:
                rep["passed"].append({"market": sym, "family": fam, "params": best["p"], "holdout": hd_, "random_p": p_rand})
                passed_trades += [dict(x, mk=sym, fam=fam) for x in best["_tr"]]
                (OUT / f"edge_trades_{sym}_{fam}.json").write_text(json.dumps(best["_tr"][-300:], default=str))
        rep["markets"][sym] = mr
        (OUT / "edge_study.json").write_text(json.dumps(rep, indent=1, default=str))
    rep["portfolio_holdout"] = portfolio(passed_trades)
    (OUT / "edge_study.json").write_text(json.dumps(rep, indent=1, default=str))
    write_md(rep)


def write_md(rep: dict) -> None:
    L = [f"# Edge study (from scratch) — {rep['generated']}", "",
         f"Holdout from {rep['split']}. R per trade after spread + swap. Same-bar stop+target = loss. "
         f"Configs tested: {rep['tested_configs']}.", "",
         "| market | family | chosen | dev n | dev WR | dev exp | hold n | hold WR | hold exp | PF all | grid+ | rand p | pass |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for sym, mr in rep["markets"].items():
        for fam, f in mr.get("families", {}).items():
            d, h = f["dev"], f["holdout"]
            L.append(f"| {NAMES.get(sym, sym)} | {fam} | {f['chosen']} | {d.get('n', 0)} | {d.get('wr', '-')} | {d.get('exp', '-')} | "
                     f"{h.get('n', 0)} | {h.get('wr', '-')} | {h.get('exp', '-')} | {f['all'].get('pf', '-')} | {f['robust_grid']} | "
                     f"{f['random_p'] if f['random_p'] is not None else '-'} | {'YES' if f['pass'] else 'no'} |")
    L += ["", "## Session windows found on DEV", ""]
    L += [f"- {s}: {mr.get('session_window')}" for s, mr in rep["markets"].items()]
    L += ["", "## Passed", "", json.dumps(rep["passed"], indent=1), "", "## Portfolio of passed (holdout)", "",
          json.dumps(rep.get("portfolio_holdout", {}), indent=1)]
    (OUT / "EDGE_SUMMARY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
