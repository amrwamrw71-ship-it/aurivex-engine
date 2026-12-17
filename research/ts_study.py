"""Backtest of the TS Strategy («Turtle Soup in Time», MR ROBIN) on real 1-minute data, 2023 -> Dec 2026.

Data: HistData.com free 1-minute bars (Dukascopy blocked the runners) (gold XAUUSD + forex majors), UTC. 3m/30m/1h/4h are built from them.
Rules: aurivex/tsstrategy.py (the same code the live robot uses).
Honesty rules (same as the other Aurivex studies):
 - costs on every trade (the broker spread from config), stop and target in the same minute = LOSS,
 - entry is a resting order at the entry-zone edge, filled only if price trades there AFTER the MSS,
   cancelled if the target is reached first or after fill_minutes,
 - DEV = before 2025-07-01, HOLDOUT = 2025-07-01 onward, both reported as they come out,
 - control test: the same rules at NON-golden times, to see whether the golden times really matter.

Run: python research/ts_study.py            (writes research/results/ts_*.json and TS_SUMMARY.md)
"""
from __future__ import annotations

import concurrent.futures as cf
import io
import datetime as dt
import json
import lzma
import struct
import sys
import time
import urllib.request
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aurivex import tsstrategy as ts  # noqa: E402

OUT = ROOT / "research" / "results"
CACHE = ROOT / "research" / "cache" / "duka"
START = dt.date(2023, 1, 1)
FAILS = [0]
MISSING: list[str] = []
END = dt.date.today() - dt.timedelta(days=1)
SPLIT = pd.Timestamp("2025-07-01", tz="UTC")

# symbol: (dukascopy name, price scale, round-trip spread in price, entry frame)
SYMBOLS = {
    "XAUUSD": ("XAUUSD", 1000, 0.35, "3min"),
    "EURUSD": ("EURUSD", 100000, 0.00012, "1min"),
    "GBPUSD": ("GBPUSD", 100000, 0.00016, "1min"),
    "USDJPY": ("USDJPY", 1000, 0.016, "1min"),
    "AUDUSD": ("AUDUSD", 100000, 0.00014, "1min"),
    "GBPJPY": ("GBPJPY", 1000, 0.03, "1min"),
}


# ------------------------------------------------------------------ data
def _day(sym: str, day: dt.date) -> bytes:
    p = CACHE / sym / f"{day.isoformat()}.bi5"
    if p.exists():
        return p.read_bytes()
    url = f"https://datafeed.dukascopy.com/datafeed/{sym}/{day.year}/{day.month - 1:02d}/{day.day:02d}/BID_candles_min_1.bi5"
    for a in range(10):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
            time.sleep(0.15)                      # be polite: Dukascopy answers 429 to bursts
            return raw
        except urllib.error.HTTPError as e:
            if e.code == 404:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"")
                return b""
            FAILS[0] += 1
            time.sleep(min(60, 5 * (a + 1)) + (a * 1.7) % 3)
        except Exception:
            FAILS[0] += 1
            time.sleep(3 + a * 2)
    MISSING.append(f"{sym}/{day}")
    return b""


def _hd_get(pair: str, year: int, month: int | None) -> str:
    """HistData.com free 1-minute ASCII bars (time = EST, fixed UTC-5, no DST)."""
    import http.cookiejar
    import io
    import re
    import urllib.parse
    import zipfile
    p = CACHE.parent / "histdata" / f"{pair}_{year}_{month or 0}.csv"
    if p.exists():
        return p.read_text()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", "Mozilla/5.0")]
    path = f"/ascii/1-minute-bar-quotes/{pair}/{year}" + (f"/{month}" if month else "")
    url = "https://www.histdata.com/download-free-forex-historical-data/?" + path
    for a in range(4):
        try:
            html = op.open(url, timeout=60).read().decode("utf8", "ignore")
            form = dict(re.findall(r'<input type="hidden" name="(\w+)" id="\w+" value="([^"]*)"', html))
            if "tk" not in form:
                return ""
            req = urllib.request.Request("https://www.histdata.com/get.php", data=urllib.parse.urlencode(form).encode(),
                                         headers={"Referer": url})
            raw = op.open(req, timeout=180).read()
            z = zipfile.ZipFile(io.BytesIO(raw))
            txt = z.read([x for x in z.namelist() if x.endswith(".csv")][0]).decode()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(txt)
            return txt
        except Exception as e:
            print(f"   histdata {pair} {year}/{month}: {type(e).__name__} (try {a + 1})", flush=True)
            time.sleep(5 + 5 * a)
    MISSING.append(f"{pair}/{year}/{month}")
    return ""


def load(sym: str) -> pd.DataFrame:
    """1-minute bars from HistData.com (Dukascopy throttles/blocks GitHub runners)."""
    pair = sym.lower()
    parts = []
    for y in range(START.year, END.year + 1):
        jobs = [(y, None)] if y < END.year else [(y, m) for m in range(1, END.month + 1)]
        for yy, mm in jobs:
            txt = _hd_get(pair, yy, mm)
            if not txt:
                continue
            df = pd.read_csv(io.StringIO(txt), sep=";", header=None, names=["t", "open", "high", "low", "close", "v"])
            df.index = pd.to_datetime(df["t"], format="%Y%m%d %H%M%S").dt.tz_localize("UTC") + pd.Timedelta(hours=5)
            parts.append(df[["open", "high", "low", "close"]].astype(float))
            print(f"   {sym} {yy}/{mm or 'all'}: {len(df)} bars", flush=True)
    if not parts:
        return pd.DataFrame(columns=["open", "high", "low", "close"])
    df = pd.concat(parts)
    return df[~df.index.duplicated()].sort_index()


# ------------------------------------------------------------------ simulation
def simulate(m1: pd.DataFrame, tr: dict, p: ts.Params, spread: float) -> dict | None:
    d, entry, stop, tgt = tr["dir"], tr["entry"], tr["stop"], tr["target"]
    t0 = tr["ready_t"]
    w = m1.iloc[m1.index.searchsorted(t0):m1.index.searchsorted(t0 + pd.Timedelta(hours=p.hold_hours))]
    if w.empty:
        return None
    h, l, c, tt = w["high"].to_numpy(), w["low"].to_numpy(), w["close"].to_numpy(), w.index
    fill_dead = t0 + pd.Timedelta(minutes=p.fill_minutes)
    fi = None
    for i in range(len(w)):
        if tt[i] >= fill_dead:
            return None
        if (d == -1 and l[i] <= tgt) or (d == 1 and h[i] >= tgt):
            if not ((d == -1 and h[i] >= entry) or (d == 1 and l[i] <= entry)):
                return None                                     # target came first: order cancelled
        if (d == -1 and h[i] >= entry) or (d == 1 and l[i] <= entry):
            fi = i
            break
    if fi is None:
        return None
    risk = abs(entry - stop)
    for i in range(fi, len(w)):
        hs = (d == -1 and h[i] >= stop) or (d == 1 and l[i] <= stop)
        ht = (d == -1 and l[i] <= tgt) or (d == 1 and h[i] >= tgt)
        if i == fi and ht and not hs:
            # filled and target in the same minute: only count it if the target is beyond the fill side
            pass
        if hs:
            r = -1.0
            return {"t": str(tt[fi]), "r": r - spread / risk, "exit": "stop", "mins": i - fi}
        if ht:
            r = abs(tgt - entry) / risk
            return {"t": str(tt[fi]), "r": r - spread / risk, "exit": "target", "mins": i - fi}
    r = (c[-1] - entry) * d / risk
    return {"t": str(tt[fi]), "r": r - spread / risk, "exit": "time", "mins": len(w) - fi}


def run(sym: str, m1: pd.DataFrame, p: ts.Params, frames: dict, other: dict | None = None) -> list[dict]:
    spread = SYMBOLS[sym][2]
    m30, ltf, h1, h4, zs30, zs60, h1hi, h1lo = (frames[k] for k in ("m30", "ltf", "h1", "h4", "zs30", "zs60", "h1hi", "h1lo"))
    days = pd.date_range(m1.index[0].tz_convert(p.tz).normalize(), m1.index[-1].tz_convert(p.tz).normalize(), freq="D")
    out = []
    for day in days:
        if day.weekday() >= 5:
            continue
        for hh, mm in p.blocks:
            s = ts.block_setups(day, m30, ltf, zs30, zs60, h1, h1hi, h1lo, p, hh, mm, h4)
            if s is None:
                continue
            if p.smt_filter and other is not None:
                if not smt_ok(other, s, p):
                    continue
            tr = ts.plan(s, h1, h1hi, h1lo, p, spread)
            if tr is None:
                continue
            res = simulate(m1, tr, p, spread)
            if res is None:
                continue
            out.append({**res, "dir": tr["dir"], "golden": tr["golden"], "poi": tr["poi"], "zone": tr["zone"],
                        "rr": round(tr["rr"], 2)})
    return out


def smt_ok(other_m30: pd.DataFrame, s: dict, p: ts.Params) -> bool:
    """SMT (video): the other pair did NOT sweep the same previous candle at the same golden candle."""
    g = s["sweep_t"].floor("30min")
    prev = g - pd.Timedelta(minutes=30)
    if g not in other_m30.index or prev not in other_m30.index:
        return False
    G, P = other_m30.loc[g], other_m30.loc[prev]
    # EURUSD and GBPUSD move together, so a sell sweep of the high on one should fail on the other
    return not (G["high"] > P["high"]) if s["dir"] == -1 else not (G["low"] < P["low"])


def stats(tr: list[dict]) -> dict:
    if not tr:
        return {"n": 0}
    r = np.array([x["r"] for x in tr])
    wins = r[r > 0].sum()
    loss = -r[r < 0].sum()
    eq = np.cumsum(r)
    dd = float((np.maximum.accumulate(eq) - eq).max()) if len(eq) else 0.0
    streak = cur = 0
    for v in r:
        cur = cur + 1 if v < 0 else 0
        streak = max(streak, cur)
    return {"n": int(len(r)), "wr": round(float((r > 0).mean()) * 100, 1), "exp": round(float(r.mean()), 3),
            "pf": round(float(wins / loss), 2) if loss > 0 else None, "total_r": round(float(r.sum()), 1),
            "max_dd_r": round(dd, 1), "lose_streak": int(streak)}


def split(tr):
    dev = [x for x in tr if pd.Timestamp(x["t"]) < SPLIT]
    hold = [x for x in tr if pd.Timestamp(x["t"]) >= SPLIT]
    return {"all": stats(tr), "dev": stats(dev), "holdout": stats(hold)}


def frames_for(sym: str, m1: pd.DataFrame, p: ts.Params) -> dict:
    ltf_rule = SYMBOLS[sym][3]
    m30 = ts.resample(m1, "30min")
    h1 = ts.resample(m1, "1h")
    h4 = ts.resample(m1, "4h")
    ltf = m1 if ltf_rule == "1min" else ts.resample(m1, ltf_rule)
    hi, lo = ts.fractals(h1, p.htf_k)
    return {"m30": m30, "ltf": ltf, "h1": h1, "h4": h4, "zs30": ts.zones(m30, p.zone_age_30m),
            "zs60": ts.zones(h1, p.zone_age_1h), "h1hi": hi, "h1lo": lo}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    only = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] else list(SYMBOLS)
    base = ts.Params()
    variants = {
        "book_NY": base,                                                   # the book, New York time
        "book_NY_rr2": replace(base, min_rr=2.0),                          # + project rule: target >= 2R
        "book_NY_htf": replace(base, htf_filter=True),                     # + video: 4h direction
        "book_NY_abn": replace(base, abnormal_filter=True),                # + 2nd book: skip abnormal market
        "book_NY_htf_abn": replace(base, htf_filter=True, abnormal_filter=True),
        "book_Riyadh": replace(base, tz="Asia/Riyadh"),                    # same clock times, Mecca/Aden time
        "book_UTC": replace(base, tz="UTC"),
        "control_NY_other_times": replace(base, blocks=[(4, 0), (12, 0), (14, 0)]),   # NOT golden times
    }
    data = {}
    report = {"missing_days": 0, "generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "period": f"{START} -> {END}",
              "split": str(SPLIT.date()), "symbols": {}}
    for sym in only:
        t = time.time()
        m1 = load(sym)
        data[sym] = m1
        print(f"{sym}: {len(m1)} minutes {m1.index[0] if len(m1) else '-'} -> {m1.index[-1] if len(m1) else '-'}"
              f" first close {m1['close'].iloc[0] if len(m1) else '-'} ({time.time() - t:.0f}s)", flush=True)
    report["missing_days"] = len(MISSING)
    for sym in only:
        m1 = data[sym]
        if len(m1) < 10000:
            continue
        fr = frames_for(sym, m1, base)
        rep = {}
        for name, p in variants.items():
            t = time.time()
            tr = run(sym, m1, p, fr)
            rep[name] = split(tr)
            rep[name]["by_time"] = {g: stats([x for x in tr if x["golden"] == g]) for g in sorted({x["golden"] for x in tr})}
            rep[name]["by_zone"] = {z: stats([x for x in tr if x["zone"] == z]) for z in sorted({x["zone"] for x in tr})}
            if name == "book_NY":
                (OUT / f"ts_trades_{sym}.json").write_text(json.dumps(tr[-400:], default=str))
            print(f"  {sym} {name}: {rep[name]['all']} hold {rep[name]['holdout']} ({time.time() - t:.0f}s)", flush=True)
        if sym in ("EURUSD", "GBPUSD"):
            oth = "GBPUSD" if sym == "EURUSD" else "EURUSD"
            if oth in data and len(data[oth]) > 10000:
                om30 = ts.resample(data[oth], "30min")
                p = replace(base, smt_filter=True)
                tr = run(sym, m1, p, fr, om30)
                rep["book_NY_smt"] = split(tr)
                print(f"  {sym} book_NY_smt: {rep['book_NY_smt']['all']}", flush=True)
        report["symbols"][sym] = rep
        (OUT / "ts_study.json").write_text(json.dumps(report, indent=1, default=str))
    write_md(report)


def write_md(rep: dict) -> None:
    L = [f"# TS Strategy backtest — {rep['generated']}", "", f"Period {rep['period']}, holdout from {rep['split']}.",
         "R per trade after spread. Same-minute stop+target = loss.", ""]
    for sym, r in rep["symbols"].items():
        L += [f"## {sym}", "", "| variant | n | WR% | exp R | PF | total R | maxDD R | holdout n | holdout WR% | holdout exp R |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for v, s in r.items():
            a, h = s["all"], s["holdout"]
            L.append(f"| {v} | {a.get('n', 0)} | {a.get('wr', '-')} | {a.get('exp', '-')} | {a.get('pf', '-')} | "
                     f"{a.get('total_r', '-')} | {a.get('max_dd_r', '-')} | {h.get('n', 0)} | {h.get('wr', '-')} | {h.get('exp', '-')} |")
        L.append("")
    (OUT / "TS_SUMMARY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
