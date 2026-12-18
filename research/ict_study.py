"""ICT + Quarterly Theory + CRT, coded rule by rule and combined (owner's ask 2026-12-18: "learn ICT (Michael),
Quarterly Theory (Daye), CRT (Romeo) in full detail, combine them like my friends: 3-4 trades a day, ~100 points target,
30-40 points stop").

Rules (most-cited public versions; the creators publish no single official rulebook):
  CRT  : candle 1 = range. Candle 2 takes ONE side (not both) and CLOSES back inside candle 1 -> trade back into the
         range. Frames: 4H on the New York grid (18,22,02,06,10,14) or 1H. Invalidation = the swept extreme.
  ICT  : daily bias (none / previous day's candle direction / price vs 20-day average), killzones (London 01:30-05:00,
         New York 07:30-11:00 NY time), entry on 5m after a market-structure shift (MSS: 5m close beyond the last 6 bars)
         into the fair value gap it leaves (FVG: limit at the gap's edge), or CRT "model 1" (enter at candle 2 close).
  QT   : day = 4 sessions x 4 quarters of 90 minutes; true day open = 00:00 NY (start of Q2). Discount filter: buy only
         below the true open, sell only above it.
  Exits: stop beyond the swept extreme (+0.1 ATR); target 2R, 3R, or candle 1's opposite extreme (CRT target);
         closed at market after 8 hours. One position at a time, max 3 trades a day per market.
Data: HistData.com 1-minute -> 5m (2015 -> now): gold, EURUSD, GBPUSD, Nasdaq 100. Spread on every trade; stop and
target in the same 5m bar = LOSS. DEV = before 2023, HOLDOUT = 2023 onward. Random-timing control for the best.
PASS = dev exp >= 0.05R (n >= 150) AND holdout exp >= 0.05R (n >= 60) AND PF >= 1.1 AND random p <= 0.05.
"""
from __future__ import annotations

import io
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
from edge_study import sim, stats  # noqa: E402

OUT = ROOT / "research" / "results"
CACHE = ROOT / "research" / "cache_m5"
SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
START_YEAR = 2015
TODAY = pd.Timestamp.utcnow().normalize()
MARKETS = {"XAUUSD": lambda px: max(0.30, 1e-4 * px), "EURUSD": lambda px: 0.00012, "GBPUSD": lambda px: 0.00016,
           "NSXUSD": lambda px: 1.5}
MAX_BARS = 96          # 8 hours of 5m bars
WAIT = 36              # LTF entry must come within 3 hours of candle 2's close


def load_m5(sym: str) -> pd.DataFrame:
    import ts_study as hd
    parts = []
    for y in range(START_YEAR, TODAY.year + 1):
        p = CACHE / f"{sym}_{y}.csv"
        final = y < TODAY.year
        if p.exists() and final:
            parts.append(pd.read_csv(p, index_col=0, parse_dates=True))
            continue
        ys = []
        for m in ([None] if final else list(range(1, TODAY.month + 1))):
            txt = hd._hd_get(sym.lower(), y, m)
            (hd.CACHE.parent / "histdata" / f"{sym.lower()}_{y}_{m or 0}.csv").unlink(missing_ok=True)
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
    df = pd.concat(parts).sort_index()
    df.index = pd.to_datetime(df.index, utc=True)
    return df[~df.index.duplicated()]


class M:
    def __init__(self, sym: str, m5: pd.DataFrame):
        self.sym, self.spread = sym, MARKETS[sym]
        self.idx = m5.index
        self.o, self.h, self.l, self.c = (m5[k].to_numpy(np.float64) for k in ("open", "high", "low", "close"))
        ny = self.idx.tz_convert("America/New_York")
        self.nymin = (ny.hour * 60 + ny.minute).to_numpy()
        roll = ny + pd.Timedelta(hours=6)                         # trading day starts 18:00 NY
        self.day = pd.factorize(pd.Index(roll.date))[0].astype(np.int64)
        c = m5["close"]
        tr = pd.concat([m5["high"] - m5["low"], (m5["high"] - c.shift()).abs(), (m5["low"] - c.shift()).abs()], axis=1).max(axis=1)
        self.atr = tr.ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
        # daily context (known at the start of each trading day)
        g = m5.groupby(self.day)
        d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()})
        sma20 = d["close"].rolling(20).mean()
        self.bias_pd = np.sign((d["close"] - d["open"]).shift(1)).reindex(self.day).fillna(0).to_numpy()
        self.bias_tr = np.sign((d["close"] - sma20).shift(1)).reindex(self.day).fillna(0).to_numpy()
        # true day open = open of the 00:00 NY bar of the trading day (known from 00:00 on)
        tod = np.full(len(self.c), np.nan)
        at0 = np.where(self.nymin == 0)[0]
        s = pd.Series(np.nan, index=range(len(self.c)))
        s.iloc[at0] = self.o[at0]
        tod = s.groupby(self.day).ffill().to_numpy()
        self.true_open = tod
        self.ntrade_day = None
        # rolling 6-bar extremes for the MSS
        self.hh6 = pd.Series(self.h).rolling(6).max().shift(1).to_numpy()
        self.ll6 = pd.Series(self.l).rolling(6).min().shift(1).to_numpy()
        self.xflag = np.zeros(len(self.c), np.int8)

    def frame(self, hours: int):
        """HTF candles on the NY grid starting 18:00 (4H: 18,22,02,06,10,14). Returns arrays of (start bar, end bar)."""
        key = (self.nymin + (6 * 60)) % 1440 // (hours * 60)                    # block number inside the trading day
        blk = self.day * 100 + key
        change = np.r_[True, blk[1:] != blk[:-1]]
        starts = np.where(change)[0]
        ends = np.r_[starts[1:] - 1, len(self.c) - 1]
        hi = np.maximum.reduceat(self.h, starts)
        lo = np.minimum.reduceat(self.l, starts)
        cl = self.c[ends]
        full = (ends - starts + 1) >= hours * 12 * 0.8
        return starts, ends, hi, lo, cl, full


def crt_events(m: M, hours: int) -> list[dict]:
    st, en, hi, lo, cl, full = m.frame(hours)
    ev = []
    for k in range(1, len(st)):
        if not (full[k] and full[k - 1]):
            continue
        h1, l1, h2, l2, c2 = hi[k - 1], lo[k - 1], hi[k], lo[k], cl[k]
        up_sweep, dn_sweep = h2 > h1, l2 < l1
        if up_sweep == dn_sweep:                                   # inside bar or double purge: skip
            continue
        if not (l1 < c2 < h1):
            continue
        d = -1 if up_sweep else 1
        ev.append({"bar": int(en[k]), "d": d, "h1": h1, "l1": l1, "ext": h2 if d < 0 else l2})
    return ev


def entry_for(m: M, e: dict, mode: str):
    """Return (entry bar, entry price, stop price) or None."""
    d, j0 = e["d"], e["bar"]
    buf = 0.1 * m.atr[j0]
    stop = e["ext"] - d * buf
    if mode == "model1":
        j = j0 + 1
        if j >= len(m.c):
            return None
        return j, m.o[j], stop
    # mss_fvg: 5m close beyond the last 6 bars, then a FVG in the same direction; limit at the gap edge
    end = min(len(m.c) - 3, j0 + WAIT)
    for j in range(j0 + 1, end):
        if (d > 0 and m.l[j] <= e["ext"] - buf) or (d < 0 and m.h[j] >= e["ext"] + buf):
            return None                                               # invalidated before the shift
        mss = m.c[j] > m.hh6[j] if d > 0 else m.c[j] < m.ll6[j]
        if not mss:
            continue
        # FVG made by bars j-2, j-1, j (displacement leg)
        if d > 0 and m.l[j] > m.h[j - 2]:
            lvl = m.h[j - 2]
        elif d < 0 and m.h[j] < m.l[j - 2]:
            lvl = m.l[j - 2]
        else:
            continue
        for k in range(j + 1, min(len(m.c), j + 13)):                 # fill within 1 hour
            if (d > 0 and m.l[k] <= lvl) or (d < 0 and m.h[k] >= lvl):
                return k, (min(m.o[k], lvl) if d > 0 else max(m.o[k], lvl)), stop
        return None
    return None


def build(m: M) -> dict:
    """Pre-compute entries for every (frame, entry mode)."""
    out = {}
    for hours in (4, 1):
        ev = crt_events(m, hours)
        for mode in ("model1", "mss_fvg"):
            lst = []
            for e in ev:
                r = entry_for(m, e, mode)
                if r:
                    j, px, stop = r
                    if (px - stop) * e["d"] <= 0:
                        continue
                    lst.append({**e, "j": j, "px": px, "stop": stop})
            out[(hours, mode)] = lst
    return out


def run_cfg(m: M, ents: list[dict], target: str, timing: str, tofilt: bool, bias: str) -> list[dict]:
    tr, free, per_day = [], -1, {}
    for e in ents:
        j, d = e["j"], e["d"]
        if j <= free:
            continue
        mn = m.nymin[j]
        if timing == "kz" and not (90 <= mn < 300 or 450 <= mn < 660):
            continue
        if bias == "pd" and m.bias_pd[j] != d:
            continue
        if bias == "trend" and m.bias_tr[j] != d:
            continue
        if tofilt:
            to = m.true_open[j]
            if not np.isfinite(to) or (d > 0 and e["px"] >= to) or (d < 0 and e["px"] <= to):
                continue
        if per_day.get(m.day[j], 0) >= 3:
            continue
        sd = (e["px"] - e["stop"]) * d
        if target == "crt":
            td = ((e["h1"] if d > 0 else e["l1"]) - e["px"]) * d
            if td <= 0.5 * sd:
                continue
        else:
            td = float(target[:-1]) * sd
        xb, xp = sim(m.o, m.h, m.l, m.c, j, d, e["px"], sd, td, 0.0, MAX_BARS, m.xflag)
        r = (xp - e["px"]) * d / sd - m.spread(e["px"]) / sd
        tr.append({"bar": j, "xbar": int(xb), "d": d, "r": float(r), "time": str(m.idx[j]), "sd": float(sd)})
        free = int(xb)
        per_day[m.day[j]] = per_day.get(m.day[j], 0) + 1
    return tr


def split(tr):
    return {"all": stats(tr), "dev": stats([x for x in tr if pd.Timestamp(x["time"]) < SPLIT]),
            "holdout": stats([x for x in tr if pd.Timestamp(x["time"]) >= SPLIT])}


def random_p(m: M, trades: list[dict], reps: int = 300) -> float:
    """Same times of day, same directions mix, same stop sizes (in ATR) and R target, random days."""
    if len(trades) < 30:
        return 1.0
    rng = np.random.default_rng(5)
    want = np.mean([t["r"] for t in trades])
    mins = np.array([m.nymin[t["bar"]] for t in trades])
    pool = {x: np.where(m.nymin == x)[0] for x in np.unique(mins)}
    sdr = np.array([t["sd"] / m.atr[t["bar"] - 1] for t in trades])
    dirs = np.array([t["d"] for t in trades])
    rr = np.array([max((t["r"]), 0) for t in trades if t["r"] > 0] or [2.0])
    tgt = float(np.median(rr)) if len(rr) else 2.0
    beat = 0
    for _ in range(reps):
        rs = []
        for k in range(len(trades)):
            cand = pool[mins[k]]
            j = int(cand[rng.integers(len(cand))])
            sd = sdr[rng.integers(len(sdr))] * m.atr[j - 1]
            d = int(dirs[rng.integers(len(dirs))])
            xb, xp = sim(m.o, m.h, m.l, m.c, j, d, m.o[j], sd, tgt * sd, 0.0, MAX_BARS, m.xflag)
            rs.append((xp - m.o[j]) * d / sd - m.spread(m.o[j]) / sd)
        if np.mean(rs) >= want:
            beat += 1
    return beat / reps


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else list(MARKETS)
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "markets": {}, "passed": []}
    grid = list(itertools.product((4, 1), ("model1", "mss_fvg"), ("2R", "3R", "crt"), ("any", "kz"), (False, True), ("none", "pd", "trend")))
    for sym in only:
        t0 = time.time()
        m5 = load_m5(sym)
        if len(m5) < 100000:
            rep["markets"][sym] = {"error": f"only {len(m5)} bars"}
            continue
        m = M(sym, m5)
        ents = build(m)
        print(f"{sym}: {len(m5)} 5m bars {m5.index[0]} -> {m5.index[-1]}; entries " +
              ", ".join(f"{k}:{len(v)}" for k, v in ents.items()) + f" ({time.time() - t0:.0f}s)", flush=True)
        rows = []
        for hours, mode, target, timing, tof, bias in grid:
            tr = run_cfg(m, ents[(hours, mode)], target, timing, tof, bias)
            s = split(tr)
            rows.append({"cfg": {"tf": f"{hours}H", "entry": mode, "target": target, "timing": timing, "true_open": tof, "bias": bias},
                         **s, "_tr": tr})
        ok_dev = [r for r in rows if r["dev"].get("n", 0) >= 150]
        pos = [r for r in ok_dev if r["dev"]["exp"] > 0]
        best = max(ok_dev, key=lambda r: r["dev"]["exp"]) if ok_dev else None
        mr = {"configs": len(rows), "dev_positive": f"{len(pos)}/{len(ok_dev)}",
              "top_dev": [{"cfg": r["cfg"], "dev": r["dev"], "holdout": r["holdout"]} for r in sorted(ok_dev, key=lambda r: -r["dev"]["exp"])[:8]],
              "friends_like": [{"cfg": r["cfg"], "all": r["all"], "holdout": r["holdout"]} for r in rows
                               if r["cfg"]["target"] == "3R" and r["cfg"]["timing"] == "kz" and r["cfg"]["entry"] == "mss_fvg"]}
        if best:
            d, h, a = best["dev"], best["holdout"], best["all"]
            ok = d["exp"] >= 0.05 and h.get("n", 0) >= 60 and h.get("exp", -9) >= 0.05 and (a.get("pf") or 0) >= 1.1
            p = random_p(m, best["_tr"]) if ok else None
            passed = bool(ok and p is not None and p <= 0.05)
            mr["best"] = {"cfg": best["cfg"], "dev": d, "holdout": h, "all": a, "random_p": p, "pass": passed,
                          "trades_per_day": round(a["n"] / max(1, len({x["time"][:10] for x in best["_tr"]})), 2)}
            if passed:
                rep["passed"].append({"market": sym, **mr["best"]})
                (OUT / f"ict_trades_{sym}.json").write_text(json.dumps(best["_tr"][-400:]))
            print(f"  best {best['cfg']} dev {d} | hold {h} | p {p} | PASS={passed}", flush=True)
        print(f"  dev-positive configs: {len(pos)}/{len(ok_dev)}", flush=True)
        rep["markets"][sym] = mr
        (OUT / "ict_study.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# ICT + Quarterly Theory + CRT — {rep['generated']}", "", "5m HistData 2015 -> now, holdout 2023+, spread on every trade, same-bar stop+target = loss.", ""]
    for sym, mr in rep["markets"].items():
        if "error" in mr:
            L.append(f"## {sym}: {mr['error']}")
            continue
        L += [f"## {sym}", f"configs {mr['configs']}, dev-positive {mr['dev_positive']}", "",
              "| cfg | dev n | dev WR | dev exp | hold n | hold WR | hold exp |", "|---|---|---|---|---|---|---|"]
        for r in mr["top_dev"]:
            L.append(f"| {r['cfg']} | {r['dev']['n']} | {r['dev']['wr']} | {r['dev']['exp']} | {r['holdout'].get('n', 0)} | "
                     f"{r['holdout'].get('wr')} | {r['holdout'].get('exp')} |")
        L += ["", "Friends-like (MSS+FVG entry, killzones, 3R target):", "",
              "| cfg | all n | all WR | all exp | hold WR | hold exp |", "|---|---|---|---|---|---|"]
        for r in mr["friends_like"]:
            L.append(f"| {r['cfg']} | {r['all'].get('n', 0)} | {r['all'].get('wr')} | {r['all'].get('exp')} | {r['holdout'].get('wr')} | {r['holdout'].get('exp')} |")
        L += ["", f"best: {json.dumps(mr.get('best'), default=str)}", ""]
    L += [f"PASSED: {[p['market'] for p in rep['passed']]}"]
    (OUT / "ICT_SUMMARY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
