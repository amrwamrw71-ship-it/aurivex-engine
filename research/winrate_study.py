"""Win-rate study (2026-12-13): can Aurivex reach an 80-85% win rate, and at what cost?

Honest-research rules
- Real historical bars only (Binance spot klines; Yahoo GC=F for gold futures; PAXG as a long gold proxy).
- Every decision (filters, model, thresholds) is made on DEV data (< 2025-01-01).
  The HOLDOUT (2025-01-01 -> today) is touched once, at the end, and reported as-is.
- Costs on every trade (round-trip, % of price). Stop and target inside one bar = LOSS.
- Win rate is always reported next to expectancy (R/trade), profit factor, max drawdown (R),
  longest losing streak and trade count. A high win rate with negative expectancy is a loss.

Run:  python research/winrate_study.py  [--quick]
Writes research/results/*.json and research/results/SUMMARY.md
"""
from __future__ import annotations

import gzip
import io
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aurivex.quant.features import build  # noqa: E402
from aurivex.strategies import FUNCS  # noqa: E402

try:
    from numba import njit
except Exception:  # pragma: no cover
    def njit(*a, **k):
        return (lambda f: f) if not (a and callable(a[0])) else a[0]

OUT = ROOT / "research" / "results"
CACHE = ROOT / "research" / "cache"
OUT.mkdir(parents=True, exist_ok=True)
CACHE.mkdir(parents=True, exist_ok=True)
QUICK = "--quick" in sys.argv

SPLIT = pd.Timestamp("2025-01-01", tz="UTC")      # dev < SPLIT <= holdout
VALID = pd.Timestamp("2024-01-01", tz="UTC")      # inside dev: 2024 is the validation year for thresholds
START = "2020-01-01"
MAX_BARS = 48

# market -> (source, provider symbol, round-trip cost as a fraction of price, group)
MARKETS = {
    "XAUUSD": ("yahoo", "GC=F", 0.00025, "gold"),
    "PAXG":   ("binance", "PAXGUSDT", 0.0012, "gold"),
    "BTC":    ("binance", "BTCUSDT", 0.0012, "crypto"),
    "ETH":    ("binance", "ETHUSDT", 0.0012, "crypto"),
    "SOL":    ("binance", "SOLUSDT", 0.0015, "crypto"),
    "BNB":    ("binance", "BNBUSDT", 0.0015, "crypto"),
    "XRP":    ("binance", "XRPUSDT", 0.0015, "crypto"),
    "DOGE":   ("binance", "DOGEUSDT", 0.002, "meme"),
    "SHIB":   ("binance", "SHIBUSDT", 0.002, "meme"),
    "PEPE":   ("binance", "PEPEUSDT", 0.0025, "meme"),
    "WIF":    ("binance", "WIFUSDT", 0.0025, "meme"),
    "BONK":   ("binance", "BONKUSDT", 0.0025, "meme"),
    "FLOKI":  ("binance", "FLOKIUSDT", 0.0025, "meme"),
}
if QUICK:
    MARKETS = {k: MARKETS[k] for k in ("XAUUSD", "BTC", "DOGE")}
TFS = ["1h", "4h"]
STRATS = list(FUNCS)
SL_MULTS = (1.0, 1.5)
TARGETS = (0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)


# ------------------------------------------------------------------ data
def _get(url: str) -> bytes:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            print("  retry", attempt, url[:90], e, flush=True)
            time.sleep(2 + 3 * attempt)
    raise RuntimeError("download failed: " + url)


def binance(sym: str, interval: str = "1h") -> pd.DataFrame:
    start = int(pd.Timestamp(START, tz="UTC").timestamp() * 1000)
    rows = []
    while True:
        url = (f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval={interval}"
               f"&startTime={start}&limit=1000")
        k = json.loads(_get(url))
        if not k:
            break
        rows += k
        start = k[-1][0] + 1
        if len(k) < 1000:
            break
    df = pd.DataFrame(rows, columns=list("tohlcv") + ["ct", "qv", "n", "tb", "tq", "x"])
    df.index = pd.to_datetime(df["t"], unit="ms", utc=True)
    df = df[list("ohlcv")].astype(float)
    df.columns = ["open", "high", "low", "close", "volume"]
    return df


def yahoo(sym: str) -> pd.DataFrame:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1h&range=730d"
    j = json.loads(_get(url))["chart"]["result"][0]
    q = j["indicators"]["quote"][0]
    df = pd.DataFrame({"open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"],
                       "volume": q["volume"]}, index=pd.to_datetime(j["timestamp"], unit="s", utc=True))
    return df.dropna()


def load(name: str) -> pd.DataFrame:
    p = CACHE / f"{name}_1h.csv.gz"
    if p.exists():
        return pd.read_csv(p, index_col=0, parse_dates=True)
    src, sym, _, _ = MARKETS[name]
    df = binance(sym) if src == "binance" else yahoo(sym)
    df = df[~df.index.duplicated()].sort_index()
    df.to_csv(p, compression="gzip")
    return df


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    o = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return o.dropna()


# ------------------------------------------------------------------ simulation (numba)
@njit(cache=True)
def sim_fixed(hi, lo, cl, idx, d, entry, stop, risk, tgt_r, cost, max_bars):
    """Fixed stop / target. Returns R per candidate (no position overlap handling here)."""
    n = idx.size
    out = np.empty(n)
    last = hi.size - 1
    for k in range(n):
        i = idx[k]
        tg = entry[k] + d[k] * tgt_r * risk[k]
        r = np.nan
        end = min(i + max_bars, last)
        for j in range(i + 1, end + 1):
            hs = lo[j] <= stop[k] if d[k] == 1 else hi[j] >= stop[k]
            ht = hi[j] >= tg if d[k] == 1 else lo[j] <= tg
            if hs:
                r = -1.0
                break
            if ht:
                r = tgt_r
                break
        if np.isnan(r):
            r = (cl[end] - entry[k]) * d[k] / risk[k]
        out[k] = r - cost[k] * entry[k] / risk[k]
    return out


@njit(cache=True)
def sim_partial(hi, lo, cl, idx, d, entry, stop, risk, tp1_r, tp2_r, frac, cost, max_bars):
    """Close `frac` at TP1 and move the stop to entry; rest runs to TP2. Returns (R, reached_tp1)."""
    n = idx.size
    out = np.empty(n)
    hit1 = np.zeros(n)
    last = hi.size - 1
    for k in range(n):
        i = idx[k]
        t1 = entry[k] + d[k] * tp1_r * risk[k]
        t2 = entry[k] + d[k] * tp2_r * risk[k]
        sl = stop[k]
        phase = 0
        r = 0.0
        done = False
        end = min(i + max_bars, last)
        for j in range(i + 1, end + 1):
            if phase == 0:
                hs = lo[j] <= sl if d[k] == 1 else hi[j] >= sl
                h1 = hi[j] >= t1 if d[k] == 1 else lo[j] <= t1
                if hs:
                    r = -1.0
                    done = True
                    break
                if h1:
                    r = frac * tp1_r
                    phase = 1
                    hit1[k] = 1.0
                    sl = entry[k]
                    continue
            else:
                hs = lo[j] <= sl if d[k] == 1 else hi[j] >= sl
                h2 = hi[j] >= t2 if d[k] == 1 else lo[j] <= t2
                if hs:
                    done = True
                    break
                if h2:
                    r += (1 - frac) * tp2_r
                    done = True
                    break
        if not done:
            rem = 1.0 if phase == 0 else (1 - frac)
            r += rem * (cl[end] - entry[k]) * d[k] / risk[k]
        out[k] = r - cost[k] * entry[k] / risk[k]
    return out, hit1


@njit(cache=True)
def sim_sma_exit(hi, lo, cl, sma, atr, idx, d, entry, stop_atr, cost, max_bars):
    """Connors-style exit: leave at the close once price is back over (under) the 5-bar SMA.
    Protective stop at stop_atr x ATR; time cap max_bars. Returns (R in units of the stop distance, bars held)."""
    n = idx.size
    out = np.empty(n)
    held = np.empty(n, np.int64)
    last = hi.size - 1
    for k in range(n):
        i = idx[k]
        risk = stop_atr * atr[i]
        sl = entry[k] - d[k] * risk
        end = min(i + max_bars, last)
        r = np.nan
        h = end - i
        for j in range(i + 1, end + 1):
            if (lo[j] <= sl) if d[k] == 1 else (hi[j] >= sl):
                r = -1.0
                h = j - i
                break
            if d[k] * (cl[j] - sma[j]) > 0:
                r = (cl[j] - entry[k]) * d[k] / risk
                h = j - i
                break
        if np.isnan(r):
            r = (cl[end] - entry[k]) * d[k] / risk
        out[k] = r - cost[k] * entry[k] / risk
        held[k] = h
    return out, held


@njit(cache=True)
def bars_held(hi, lo, idx, d, stop, entry, risk, tgt_r, max_bars):
    n = idx.size
    out = np.empty(n, np.int64)
    last = hi.size - 1
    for k in range(n):
        i = idx[k]
        tg = entry[k] + d[k] * tgt_r * risk[k]
        end = min(i + max_bars, last)
        h = end - i
        for j in range(i + 1, end + 1):
            if (lo[j] <= stop[k] if d[k] == 1 else hi[j] >= stop[k]) or (hi[j] >= tg if d[k] == 1 else lo[j] <= tg):
                h = j - i
                break
        out[k] = h
    return out


# ------------------------------------------------------------------ stats
def stats(r: np.ndarray, months: float | None = None) -> dict:
    r = np.asarray(r, float)
    n = r.size
    if n == 0:
        return {"n": 0}
    w = r > 0
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
    streak = best = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)
    p = w.mean()
    z = 1.96
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    gl = -r[~w].sum()
    out = {"n": int(n), "win_rate": round(float(p), 4), "wr_low95": round(c - h, 4), "wr_high95": round(c + h, 4),
           "expectancy_R": round(float(r.mean()), 4), "total_R": round(float(eq[-1]), 2),
           "profit_factor": round(float(r[w].sum() / gl), 3) if gl > 0 else None,
           "max_dd_R": round(dd, 2), "max_losing_streak": int(best)}
    if months:
        out["trades_per_month"] = round(n / months, 2)
    return out


# ------------------------------------------------------------------ meta-label features
META_COLS = ["rsi", "rsi2", "adx", "atr_pct", "bb_width_pct", "htf_trend", "htf_rsi", "htf_adx", "trend_struct"]


def meta_features(f: pd.DataFrame, c: pd.DataFrame, strat_id: int, d: np.ndarray) -> pd.DataFrame:
    row = f.loc[c.index]
    a = row["atr"].to_numpy()
    cl = row["close"].to_numpy()
    X = pd.DataFrame(index=c.index)
    for col in META_COLS:
        X[col] = row[col].to_numpy(dtype=float)
    X["dir"] = d
    X["strat"] = strat_id
    for e in ("ema20", "ema50", "ema200", "vwap50"):
        X["dist_" + e] = d * (cl - row[e].to_numpy()) / a
    X["macd_h"] = d * row["macd_hist"].to_numpy() / a
    X["risk_atr"] = c["risk"].to_numpy() / a
    X["atr_rel"] = a / cl
    X["htf_agree"] = d * row["htf_trend"].to_numpy()
    for k in (3, 12, 48):
        X[f"ret{k}"] = d * (cl - f["close"].shift(k).loc[c.index].to_numpy()) / a
    X["hour"] = c.index.hour
    X["dow"] = c.index.dayofweek
    v = row["volume"].to_numpy()
    vm = row["vol_ma"].to_numpy()
    X["vol_ratio"] = np.where(vm > 0, v / np.where(vm > 0, vm, 1), 1.0)
    X["regime_trend"] = d * np.where(row["regime"] == "trend_up", 1, np.where(row["regime"] == "trend_down", -1, 0))
    X["regime_quiet"] = (row["regime"] == "quiet").astype(int).to_numpy()
    X["regime_vol"] = (row["regime"] == "volatile").astype(int).to_numpy()
    return X


# ------------------------------------------------------------------ main study
def main() -> None:
    t0 = time.time()
    frames: dict[tuple[str, str], pd.DataFrame] = {}
    data_info = {}
    for name in MARKETS:
        try:
            h1 = load(name)
        except Exception as e:  # noqa: BLE001
            print("skip", name, e, flush=True)
            continue
        h4, d1 = resample(h1, "4h"), resample(h1, "1D")
        data_info[name] = {"first": str(h1.index[0]), "last": str(h1.index[-1]), "bars_1h": len(h1)}
        for tf, df, htf, htf_tf in (("1h", h1, h4, "4h"), ("4h", h4, d1, "1d")):
            if len(df) < 1200:
                continue
            frames[(name, tf)] = build(df, htf, htf_tf)
        print(f"data {name}: {len(h1)} 1h bars {h1.index[0]} -> {h1.index[-1]}  ({time.time()-t0:.0f}s)", flush=True)
    json.dump(data_info, open(OUT / "data.json", "w"), indent=1)

    # ---- generate every candidate once (per market/tf/strategy/sl_mult) and simulate all targets
    recs = []   # one row per candidate x sl_mult with R for every target + management variants + meta features
    feats = []
    for (name, tf), f in frames.items():
        cost_pct = MARKETS[name][2]
        hi, lo, cl = (f[c].to_numpy(float) for c in ("high", "low", "close"))
        pos = pd.Series(np.arange(len(f)), index=f.index)
        for sid, strat in enumerate(STRATS):
            for slm in SL_MULTS:
                c = FUNCS[strat](f, r_target=1.0, sl_mult=slm)
                if c.empty:
                    continue
                c = c[c["risk"] > 0.15 * f["atr"].reindex(c.index)]
                c = c[c.index >= f.index[250]]  # indicator warm-up
                c = c[~c.index.duplicated(keep="first")]
                if c.empty:
                    continue
                idx = pos.loc[c.index].to_numpy(np.int64)
                d = c["direction"].to_numpy(np.int64)
                e, s, rk = (c[k].to_numpy(float) for k in ("entry", "stop", "risk"))
                cost = np.full(len(c), cost_pct)
                row = {"market": name, "group": MARKETS[name][3], "tf": tf, "strat": strat, "sl": slm,
                       "time": c.index, "bar": idx, "dir": d}
                for tr in TARGETS:
                    row[f"R_{tr}"] = sim_fixed(hi, lo, cl, idx, d, e, s, rk, tr, cost, MAX_BARS)
                    row[f"H_{tr}"] = bars_held(hi, lo, idx, d, s, e, rk, tr, MAX_BARS)
                for t1, t2 in ((1.0, 3.0), (1.0, 2.0), (0.5, 2.0), (2.0, 3.0)):
                    rp, h1 = sim_partial(hi, lo, cl, idx, d, e, s, rk, t1, t2, 0.5, cost, MAX_BARS)
                    row[f"P_{t1}_{t2}"] = rp
                    row[f"P1_{t1}_{t2}"] = h1
                for sa in (2.0, 3.0):
                    rx, hx = sim_sma_exit(hi, lo, cl, f["sma5"].to_numpy(float), f["atr"].to_numpy(float),
                                          idx, d, e, sa, cost, 20)
                    row[f"X_{sa}"] = rx
                    row[f"HX_{sa}"] = hx
                recs.append(pd.DataFrame(row))
                feats.append(meta_features(f, c, sid, d).reset_index(drop=True))
        print(f"sim {name} {tf} done ({time.time()-t0:.0f}s)", flush=True)
    T = pd.concat(recs, ignore_index=True)
    X = pd.concat(feats, ignore_index=True)
    T["holdout"] = T["time"] >= SPLIT
    T["valid"] = (T["time"] >= VALID) & ~T["holdout"]
    T.to_pickle(CACHE / "trades.pkl")
    print("candidates:", len(T), flush=True)

    def months(mask) -> float:
        t = T.loc[mask, "time"]
        return max(1.0, (t.max() - t.min()).days / 30.4) if len(t) else 1.0

    def stream(mask: pd.Series, col: str, hcol: str | None) -> np.ndarray:
        """R of the trades taken with one open position per (market, tf, strat, sl) stream, in time order."""
        sub = T.loc[mask & (T["sl"] == 1.0)].sort_values(["market", "tf", "strat", "sl", "bar"])
        keep = np.zeros(len(sub), bool)
        hold = sub[hcol].to_numpy() if hcol else np.full(len(sub), MAX_BARS)
        bars = sub["bar"].to_numpy()
        keys = (sub["market"] + sub["tf"] + sub["strat"] + sub["sl"].astype(str)).to_numpy()
        busy, last_key = -1, None
        for k in range(len(sub)):
            if keys[k] != last_key:
                busy, last_key = -1, keys[k]
            if bars[k] > busy:
                keep[k] = True
                busy = bars[k] + hold[k]
        out = sub.loc[keep]
        return out.sort_values("time")[col].to_numpy(), out.index.to_numpy()

    results: dict = {"generated": pd.Timestamp.now("UTC").isoformat(), "split": str(SPLIT), "markets": list(data_info)}

    # ---- E1: the frontier. Raw strategies, every target, DEV and HOLDOUT, per group.
    e1 = []
    for grp in ["all", "gold", "crypto", "meme"]:
        gm = (T["group"] == grp) if grp != "all" else pd.Series(True, index=T.index)
        for tr in TARGETS:
            for part, pm in (("dev", ~T["holdout"]), ("holdout", T["holdout"])):
                r, _ = stream(gm & pm, f"R_{tr}", f"H_{tr}")
                e1.append({"group": grp, "target_R": tr, "part": part, **stats(r, months(gm & pm))})
    results["E1_frontier_all_signals"] = e1
    print("E1 done", flush=True)

    # ---- E1b: best single (market, tf, strategy, sl, target) picked on DEV, then shown on HOLDOUT
    # (classic cherry-pick test: how much of the dev win rate survives?)
    picks = []
    for (m, tf, st, sl), g in T.groupby(["market", "tf", "strat", "sl"]):
        for tr in TARGETS:
            dm = g.index[~g["holdout"]]
            hm = g.index[g["holdout"]]
            rd = g.loc[dm].sort_values("time")[f"R_{tr}"].to_numpy()
            if rd.size < 40:
                continue
            sd = stats(rd)
            if sd["expectancy_R"] <= 0.05:
                continue
            rh = g.loc[hm].sort_values("time")[f"R_{tr}"].to_numpy()
            picks.append({"market": m, "tf": tf, "strat": st, "sl": sl, "target_R": tr,
                          "dev": sd, "holdout": stats(rh), "_rh": rh})
    picks.sort(key=lambda p: -p["dev"]["win_rate"])
    results["E1b_top_dev_picks_then_holdout"] = picks[:40]
    results["E1b_count_tested"] = int(T.groupby(["market", "tf", "strat", "sl"]).ngroups * len(TARGETS))
    hi_dev = [p for p in picks if p["dev"]["win_rate"] >= 0.8 and p["dev"]["n"] >= 40]
    results["E1b_dev_wr80_count"] = len(hi_dev)
    pooled = [p.pop("_rh") for p in hi_dev]
    results["E1b_dev_wr80_holdout_pooled"] = stats(np.concatenate(pooled)) if pooled else None
    for p in picks:
        p.pop("_rh", None)
    print("E1b done", flush=True)

    # ---- E2: confluence (>=2 different strategies, same market/tf/direction, within 3 bars)
    e2 = []
    base = T[T["sl"] == 1.0].copy()
    base = base.sort_values(["market", "tf", "dir", "bar"])
    base["conf"] = False
    for (m, tf, d), g in base.groupby(["market", "tf", "dir"]):
        bars = g["bar"].to_numpy()
        strats = g["strat"].to_numpy()
        arr = np.zeros(len(g), bool)
        for k in range(len(g)):
            lo_ = np.searchsorted(bars, bars[k] - 3)
            arr[k] = len(set(strats[lo_:k + 1])) >= 2
        base.loc[g.index, "conf"] = arr
    T["conf"] = False
    T.loc[base.index[base["conf"]], "conf"] = True
    for tr in (0.5, 1.0, 2.0, 3.0):
        for part, pm in (("dev", ~T["holdout"]), ("holdout", T["holdout"])):
            msk = pm & T["conf"]
            r, _ = stream(msk, f"R_{tr}", f"H_{tr}")
            e2.append({"target_R": tr, "part": part, **stats(r, months(msk))})
    results["E2_confluence"] = e2
    print("E2 done", flush=True)

    # ---- E3: management (partial close at TP1 + stop to entry)
    e3 = []
    for t1, t2 in ((1.0, 3.0), (1.0, 2.0), (0.5, 2.0), (2.0, 3.0)):
        col = f"P_{t1}_{t2}"
        for part, pm in (("dev", ~T["holdout"]), ("holdout", T["holdout"])):
            r, ids = stream(pm, col, f"H_{t2}")
            s = stats(r, months(pm))
            loss_rate = float((r < -0.05).mean()) if r.size else None
            reached = float(T.loc[ids, f"P1_{t1}_{t2}"].mean()) if r.size else None
            e3.append({"tp1_R": t1, "tp2_R": t2, "part": part, **s,
                       "reached_tp1_rate": round(reached, 4) if reached is not None else None,
                       "not_a_loss_rate": round(1 - loss_rate, 4) if loss_rate is not None else None})
    results["E3_partial_take_profit"] = e3
    print("E3 done", flush=True)

    # ---- E4: meta-labeling. Model trained on DEV-train (< 2024), threshold chosen on 2024, holdout once.
    from sklearn.ensemble import HistGradientBoostingClassifier
    e4 = []
    train = ~T["holdout"] & ~T["valid"]
    for tr in (0.5, 1.0, 2.0, 3.0):
        y = (T[f"R_{tr}"] > 0).astype(int)
        clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                             min_samples_leaf=200, l2_regularization=1.0, random_state=7)
        # purge: drop training rows whose trade could still be open at the 2024 boundary
        purge = train & (T["time"] < VALID - pd.Timedelta(days=9))
        clf.fit(X.loc[purge], y[purge])
        p = clf.predict_proba(X)[:, 1]
        T[f"p_{tr}"] = p
        best = None
        rows = []
        for th in (0.0, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9):
            vm = T["valid"] & (T[f"p_{tr}"] >= th)
            rv, _ = stream(vm, f"R_{tr}", f"H_{tr}")
            sv = stats(rv, months(vm))
            rows.append({"threshold": th, "valid_2024": sv})
            if sv.get("n", 0) >= 100 and sv["expectancy_R"] > 0 and (best is None or sv["expectancy_R"] > best[1]):
                best = (th, sv["expectancy_R"])
        # holdout once, at the chosen threshold AND at the highest-win-rate thresholds for transparency
        for th in sorted({best[0] if best else 0.5, 0.7, 0.8, 0.9}):
            hm = T["holdout"] & (T[f"p_{tr}"] >= th)
            rh, _ = stream(hm, f"R_{tr}", f"H_{tr}")
            e4.append({"target_R": tr, "threshold": th, "chosen_on_2024": bool(best and th == best[0]),
                       "holdout": stats(rh, months(hm))})
        e4.append({"target_R": tr, "validation_curve": rows})
    results["E4_meta_label"] = e4
    print("E4 done", flush=True)

    # ---- E5: per-group holdout for the chosen meta filters (gold / crypto / meme)
    e5 = []
    for item in [x for x in e4 if x.get("chosen_on_2024")]:
        tr, th = item["target_R"], item["threshold"]
        for grp in ("gold", "crypto", "meme"):
            hm = T["holdout"] & (T[f"p_{tr}"] >= th) & (T["group"] == grp)
            rh, _ = stream(hm, f"R_{tr}", f"H_{tr}")
            e5.append({"target_R": tr, "threshold": th, "group": grp, "holdout": stats(rh, months(hm))})
    results["E5_meta_by_group"] = e5

    # ---- E6: classic mean-reversion with a time/SMA exit (Connors RSI-2 style), no fixed target
    e6 = []
    for strat in ("rsi2_pullback", "range_reversion", "liquidity_sweep", "ALL"):
        sm = (T["strat"] == strat) if strat != "ALL" else pd.Series(True, index=T.index)
        for sa in (2.0, 3.0):
            for grp in ("all", "gold", "crypto", "meme"):
                gm = sm & ((T["group"] == grp) if grp != "all" else True)
                for part, pm in (("dev", ~T["holdout"]), ("holdout", T["holdout"])):
                    r, _ = stream(gm & pm, f"X_{sa}", f"HX_{sa}")
                    e6.append({"strat": strat, "stop_atr": sa, "group": grp, "part": part, **stats(r, months(gm & pm))})
    results["E6_sma_exit_mean_reversion"] = e6
    print("E6 done", flush=True)

    results["runtime_min"] = round((time.time() - t0) / 60, 1)
    json.dump(results, open(OUT / "results.json", "w"), indent=1, default=str)
    write_summary(results)
    print("ALL DONE", results["runtime_min"], "min", flush=True)


def _line(s: dict) -> str:
    if not s or not s.get("n"):
        return "n=0"
    return (f"n={s['n']} WR={s['win_rate']:.1%} (95%: {s['wr_low95']:.0%}-{s['wr_high95']:.0%}) "
            f"exp={s['expectancy_R']:+.3f}R PF={s['profit_factor']} DD={s['max_dd_R']}R "
            f"streak={s['max_losing_streak']} /mo={s.get('trades_per_month')}")


def write_summary(res: dict) -> None:
    L = ["# Win-rate study results", "", f"Generated {res['generated']}. Holdout starts {res['split']}.", ""]
    L.append("## E1 All signals of all 10 strategies (no filter), by target")
    for x in res["E1_frontier_all_signals"]:
        L.append(f"- {x['group']:6} TP {x['target_R']}R {x['part']:7}: {_line(x)}")
    L.append("")
    L.append(f"## E1b Best single setups picked on dev (tested {res['E1b_count_tested']} combos)")
    L.append(f"Setups with dev WR >= 80%: {res['E1b_dev_wr80_count']}; their pooled holdout: {_line(res['E1b_dev_wr80_holdout_pooled'])}")
    for p in res["E1b_top_dev_picks_then_holdout"][:20]:
        L.append(f"- {p['market']} {p['tf']} {p['strat']} sl{p['sl']} TP{p['target_R']}R | dev {_line(p['dev'])} | HOLDOUT {_line(p['holdout'])}")
    L.append("")
    L.append("## E2 Confluence (2+ strategies agree within 3 bars)")
    for x in res["E2_confluence"]:
        L.append(f"- TP {x['target_R']}R {x['part']:7}: {_line(x)}")
    L.append("")
    L.append("## E3 Partial take-profit (close half at TP1, stop to entry)")
    for x in res["E3_partial_take_profit"]:
        L.append(f"- TP1 {x['tp1_R']}R / TP2 {x['tp2_R']}R {x['part']:7}: {_line(x)} reachedTP1={x['reached_tp1_rate']} notLoss={x['not_a_loss_rate']}")
    L.append("")
    L.append("## E4 Meta-label filter (gradient boosting, trained < 2024, threshold picked on 2024, holdout 2025+)")
    for x in res["E4_meta_label"]:
        if "holdout" in x:
            L.append(f"- TP {x['target_R']}R p>={x['threshold']}{' (chosen)' if x['chosen_on_2024'] else ''}: HOLDOUT {_line(x['holdout'])}")
    L.append("")
    L.append("## E5 Chosen meta filter, holdout by market group")
    for x in res["E5_meta_by_group"]:
        L.append(f"- TP {x['target_R']}R p>={x['threshold']} {x['group']}: {_line(x['holdout'])}")
    L.append("")
    L.append("## E6 Mean reversion, exit on close back over SMA5 (stop = k x ATR, max 20 bars)")
    for x in res["E6_sma_exit_mean_reversion"]:
        L.append(f"- {x['strat']} stop {x['stop_atr']}ATR {x['group']:6} {x['part']:7}: {_line(x)}")
    (OUT / "SUMMARY.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
