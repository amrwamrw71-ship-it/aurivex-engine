"""ICT round 2: the advanced models on 1-MINUTE data (owner 2026-12-18: "research deeply and see for yourself").

Models (most-cited public rules; ICT's own material is discretionary, so each step is made objective):
  M2022 (ICT 2022 mentorship model): in a killzone (London 02:00-05:00, New York 07:00-10:30 NY time) price SWEEPS a
        liquidity pool (Asia 19:00-00:00 high/low, London 02:00-05:00 high/low for NY, previous day high/low), then within
        30 minutes a DISPLACEMENT closes through the last 1m swing (5-bar fractal) = MSS and leaves a FVG; limit entry at
        the FVG edge or its 50% (CE), filled within 30 minutes; stop beyond the swept extreme; target the opposite pool
        (skip if < 1.5R) or a fixed 2R / 3R.
  SB (Silver Bullet): windows 03:00-04:00, 10:00-11:00, 14:00-15:00 NY; the first 1m FVG in the 1h structure direction
        (EMA20 vs EMA50 on 1h); entry on the retrace to the FVG edge; stop beyond the 3-bar pattern; target 2R or the
        nearest liquidity (session high/low) if >= 1.5R.
  Filters/management tested on both: SMT divergence (gold vs silver, EURUSD vs GBPUSD, Nasdaq vs S&P: the twin did NOT
        sweep its own pool), break-even at +1R, partial 50% at +1R then break-even.
Data: HistData.com 1-minute 2019 -> now (DEV 2019-2022, HOLDOUT 2023+). Spread on every trade, stop and target in the
same minute = stop first, max 4 hours per trade, one position at a time, max 3 a day.
PASS = dev exp >= 0.05R (n >= 150) AND holdout exp >= 0.05R (n >= 60) AND PF(all) >= 1.1 AND random p <= 0.05.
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

try:
    from numba import njit
except Exception:  # pragma: no cover
    def njit(*a, **k):
        return (lambda f: f) if not a or not callable(a[0]) else a[0]

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research"))
from edge_study import stats  # noqa: E402

OUT = ROOT / "research" / "results"
CACHE = ROOT / "research" / "cache_m1"
SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
START_YEAR = 2019
TODAY = pd.Timestamp.now("UTC").normalize()
SPREAD = {"XAUUSD": lambda p: max(0.30, 1e-4 * p), "XAGUSD": lambda p: 0.03, "EURUSD": lambda p: 0.00012,
          "GBPUSD": lambda p: 0.00016, "NSXUSD": lambda p: 1.5, "SPXUSD": lambda p: 0.5}
TWIN = {"XAUUSD": "XAGUSD", "EURUSD": "GBPUSD", "GBPUSD": "EURUSD", "NSXUSD": "SPXUSD"}
TRADE = ["XAUUSD", "EURUSD", "GBPUSD", "NSXUSD"]
MAXB = 240


def load_m1(sym: str) -> pd.DataFrame:
    import ts_study as hd
    parts = []
    for y in range(START_YEAR, TODAY.year + 1):
        p = CACHE / f"{sym}_{y}.npz"
        final = y < TODAY.year
        if p.exists() and final:
            z = np.load(p)
            parts.append(pd.DataFrame(z["v"].astype(np.float64), columns=["open", "high", "low", "close"],
                                      index=pd.to_datetime(z["t"], unit="s", utc=True)))
            continue
        ys = []
        for m in ([None] if final else list(range(1, TODAY.month + 1))):
            txt = hd._hd_get(sym.lower(), y, m)
            (hd.CACHE.parent / "histdata" / f"{sym.lower()}_{y}_{m or 0}.csv").unlink(missing_ok=True)
            if not txt:
                continue
            df = pd.read_csv(io.StringIO(txt), sep=";", header=None, names=["t", "open", "high", "low", "close", "v"])
            df.index = pd.to_datetime(df["t"], format="%Y%m%d %H%M%S").dt.tz_localize("UTC") + pd.Timedelta(hours=5)
            ys.append(df[["open", "high", "low", "close"]].astype(float))
        if ys:
            out = pd.concat(ys)
            if final:
                CACHE.mkdir(parents=True, exist_ok=True)
                np.savez_compressed(p, t=out.index.as_unit("s").asi8.astype(np.int64), v=out.to_numpy(np.float32))
            parts.append(out)
        print(f"   {sym} {y}: ok", flush=True)
    df = pd.concat(parts).sort_index()
    return df[~df.index.duplicated()]


@njit(cache=True)
def sim2(o, h, l, c, ei, d, entry, stop, tgt, mode, mb):
    """mode 0 = plain, 1 = break-even at +1R, 2 = 50% off at +1R then break-even. Returns R (before costs), exit bar."""
    risk = abs(entry - stop)
    n = len(c)
    end = min(n - 1, ei + mb)
    st = stop
    banked = 0.0
    frac = 1.0
    one_r = entry + d * risk
    hit1 = False
    for i in range(ei, end + 1):
        if d > 0:
            if l[i] <= st:
                return banked + frac * (st - entry) / risk, i
            if h[i] >= tgt:
                return banked + frac * (tgt - entry) / risk, i
            if mode > 0 and not hit1 and h[i] >= one_r:
                hit1 = True
                if mode == 2:
                    banked = 0.5
                    frac = 0.5
                st = entry
        else:
            if h[i] >= st:
                return banked + frac * (entry - st) / risk, i
            if l[i] <= tgt:
                return banked + frac * (entry - tgt) / risk, i
            if mode > 0 and not hit1 and l[i] <= one_r:
                hit1 = True
                if mode == 2:
                    banked = 0.5
                    frac = 0.5
                st = entry
    return banked + frac * (c[end] - entry) * d / risk, end


class M:
    def __init__(self, sym: str, m1: pd.DataFrame):
        self.sym = sym
        self.idx = m1.index
        self.t = m1.index.as_unit("s").asi8
        self.o, self.h, self.l, self.c = (m1[k].to_numpy(np.float64) for k in ("open", "high", "low", "close"))
        ny = self.idx.tz_convert("America/New_York")
        self.nymin = (ny.hour * 60 + ny.minute).to_numpy()
        self.day = pd.factorize(pd.Index((ny + pd.Timedelta(hours=6)).date))[0].astype(np.int64)
        c = m1["close"]
        tr = pd.concat([m1["high"] - m1["low"], (m1["high"] - c.shift()).abs(), (m1["low"] - c.shift()).abs()], axis=1).max(axis=1)
        self.atr = tr.rolling(70).mean().to_numpy() * np.sqrt(5)          # ~5m ATR from 1m bars
        # 5-bar fractals (confirmed 2 bars later)
        hh = pd.Series(self.h)
        ll = pd.Series(self.l)
        fh = (hh.shift(2) == hh.rolling(5).max()) & hh.notna()
        fl = (ll.shift(2) == ll.rolling(5).min()) & ll.notna()
        self.swing_hi = hh.shift(2).where(fh).ffill().to_numpy()       # last confirmed swing high price
        self.swing_lo = ll.shift(2).where(fl).ffill().to_numpy()
        h1 = m1.resample("1h", label="left", closed="left").agg({"close": "last"}).dropna()
        e20, e50 = h1["close"].ewm(span=20, adjust=False).mean(), h1["close"].ewm(span=50, adjust=False).mean()
        tr1 = pd.Series(np.where(e20 > e50, 1, -1), index=h1.index + pd.Timedelta(hours=1))
        self.h1dir = tr1.reindex(self.idx, method="ffill").fillna(0).to_numpy().astype(int)
        self.pools = self._pools()

    def _pools(self) -> dict:
        """Per trading day: Asia H/L, London H/L, previous day H/L."""
        nm, day = self.nymin, self.day
        df = pd.DataFrame({"d": day, "h": self.h, "l": self.l, "nm": nm})
        asia = df[(nm >= 19 * 60) | (nm < 0)]
        asia = df[((nm >= 19 * 60) & (nm < 24 * 60))]
        lon = df[(nm >= 120) & (nm < 300)]
        full = df.groupby("d").agg(H=("h", "max"), L=("l", "min"))
        out = {"asia_h": asia.groupby("d")["h"].max(), "asia_l": asia.groupby("d")["l"].min(),
               "lon_h": lon.groupby("d")["h"].max(), "lon_l": lon.groupby("d")["l"].min(),
               "pd_h": full["H"].shift(1), "pd_l": full["L"].shift(1)}
        return {k: v.reindex(range(day.max() + 1)).to_numpy() for k, v in out.items()}

    def cost(self, px):
        return SPREAD[self.sym](px)


def twin_swept(tw: M | None, ts: int, d: int, pool: str, day_t: int) -> bool | None:
    """Did the twin market also sweep the same pool by this minute? None if unknown."""
    if tw is None:
        return None
    k = np.searchsorted(tw.t, ts, side="right") - 1
    if k < 0 or abs(int(tw.t[k]) - ts) > 300:
        return None
    dd = tw.day[k]
    lvl = tw.pools[pool][dd]
    if not np.isfinite(lvl):
        return None
    a = np.searchsorted(tw.day, dd)                 # first bar of that trading day
    seg = tw.l[a:k + 1] if d > 0 else tw.h[a:k + 1]
    return bool(seg.min() < lvl) if d > 0 else bool(seg.max() > lvl)


def m2022_setups(m: M, tw: M | None) -> list[dict]:
    out = []
    nm = m.nymin
    n = len(m.c)
    pools_for = {"lon": [("asia", "asia_h", "asia_l"), ("pd", "pd_h", "pd_l")],
                 "ny": [("asia", "asia_h", "asia_l"), ("lon", "lon_h", "lon_l"), ("pd", "pd_h", "pd_l")]}
    day_starts = np.r_[0, np.where(np.diff(m.day) != 0)[0] + 1, n]
    for k in range(len(day_starts) - 1):
        a, b = day_starts[k], day_starts[k + 1]
        dd = m.day[a]
        used = set()
        for kz, lo_m, hi_m in (("lon", 120, 300), ("ny", 420, 630)):
            idx = np.arange(a, b)
            win = idx[(nm[idx] >= lo_m) & (nm[idx] < hi_m)]
            if not len(win):
                continue
            for pname, ph, pl in pools_for[kz]:
                for d, lvl in ((1, m.pools[pl][dd]), (-1, m.pools[ph][dd])):
                    if not np.isfinite(lvl) or (pname, d) in used:
                        continue
                    # the pool must still be intact at the window start
                    pre = np.arange(a, win[0])
                    if len(pre) and ((d > 0 and m.l[pre].min() < lvl) or (d < 0 and m.h[pre].max() > lvl)):
                        continue
                    sw = win[(m.l[win] < lvl)] if d > 0 else win[(m.h[win] > lvl)]
                    if not len(sw):
                        continue
                    s0 = int(sw[0])
                    used.add((pname, d))
                    ext = m.l[s0] if d > 0 else m.h[s0]
                    ref = m.swing_hi[s0] if d > 0 else m.swing_lo[s0]          # the swing to break (MSS)
                    if not np.isfinite(ref):
                        continue
                    for j in range(s0 + 1, min(n - 3, s0 + 31)):
                        ext = min(ext, m.l[j]) if d > 0 else max(ext, m.h[j])
                        if (d > 0 and m.c[j] > ref) or (d < 0 and m.c[j] < ref):
                            # displacement leg s0..j: find the last FVG in it
                            fvg = None
                            for q in range(j, s0 + 1, -1):
                                if d > 0 and m.l[q] > m.h[q - 2]:
                                    fvg = (m.h[q - 2], m.l[q], q)
                                    break
                                if d < 0 and m.h[q] < m.l[q - 2]:
                                    fvg = (m.l[q - 2], m.h[q], q)
                                    break
                            if fvg is None:
                                break
                            edge, far, q = fvg
                            size = abs(far - edge)
                            opp = {"asia": (m.pools["asia_h"][dd], m.pools["asia_l"][dd]),
                                   "lon": (m.pools["lon_h"][dd], m.pools["lon_l"][dd]),
                                   "pd": (m.pools["pd_h"][dd], m.pools["pd_l"][dd])}[pname]
                            smt = twin_swept(tw, int(m.t[s0]), d, pl if d > 0 else ph, dd)
                            out.append({"kz": kz, "pool": pname, "d": d, "sweep": s0, "mss": j, "edge": edge, "ce": (edge + far) / 2,
                                        "size_atr": size / m.atr[j] if m.atr[j] > 0 else 0, "ext": ext,
                                        "opp": opp[0] if d > 0 else opp[1], "smt": smt})
                            break
    return out


def sb_setups(m: M, tw: M | None) -> list[dict]:
    out = []
    nm = m.nymin
    n = len(m.c)
    day_starts = np.r_[0, np.where(np.diff(m.day) != 0)[0] + 1, n]
    for k in range(len(day_starts) - 1):
        a, b = day_starts[k], day_starts[k + 1]
        dd = m.day[a]
        idx = np.arange(a, b)
        for w0 in (180, 600, 840):
            win = idx[(nm[idx] >= w0) & (nm[idx] < w0 + 60)]
            for q in win:
                if q < a + 2:
                    continue
                d = m.h1dir[q]
                if d > 0 and m.l[q] > m.h[q - 2]:
                    edge, stop = m.h[q - 2], min(m.l[q - 2], m.l[q - 1])
                elif d < 0 and m.h[q] < m.l[q - 2]:
                    edge, stop = m.l[q - 2], max(m.h[q - 2], m.h[q - 1])
                else:
                    continue
                seg = slice(a, q + 1)
                liq = m.h[seg].max() if d > 0 else m.l[seg].min()        # nearest liquidity: today's extreme so far
                out.append({"kz": f"sb{w0 // 60}", "d": int(d), "fvg_bar": int(q), "edge": edge, "stopx": stop, "liq": liq,
                            "smt": None, "w_end": int(win[-1])})
                break
    return out


def run(m: M, setups: list[dict], model: str, p: dict) -> list[dict]:
    tr, free, per_day = [], -1, {}
    n = len(m.c)
    for s in setups:
        d = s["d"]
        if model == "m2022":
            if p["kz"] != "both" and s["kz"] != p["kz"]:
                continue
            if s["size_atr"] < p["fvgmin"]:
                continue
            if p["smt"] and s["smt"] is not False:
                continue                                         # SMT = the twin did NOT sweep
            lvl = s["edge"] if p["entry"] == "edge" else s["ce"]
            start = s["mss"] + 1
            stop = s["ext"] - d * 0.1 * m.atr[s["mss"]]
            last = min(n - 1, start + 30)
        else:
            if p["smt"]:
                continue
            lvl = s["edge"]
            start = s["fvg_bar"] + 1
            stop = s["stopx"] - d * 0.1 * m.atr[s["fvg_bar"]]
            last = min(n - 1, start + 30)
        if start <= free:
            continue
        fill = None
        for j in range(start, last + 1):
            if (d > 0 and m.l[j] <= stop) or (d < 0 and m.h[j] >= stop):
                break
            if (d > 0 and m.l[j] <= lvl) or (d < 0 and m.h[j] >= lvl):
                fill = j
                break
        if fill is None:
            continue
        px = min(m.o[fill], lvl) if d > 0 else max(m.o[fill], lvl)
        risk = (px - stop) * d
        if risk <= 0:
            continue
        if p["target"] == "liq":
            tgt = s["opp"] if model == "m2022" else s["liq"]
            if not np.isfinite(tgt) or (tgt - px) * d < 1.5 * risk:
                continue
        else:
            tgt = px + d * float(p["target"][:-1]) * risk
        if per_day.get(m.day[fill], 0) >= 3:
            continue
        # fill bar: the high/low may have come BEFORE the fill, so only the stop counts on that minute (no look-ahead)
        if (d > 0 and m.l[fill] <= stop) or (d < 0 and m.h[fill] >= stop) or fill + 1 >= n:
            rr, xb = -1.0, fill
        else:
            rr, xb = sim2(m.o, m.h, m.l, m.c, fill + 1, d, px, stop, tgt, {"none": 0, "be": 1, "partial": 2}[p["mgmt"]], MAXB)
        r = rr - m.cost(px) / risk
        tr.append({"bar": int(fill), "d": int(d), "r": float(r), "g": float(rr), "time": str(m.idx[fill]), "risk_atr": float(risk / m.atr[fill])})
        free = int(xb)
        per_day[m.day[fill]] = per_day.get(m.day[fill], 0) + 1
    return tr


def split(tr):
    return {"all": stats(tr), "dev": stats([x for x in tr if pd.Timestamp(x["time"]) < SPLIT]),
            "holdout": stats([x for x in tr if pd.Timestamp(x["time"]) >= SPLIT])}


def random_p(m: M, trades: list[dict], p: dict, reps: int = 200) -> float:
    if len(trades) < 30:
        return 1.0
    rng = np.random.default_rng(3)
    want = np.mean([t["r"] for t in trades])
    mins = np.array([m.nymin[t["bar"]] for t in trades])
    pool = {x: np.where(m.nymin == x)[0] for x in np.unique(mins)}
    ra = np.array([t["risk_atr"] for t in trades])
    dirs = np.array([t["d"] for t in trades])
    mode = {"none": 0, "be": 1, "partial": 2}[p["mgmt"]]
    rmult = 2.0 if p["target"] in ("liq", "2R") else float(p["target"][:-1])
    beat = 0
    for _ in range(reps):
        rs = []
        for k in range(len(trades)):
            c = pool[mins[k]]
            j = int(c[rng.integers(len(c))])
            if not np.isfinite(m.atr[j]):
                continue
            d = int(dirs[rng.integers(len(dirs))])
            risk = ra[rng.integers(len(ra))] * m.atr[j]
            px = m.o[j]
            rr, _ = sim2(m.o, m.h, m.l, m.c, j, d, px, px - d * risk, px + d * rmult * risk, mode, MAXB)
            rs.append(rr - m.cost(px) / risk)
        if rs and np.mean(rs) >= want:
            beat += 1
    return beat / reps


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    data = {}
    for sym in TRADE + ["XAGUSD", "SPXUSD"]:
        df = load_m1(sym)
        data[sym] = M(sym, df) if len(df) > 500000 else None
        print(f"{sym}: {len(df)} 1m bars ({time.time() - t0:.0f}s)", flush=True)
    g22 = [dict(zip(("kz", "fvgmin", "entry", "target", "mgmt", "smt"), v)) for v in
           itertools.product(("lon", "ny", "both"), (0.0, 0.3), ("edge", "ce"), ("liq", "2R", "3R"), ("none", "be", "partial"), (False, True))]
    gsb = [dict(zip(("target", "mgmt", "smt"), v)) for v in itertools.product(("liq", "2R", "3R"), ("none", "be", "partial"), (False,))]
    rep = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "markets": {}, "passed": []}
    for sym in TRADE:
        m = data[sym]
        if m is None:
            rep["markets"][sym] = {"error": "no data"}
            continue
        tw = data.get(TWIN[sym])
        s22, ssb = m2022_setups(m, tw), sb_setups(m, tw)
        print(f"{sym}: 2022-model setups {len(s22)} (smt known {sum(1 for s in s22 if s['smt'] is not None)}), silver-bullet {len(ssb)}", flush=True)
        rows = []
        for p in g22:
            tr = run(m, s22, "m2022", p)
            rows.append({"model": "2022", "p": p, **split(tr), "_tr": tr})
        for p in gsb:
            tr = run(m, ssb, "sb", p)
            rows.append({"model": "silver_bullet", "p": p, **split(tr), "_tr": tr})
        for r in rows:
            r["gross"] = round(float(np.mean([x["g"] for x in r["_tr"]])), 3) if r["_tr"] else None
        small = [r for r in rows if r["dev"].get("n", 0) >= 60]
        mr_small = [{"model": r["model"], "p": r["p"], "dev": r["dev"], "holdout": r["holdout"], "gross": r["gross"]}
                    for r in sorted(small, key=lambda r: -r["dev"]["exp"])[:12]]
        okd = [r for r in rows if r["dev"].get("n", 0) >= 150]
        pos = [r for r in okd if r["dev"]["exp"] > 0]
        best = max(okd, key=lambda r: r["dev"]["exp"]) if okd else None
        mr = {"setups": {"2022": len(s22), "silver_bullet": len(ssb)}, "configs": len(rows), "dev_positive": f"{len(pos)}/{len(okd)}",
              "top_n60": mr_small, "gross_median": float(np.median([r["gross"] for r in rows if r["gross"] is not None])),
              "top": [{"model": r["model"], "p": r["p"], "dev": r["dev"], "holdout": r["holdout"], "gross": r["gross"]} for r in sorted(okd, key=lambda r: -r["dev"]["exp"])[:10]],
              "by_model": {mod: {"median_dev_exp": float(np.median([r["dev"]["exp"] for r in okd if r["model"] == mod] or [np.nan])),
                                 "median_hold_exp": float(np.median([r["holdout"].get("exp", np.nan) for r in okd if r["model"] == mod] or [np.nan])),
                                 "median_wr": float(np.median([r["all"]["wr"] for r in okd if r["model"] == mod] or [np.nan]))}
                           for mod in ("2022", "silver_bullet")}}
        if best:
            d, h, a = best["dev"], best["holdout"], best["all"]
            ok = d["exp"] >= 0.05 and h.get("n", 0) >= 60 and h.get("exp", -9) >= 0.05 and (a.get("pf") or 0) >= 1.1
            pr = random_p(m, best["_tr"], best["p"]) if ok else None
            passed = bool(ok and pr is not None and pr <= 0.05)
            mr["best"] = {"model": best["model"], "p": best["p"], "dev": d, "holdout": h, "all": a, "random_p": pr, "pass": passed}
            if passed:
                rep["passed"].append({"market": sym, **mr["best"]})
                (OUT / f"ict2_trades_{sym}.json").write_text(json.dumps(best["_tr"][-400:]))
            print(f"  best {best['model']} {best['p']} dev {d} | hold {h} | p {pr} | PASS={passed}", flush=True)
        print(f"  dev-positive {len(pos)}/{len(okd)}; by model {mr['by_model']}", flush=True)
        rep["markets"][sym] = mr
        (OUT / "ict2_study.json").write_text(json.dumps(rep, indent=1, default=str))
    L = [f"# ICT round 2 (2022 model, Silver Bullet, SMT, BE/partials) on 1-minute data — {rep['generated']}", "",
         "DEV 2019-2022, HOLDOUT 2023+, spread on every trade, same-minute stop+target = stop first.", ""]
    for sym, mr in rep["markets"].items():
        if "error" in mr:
            L.append(f"## {sym}: {mr['error']}")
            continue
        L += [f"## {sym}", f"setups {mr['setups']}, configs {mr['configs']}, dev-positive {mr['dev_positive']}",
              f"medians: {json.dumps(mr['by_model'])}", "", "| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |", "|---|---|---|---|---|---|---|---|"]
        for r in mr["top"]:
            L.append(f"| {r['model']} | {r['p']} | {r['dev']['n']} | {r['dev']['wr']} | {r['dev']['exp']} | {r['holdout'].get('n', 0)} | {r['holdout'].get('wr')} | {r['holdout'].get('exp')} |")
        L += ["", f"gross (before spread) median R/trade over all configs: {mr['gross_median']}", "",
              "Smaller samples (dev n >= 60, NOT enough to pass, shown to see SMT / single-killzone variants):",
              "| model | params | dev n | dev WR | dev exp | hold n | hold exp | gross |", "|---|---|---|---|---|---|---|---|"]
        for r in mr["top_n60"]:
            L.append(f"| {r['model']} | {r['p']} | {r['dev']['n']} | {r['dev']['wr']} | {r['dev']['exp']} | {r['holdout'].get('n', 0)} | {r['holdout'].get('exp')} | {r['gross']} |")
        L += ["", f"best: {json.dumps(mr.get('best'), default=str)}", ""]
    L.append(f"PASSED: {[p['market'] for p in rep['passed']]}")
    (OUT / "ICT2_SUMMARY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
