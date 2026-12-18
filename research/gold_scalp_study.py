"""Gold intraday/scalp search, new ideas only (owner 2026-12-18: 3-4 gold trades a day, 5m/15m/1h, must be real).

Ideas not tested before in Aurivex:
  F1 london_asia : Asian range (19:00-02:00 NY) -> first 5m close beyond it 02:00-06:00 NY (London open).
  F2 comex_open  : 08:20-08:50 NY range (COMEX gold open) -> first 5m close beyond it until 11:30 NY.
  F3 intra_mom   : intraday momentum (Gao et al.): 18:00 NY -> 10:00 NY move > q x daily ATR -> follow it until 13:30 NY.
  F4 hour_drift  : best hour window on DEV only (no 16-19 NY reopen hours: spread too wide there), traded every day.
  F5 trend_dip15 : 1h trend (EMA20 > EMA50 and close > EMA50) + 15m RSI(2) dip, 02:00-12:00 NY.
  F6 meta_ml     : every 15m bar 02:00-12:00 NY in the 1h trend direction, a gradient-boosting model (trained 2015-2020,
                   threshold chosen 2021-2022) keeps only the best ones; 2023+ never seen.
Data: HistData.com gold 1-minute, 2015 -> now, exits simulated on 5m bars.
Honesty: spread max(0.30, 0.01% of price) per trade (Headway gold ~0.35 at 3,700), stop+target in one bar = LOSS,
entries at the next bar open, DEV < 2023, HOLDOUT 2023+, random-timing control (same hours, directions, exits).
PASS = dev exp >= 0.05R (n >= 100) AND >= half the family grid positive on dev AND holdout exp >= 0.05R (n >= 50)
       AND PF(all) >= 1.1 AND random p <= 0.05.
"""
from __future__ import annotations

import io
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
from edge_study import njit, sim, stats  # noqa: E402

OUT = ROOT / "research" / "results"
CACHE = ROOT / "research" / "cache_m5"
SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
TRAIN_END = pd.Timestamp("2021-01-01", tz="UTC")
START_YEAR = 2015
TODAY = pd.Timestamp.utcnow().normalize()
_ = njit


def spread(px: float) -> float:
    return max(0.30, 1e-4 * px)


# ------------------------------------------------------------------ data
def load_m5() -> pd.DataFrame:
    import ts_study as hd
    parts = []
    for y in range(START_YEAR, TODAY.year + 1):
        p = CACHE / f"XAUUSD_{y}.csv"
        final = y < TODAY.year
        if p.exists() and final:
            parts.append(pd.read_csv(p, index_col=0, parse_dates=True))
            continue
        months = [None] if final else list(range(1, TODAY.month + 1))
        ys = []
        for m in months:
            txt = hd._hd_get("xauusd", y, m)
            (hd.CACHE.parent / "histdata" / f"xauusd_{y}_{m or 0}.csv").unlink(missing_ok=True)
            if not txt:
                continue
            df = pd.read_csv(io.StringIO(txt), sep=";", header=None, names=["t", "open", "high", "low", "close", "v"])
            df.index = pd.to_datetime(df["t"], format="%Y%m%d %H%M%S").dt.tz_localize("UTC") + pd.Timedelta(hours=5)
            ys.append(df[["open", "high", "low", "close"]].astype(float).resample("5min", label="left", closed="left").agg(
                {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna())
        if ys:
            out = pd.concat(ys)
            if final:
                CACHE.mkdir(parents=True, exist_ok=True)
                out.to_csv(p)
            parts.append(out)
        print(f"  gold {y}: {sum(len(x) for x in ys) if ys else 'cached'}", flush=True)
    df = pd.concat(parts).sort_index()
    df.index = pd.to_datetime(df.index, utc=True)
    return df[~df.index.duplicated()]


class G:
    """Gold 5m bars + helpers (NY clock, 15m / 1h / daily context known at each 5m bar without look-ahead)."""

    def __init__(self, m5: pd.DataFrame):
        self.m5 = m5
        self.idx = m5.index
        self.o, self.h, self.l, self.c = (m5[k].to_numpy(np.float64) for k in ("open", "high", "low", "close"))
        ny = self.idx.tz_convert("America/New_York")
        self.nymin = (ny.hour * 60 + ny.minute).to_numpy()
        self.day = pd.factorize(pd.Index((ny + pd.Timedelta(hours=7)).date))[0].astype(np.int64)   # NY 17:00 roll
        c = m5["close"]
        tr = pd.concat([m5["high"] - m5["low"], (m5["high"] - c.shift()).abs(), (m5["low"] - c.shift()).abs()], axis=1).max(axis=1)
        self.atr5 = tr.ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
        h1 = m5.resample("1h", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        e20, e50 = h1["close"].ewm(span=20, adjust=False).mean(), h1["close"].ewm(span=50, adjust=False).mean()
        tr1 = pd.concat([h1["high"] - h1["low"], (h1["high"] - h1["close"].shift()).abs(), (h1["low"] - h1["close"].shift()).abs()], axis=1).max(axis=1)
        a1 = tr1.ewm(alpha=1 / 14, adjust=False).mean()
        trend = np.where((e20 > e50) & (h1["close"] > e50), 1, np.where((e20 < e50) & (h1["close"] < e50), -1, 0))
        # a 1h bar is known at its close: shift by one hour then forward-fill onto 5m
        ctx = pd.DataFrame({"trend": trend, "atr1h": a1.values, "e50d": ((h1["close"] - e50) / a1).values}, index=h1.index + pd.Timedelta(hours=1))
        ctx = ctx.reindex(self.idx, method="ffill")
        self.trend1h = ctx["trend"].fillna(0).to_numpy().astype(int)
        self.atr1h = ctx["atr1h"].to_numpy()
        self.e50d = ctx["e50d"].to_numpy()
        dd = m5.groupby(self.day).agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
        trd = pd.concat([dd["high"] - dd["low"], (dd["high"] - dd["close"].shift()).abs(), (dd["low"] - dd["close"].shift()).abs()], axis=1).max(axis=1)
        datr = trd.ewm(alpha=1 / 20, adjust=False).mean().shift(1)            # yesterday's daily ATR (known)
        self.datr = datr.reindex(self.day).to_numpy()
        self.split = int(np.searchsorted(self.idx.values, SPLIT.to_datetime64()))
        self.first_of_day = np.r_[0, np.where(np.diff(self.day) != 0)[0] + 1]
        self.xflag = np.zeros(len(self.c), np.int8)

    def trade(self, i: int, d: int, sd: float, td: float, mb: int) -> dict | None:
        """Enter at the open of bar i (next bar after the signal)."""
        if i >= len(self.c) or not np.isfinite(sd) or sd <= 0:
            return None
        e = self.o[i]
        xb, xp = sim(self.o, self.h, self.l, self.c, i, d, e, sd, td, 0.0, mb, self.xflag)
        r = (xp - e) * d / sd - spread(e) / sd
        return {"bar": i, "xbar": int(xb), "d": d, "r": float(r), "time": str(self.idx[i])}


def run(g: G, sigs: list[tuple]) -> list[dict]:
    """sigs: (entry_bar, dir, stop_dist, target_dist, max_bars); one position at a time."""
    out, free = [], -1
    for i, d, sd, td, mb in sorted(sigs):
        if i <= free:
            continue
        t = g.trade(i, d, sd, td, mb)
        if t:
            out.append(t)
            free = t["xbar"]
    return out


# ------------------------------------------------------------------ families
def range_break(g: G, r0: int, r1: int, w1: int, stop: str, rr: float, trend: bool, end: int) -> list[tuple]:
    """Range from NY minute r0 to r1 (r0 may be the previous evening), first 5m CLOSE beyond it before w1."""
    sigs = []
    nm = g.nymin
    for k in range(1, len(g.first_of_day)):
        a = g.first_of_day[k]
        b = g.first_of_day[k + 1] if k + 1 < len(g.first_of_day) else len(g.c)
        idx = np.arange(a, b)
        if r0 > r1:   # evening of the trading day's start (after 17:00 roll) to r1
            rng = idx[(nm[idx] >= r0) | (nm[idx] < r1)]
        else:
            rng = idx[(nm[idx] >= r0) & (nm[idx] < r1)]
        if len(rng) < 3:
            continue
        hi, lo = g.h[rng].max(), g.l[rng].min()
        win = idx[(nm[idx] >= r1) & (nm[idx] < w1) & (idx > rng[-1])]
        for j in win:
            d = 1 if g.c[j] > hi else -1 if g.c[j] < lo else 0
            if not d:
                continue
            if trend and g.trend1h[j] != d:
                break
            e_est = g.c[j]
            sd = (e_est - (lo if d > 0 else hi)) * d if stop == "far" else (e_est - (hi + lo) / 2) * d
            sd = max(sd, 0.5 * g.atr5[j])
            endbars = idx[(idx > j) & (nm[idx] >= end) & (nm[idx] < 17 * 60)]
            mb = int(endbars[0] - j) if len(endbars) else 60
            sigs.append((j + 1, d, sd, rr * sd, mb))
            break
    return sigs


def fam_grid(name: str):
    if name in ("london_asia", "comex_open"):
        return [{"stop": s, "rr": rr, "trend": t} for s in ("far", "mid") for rr in (1.0, 1.5, 2.0) for t in (False, True)]
    if name == "intra_mom":
        return [{"q": q, "sk": sk} for q in (0.3, 0.5) for sk in (1.0, 2.0)]
    if name == "hour_drift":
        return [{"sk": sk} for sk in (0.25, 0.5)]
    if name == "trend_dip15":
        return [{"th": th, "rr": rr} for th in (10, 20) for rr in (1.0, 1.5)]
    raise KeyError(name)


def signals(g: G, name: str, p: dict, ctx: dict) -> list[tuple]:
    if name == "london_asia":
        return range_break(g, 19 * 60, 2 * 60, 6 * 60, p["stop"], p["rr"], p["trend"], 11 * 60)
    if name == "comex_open":
        return range_break(g, 8 * 60 + 20, 8 * 60 + 50, 11 * 60 + 30, p["stop"], p["rr"], p["trend"], 13 * 60 + 30)
    nm = g.nymin
    sigs = []
    if name == "intra_mom":
        for k in range(1, len(g.first_of_day)):
            a = g.first_of_day[k]
            b = g.first_of_day[k + 1] if k + 1 < len(g.first_of_day) else len(g.c)
            idx = np.arange(a, b)
            at10 = idx[nm[idx] == 10 * 60]
            if not len(at10) or not np.isfinite(g.datr[a]):
                continue
            j = at10[0] - 1                                   # the 9:55 bar closes at 10:00
            mv = g.c[j] - g.o[a]
            if abs(mv) < p["q"] * g.datr[a]:
                continue
            d = 1 if mv > 0 else -1
            end = idx[(idx > at10[0]) & (nm[idx] >= 13 * 60 + 30) & (nm[idx] < 17 * 60)]
            mb = int(end[0] - at10[0]) if len(end) else 42
            sigs.append((int(at10[0]), d, p["sk"] * g.atr1h[j], 0.0, mb))
        return sigs
    if name == "hour_drift":
        w = ctx.get("window")
        if not w:
            return []
        s, L, d = w["start"], w["len"], w["d"]
        for k in range(1, len(g.first_of_day)):
            a = g.first_of_day[k]
            b = g.first_of_day[k + 1] if k + 1 < len(g.first_of_day) else len(g.c)
            idx = np.arange(a, b)
            st = idx[nm[idx] == s * 60]
            if not len(st) or not np.isfinite(g.datr[a]):
                continue
            sigs.append((int(st[0]), d, p["sk"] * g.datr[a], 0.0, L * 12))
        return sigs
    if name == "trend_dip15":
        m15 = ctx["m15"]
        for j, d in m15[(p["th"])]:
            sigs.append((j + 1, d, 1.5 * 3 * g.atr5[j], p["rr"] * 1.5 * 3 * g.atr5[j], 16 * 3))
        return sigs
    raise KeyError(name)


def m15_dips(g: G) -> dict:
    """15m RSI(2) dips/rips in the 1h trend, 02:00-12:00 NY. Returns {th: [(5m bar index of the 15m close, dir)]}."""
    m15 = g.m5.resample("15min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    x = m15["close"].diff()
    up, dn = x.clip(lower=0).ewm(alpha=0.5, adjust=False).mean(), (-x.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    last5 = np.searchsorted(g.idx.values, (m15.index + pd.Timedelta(minutes=10)).values)   # the 5m bar that closes the 15m bar
    out = {}
    for th in (10, 20):
        lst = []
        for k, j in enumerate(last5):
            if j >= len(g.c) or not (120 <= g.nymin[j] < 720):
                continue
            t = g.trend1h[j]
            if (t == 1 and rsi[k] < th) or (t == -1 and rsi[k] > 100 - th):
                lst.append((int(j), int(t)))
        out[th] = lst
    return out


def find_window(g: G) -> dict | None:
    """Best NY-hour window on DEV only (5m log returns summed per day), excluding the 16-19 NY reopen hours."""
    lr = np.log(g.c / g.o)
    hour = g.nymin // 60
    dev = np.arange(len(lr)) < g.split
    best = None
    for s in list(range(0, 16)) + [19, 20, 21, 22, 23]:
        for L in (1, 2, 3, 4):
            hs = [(s + k) % 24 for k in range(L)]
            if any(h in (16, 17, 18) for h in hs):
                continue
            m = dev & np.isin(hour, hs)
            per = pd.Series(lr[m]).groupby(g.day[m]).sum()
            if len(per) < 500:
                continue
            t = per.mean() / (per.std() / np.sqrt(len(per)))
            if best is None or abs(t) > abs(best["t"]):
                best = {"start": s, "len": L, "d": 1 if t > 0 else -1, "t": round(float(t), 2)}
    return best if best and abs(best["t"]) >= 3 else None


def random_p(g: G, trades: list[dict], sigs: list[tuple], reps: int = 300) -> float:
    """Random entry bars at the same NY times of day, same directions mix, same stop/target/hold shapes."""
    if len(trades) < 30:
        return 1.0
    rng = np.random.default_rng(11)
    want = np.mean([t["r"] for t in trades])
    used = {t["bar"] for t in trades}
    shapes = [(s[2] / g.atr1h[s[0] - 1], s[3] / s[2] if s[2] else 0, s[4]) for s in sigs if s[0] in used and g.atr1h[s[0] - 1] > 0]
    mins = np.array([g.nymin[t["bar"]] for t in trades])
    dirs = np.array([t["d"] for t in trades])
    pool = {m: np.where(g.nymin == m)[0] for m in np.unique(mins)}
    beat = 0
    for _ in range(reps):
        rs = []
        for k in range(len(trades)):
            cand = pool[mins[k]]
            i = int(cand[rng.integers(len(cand))])
            sdr, rr, mb = shapes[rng.integers(len(shapes))]
            sd = sdr * g.atr1h[i - 1]
            t = g.trade(i, int(dirs[rng.integers(len(dirs))]), sd, rr * sd, int(mb))
            if t:
                rs.append(t["r"])
        if rs and np.mean(rs) >= want:
            beat += 1
    return beat / reps


def split(tr):
    return {"all": stats(tr), "dev": stats([x for x in tr if pd.Timestamp(x["time"]) < SPLIT]),
            "holdout": stats([x for x in tr if pd.Timestamp(x["time"]) >= SPLIT])}


# ------------------------------------------------------------------ F6 meta model
def meta_ml(g: G) -> dict:
    from sklearn.ensemble import HistGradientBoostingClassifier
    nm = g.nymin
    cand = np.where((nm >= 120) & (nm < 720) & (nm % 15 == 10) & (g.trend1h != 0) & np.isfinite(g.atr1h) & np.isfinite(g.datr))[0]
    cand = cand[(cand > 300) & (cand < len(g.c) - 100)]
    c = g.c
    feats = np.column_stack([
        nm[cand], pd.DatetimeIndex(g.idx[cand]).dayofweek, g.trend1h[cand], g.e50d[cand],
        g.atr5[cand] / g.atr1h[cand], g.atr1h[cand] / g.datr[cand],
        (c[cand] - c[cand - 3]) / g.atr1h[cand], (c[cand] - c[cand - 12]) / g.atr1h[cand], (c[cand] - c[cand - 48]) / g.atr1h[cand],
        (c[cand] - g.o[g.first_of_day[g.day[cand]]]) / g.datr[cand],
        (pd.Series(g.h).rolling(48).max().to_numpy()[cand] - c[cand]) / g.atr1h[cand],
        (c[cand] - pd.Series(g.l).rolling(48).min().to_numpy()[cand]) / g.atr1h[cand],
    ])
    d = g.trend1h[cand]
    feats[:, 6:10] *= d[:, None]                                   # moves measured in the trade direction
    sd = 1.0 * g.atr1h[cand]
    trades = [g.trade(int(i + 1), int(dd), float(s), 1.5 * float(s), 48) for i, dd, s in zip(cand, d, sd)]
    r = np.array([t["r"] if t else np.nan for t in trades])
    ok = np.isfinite(r) & np.isfinite(feats).all(axis=1)
    cand, feats, r, d = cand[ok], feats[ok], r[ok], d[ok]
    y = (r > 0).astype(int)
    t_idx = g.idx[cand]
    tr_m, va_m, ho_m = t_idx < TRAIN_END, (t_idx >= TRAIN_END) & (t_idx < SPLIT), t_idx >= SPLIT
    model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=200,
                                           l2_regularization=1.0, random_state=0)
    model.fit(feats[tr_m], y[tr_m])
    pr = model.predict_proba(feats)[:, 1]
    rep = {"candidates": int(len(cand)), "base_wr": round(float(y.mean()) * 100, 1), "base_exp": round(float(r.mean()), 3), "thresholds": {}}
    best = None
    for q in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95):
        th = float(np.quantile(pr[va_m], q))
        def pick(mask):
            sel = np.where(mask & (pr >= th))[0]
            lst, free = [], -1
            for k in sel:                                          # one position at a time
                if cand[k] + 1 <= free:
                    continue
                t = g.trade(int(cand[k] + 1), int(d[k]), float(g.atr1h[cand[k]]), 1.5 * float(g.atr1h[cand[k]]), 48)
                if t:
                    lst.append(t)
                    free = t["xbar"]
            return lst
        va, ho = pick(va_m), pick(ho_m)
        sv, sh = stats(va), stats(ho)
        rep["thresholds"][str(q)] = {"th": round(th, 3), "valid": sv, "holdout": sh}
        if sv.get("n", 0) >= 100 and (best is None or sv["exp"] > best[1]["exp"]):
            best = (q, sv, sh, ho)
    if best:
        q, sv, sh, ho = best
        rep["chosen_q"] = q
        rep["pass"] = bool(sv["exp"] >= 0.05 and sh.get("n", 0) >= 50 and sh["exp"] >= 0.05 and (sh.get("pf") or 0) >= 1.1)
        rep["_holdout_trades"] = ho
    return rep


# ------------------------------------------------------------------ main
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    m5 = load_m5()
    print(f"gold 5m: {len(m5)} bars {m5.index[0]} -> {m5.index[-1]} ({time.time() - t0:.0f}s)", flush=True)
    g = G(m5)
    ctx = {"window": find_window(g), "m15": m15_dips(g)}
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "bars": len(m5), "from": str(m5.index[0]),
           "to": str(m5.index[-1]), "window": ctx["window"], "families": {}, "passed": []}
    passed_tr = []
    for fam in ("london_asia", "comex_open", "intra_mom", "hour_drift", "trend_dip15"):
        rows = []
        for p in fam_grid(fam):
            s = signals(g, fam, p, ctx)
            tr = run(g, s)
            rows.append({"p": p, **split(tr), "_tr": tr, "_s": s})
        devpos = [x for x in rows if x["dev"].get("n", 0) >= 100 and x["dev"]["exp"] > 0]
        robust = len(devpos) >= max(1, len(rows) / 2)
        best = max(rows, key=lambda x: (x["dev"].get("n", 0) >= 100, x["dev"].get("exp", -9)))
        d, h, a = best["dev"], best["holdout"], best["all"]
        ok1 = d.get("n", 0) >= 100 and d.get("exp", -9) >= 0.05 and robust
        ok2 = h.get("n", 0) >= 50 and h.get("exp", -9) >= 0.05 and (a.get("pf") or 0) >= 1.1
        p_r = random_p(g, best["_tr"], best["_s"]) if ok1 and ok2 else None
        ok = bool(ok1 and ok2 and p_r is not None and p_r <= 0.05)
        days_h = max(1, len({x["time"][:10] for x in best["_tr"] if pd.Timestamp(x["time"]) >= SPLIT}))
        rep["families"][fam] = {"chosen": best["p"], "dev": d, "holdout": h, "all": a, "grid_pos": f"{len(devpos)}/{len(rows)}",
                                "random_p": p_r, "pass": ok,
                                "grid": [{"p": x["p"], "dev": (x["dev"].get("n"), x["dev"].get("exp")), "hold": (x["holdout"].get("n"), x["holdout"].get("exp"))} for x in rows]}
        print(f"{fam} {best['p']} dev {d} | hold {h} | grid+ {len(devpos)}/{len(rows)} | p {p_r} | PASS={ok}", flush=True)
        if ok:
            rep["passed"].append(fam)
            passed_tr += best["_tr"]
        _ = days_h
        (OUT / "gold_scalp.json").write_text(json.dumps(rep, indent=1, default=str))
    try:
        mm = meta_ml(g)
        ho = mm.pop("_holdout_trades", [])
        rep["families"]["meta_ml"] = mm
        print("meta_ml", json.dumps({k: v for k, v in mm.items() if k != "thresholds"}), flush=True)
        for q, v in mm["thresholds"].items():
            print("   q", q, "valid", v["valid"], "hold", v["holdout"], flush=True)
        if mm.get("pass"):
            rep["passed"].append("meta_ml")
            passed_tr += ho
    except Exception as e:
        rep["families"]["meta_ml"] = {"error": repr(e)}
        print("meta_ml failed", repr(e), flush=True)
    hold = sorted([x for x in passed_tr if pd.Timestamp(x["time"]) >= SPLIT], key=lambda x: x["time"])
    if hold:
        s = stats(hold)
        s["trades_per_day"] = round(len(hold) / max(1, np.busday_count(SPLIT.date(), pd.Timestamp(hold[-1]["time"]).date())), 2)
        rep["portfolio_holdout"] = s
    (OUT / "gold_scalp.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# Gold scalp search — {rep['generated']}", "", f"Gold 5m {rep['from']} -> {rep['to']}. Holdout 2023+. Spread max(0.30, 0.01%).", "",
         "| family | chosen | dev n | dev WR | dev exp | hold n | hold WR | hold exp | PF all | grid+ | rand p | pass |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for f, v in rep["families"].items():
        if f == "meta_ml":
            continue
        d, h = v["dev"], v["holdout"]
        L.append(f"| {f} | {v['chosen']} | {d.get('n', 0)} | {d.get('wr')} | {d.get('exp')} | {h.get('n', 0)} | {h.get('wr')} | {h.get('exp')} | "
                 f"{v['all'].get('pf')} | {v['grid_pos']} | {v['random_p']} | {'YES' if v['pass'] else 'no'} |")
    L += ["", f"hour window (dev): {rep['window']}", "", "## meta_ml", "```", json.dumps(rep["families"].get("meta_ml"), indent=1, default=str), "```",
          "", f"passed: {rep['passed']}", f"portfolio holdout: {rep.get('portfolio_holdout')}"]
    (OUT / "GOLD_SCALP.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
