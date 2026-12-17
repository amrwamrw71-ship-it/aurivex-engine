"""TS Strategy — «Turtle Soup in Time» (MR ROBIN), applied as written in the owner's book + video.

Book rules (كتاب T.S and the time), in order:
  0. Golden times (30m candles): 2:00, 2:30, 7:00, 7:30, 9:00, 9:30 AM.
     «Hour and half-hour rule»: each golden candle either sweeps the candle before it
     (2:00 sweeps 1:30's high/low) or is itself swept by the next half hour (2:30 sweeps 2:00).
     Video: first draw the previous candle's high/low (8:30). If 9:00 sweeps it, that is the setup;
     if not, wait for 9:30 to sweep 9:00. One setup per golden hour.
  1. 30m frame: the sweep must happen INSIDE a point of interest (HTF POI): OB, FVG or IFVG.
     Video: look on 30m first; if there is none on 30m, use the 1h frame.
  2. Lower frame (3m for gold, 1m for forex — from the video) to confirm the entry:
       Sweep  -> a false break of the high/low,
       MSS    -> price breaks the low/high that made the swept high/low,
       return -> price comes back above/below the break into an entry zone,
       Entry  -> OB or FVG or IFVG on the lower frame.
  3. Stop beyond the sweep extreme; target = the nearest liquidity on 1h (video: «اقرب سيوله على فريم
     الساعه»). If the stop is too big for the trade, do not enter (video).
  Golden rule (book): all conditions or no trade.

Extras from the video and the second book (حركة السوق الطبيعية والتلاعب), as switchable filters:
  - htf: 4h direction (trade with the 4h side; range = both).
  - smt: EURUSD vs GBPUSD divergence at the golden candles (one sweeps, the other doesn't).
  - abnormal: skip when the 30m market is «abnormal» — closes with wicks instead of bodies.

Times are New York time by default (ICT convention the book follows); the backtest also checks others.
Everything here is pure pandas, used by both the backtest (research/ts_study.py) and the live engine.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

GOLDEN_BLOCKS = [(2, 0), (7, 0), (9, 0)]      # each block = HH:00 candle then HH:30 candle
TZ_DEFAULT = "America/New_York"


@dataclass
class Params:
    tz: str = TZ_DEFAULT
    blocks: list = field(default_factory=lambda: list(GOLDEN_BLOCKS))
    min_rr: float = 1.0          # reward must be bigger than the risk
    max_rr: float = 10.0
    ltf_k: int = 2               # fractal size for lower-frame swings
    htf_k: int = 2               # fractal size for 1h liquidity
    zone_age_30m: int = 240      # bars (5 days)
    zone_age_1h: int = 240       # bars (10 days)
    fill_minutes: int = 90       # entry order lives this long after the MSS
    hold_hours: int = 12         # trade closed at market after this
    htf_filter: bool = False
    abnormal_filter: bool = False
    smt_filter: bool = False
    # strict = the owner's review (2026-12-17): every line of the book/video, no shortcuts:
    #  - hour candle swept the one before -> that hour is decided on it, no looking at the half hour (video)
    #  - the golden 30m candle must CLOSE back inside (false break, «تعيد السعر بسرعة»)
    #  - entry only where price comes back to the break level («رجوع السعر تحت/فوق الكسر»)
    #  - stop too big -> no trade (video): stop <= max_stop_atr x 30m ATR
    strict: bool = False
    max_stop_atr: float = 1.0
    break_tol_atr: float = 0.25


# ---------------------------------------------------------------- zones (OB / FVG / IFVG)
def zones(f: pd.DataFrame, max_age: int) -> pd.DataFrame:
    """Every OB/FVG/IFVG on frame f with when it formed and when it died (close through it).
    dir=-1 supply (for sells), +1 demand (for buys)."""
    o, h, l, c = (f[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = f.index
    n = len(f)
    out: list[dict] = []

    def death(i0: int, top: float, bot: float, d: int) -> int:
        # supply dies on a close above its top, demand on a close below its bottom
        end = min(n, i0 + 1 + max_age)
        seg = c[i0 + 1:end]
        hit = np.nonzero(seg > top)[0] if d == -1 else np.nonzero(seg < bot)[0]
        return i0 + 1 + int(hit[0]) if len(hit) else end

    for i in range(2, n):
        # FVG
        if l[i - 2] > h[i]:
            top, bot = l[i - 2], h[i]
            out.append({"kind": "FVG", "dir": -1, "top": top, "bot": bot, "born": i, "dies": death(i, top, bot, -1)})
        if h[i - 2] < l[i]:
            top, bot = l[i], h[i - 2]
            dies = death(i, top, bot, 1)
            out.append({"kind": "FVG", "dir": 1, "top": top, "bot": bot, "born": i, "dies": dies})
            if dies < n and dies - i <= max_age:     # closed through -> inverted FVG (now supply)
                out.append({"kind": "IFVG", "dir": -1, "top": top, "bot": bot, "born": dies,
                            "dies": death(dies, top, bot, -1)})
        if l[i - 2] > h[i]:
            top, bot = l[i - 2], h[i]
            dies = death(i, top, bot, -1)
            if dies < n and dies - i <= max_age:     # bearish FVG closed through -> demand IFVG
                out.append({"kind": "IFVG", "dir": 1, "top": top, "bot": bot, "born": dies,
                            "dies": death(dies, top, bot, 1)})
    for j in range(0, n - 1):
        # OB: last opposite candle before a displacement candle that closes beyond it
        if c[j] > o[j] and c[j + 1] < l[j]:
            out.append({"kind": "OB", "dir": -1, "top": h[j], "bot": l[j], "born": j + 1, "dies": death(j + 1, h[j], l[j], -1)})
        if c[j] < o[j] and c[j + 1] > h[j]:
            out.append({"kind": "OB", "dir": 1, "top": h[j], "bot": l[j], "born": j + 1, "dies": death(j + 1, h[j], l[j], 1)})
    step = t[1] - t[0]
    zdf = pd.DataFrame(out, columns=["kind", "dir", "top", "bot", "born", "dies"])
    if zdf.empty:
        return zdf.assign(born_t=pd.Series(dtype="datetime64[ns, UTC]"), dies_t=pd.Series(dtype="datetime64[ns, UTC]"))
    far = t[-1] + pd.Timedelta(days=3650)
    zdf["born_t"] = [t[b] + step if b < n else far for b in zdf["born"]]      # usable once that bar closed
    zdf["dies_t"] = [t[x] if x < n else far for x in zdf["dies"]]
    return zdf.sort_values("born_t").reset_index(drop=True)


def poi_hit(zs: pd.DataFrame, d: int, at: pd.Timestamp, level: float, extreme: float, max_age_td) -> dict | None:
    """A live zone of the right side that the sweep went into: for a sell (d=-1) a supply zone with
    bottom <= sweep extreme and top >= the swept level (mirror for buys). Newest zone first."""
    if zs is None or len(zs) == 0:
        return None
    m = (zs["dir"] == d) & (zs["born_t"] <= at) & (zs["dies_t"] > at) & (zs["born_t"] >= at - max_age_td)
    if d == -1:
        m &= (zs["bot"] <= extreme) & (zs["top"] >= level)
    else:
        m &= (zs["top"] >= extreme) & (zs["bot"] <= level)
    hit = zs[m]
    return None if hit.empty else hit.iloc[-1].to_dict()


# ---------------------------------------------------------------- swings / liquidity
def fractals(f: pd.DataFrame, k: int) -> tuple[np.ndarray, np.ndarray]:
    h, l = f["high"].to_numpy(), f["low"].to_numpy()
    n = len(f)
    hi = np.zeros(n, bool)
    lo = np.zeros(n, bool)
    for i in range(k, n - k):
        if h[i] == h[i - k:i + k + 1].max():
            hi[i] = True
        if l[i] == l[i - k:i + k + 1].min():
            lo[i] = True
    return hi, lo


def nearest_liquidity(h1: pd.DataFrame, hi: np.ndarray, lo: np.ndarray, k: int, at: pd.Timestamp,
                      d: int, entry: float, lookback: int = 240) -> float | None:
    """Nearest untaken 1h swing (equal-high/low pool) in the trade direction, known at time `at`."""
    idx = h1.index
    end = int(idx.searchsorted(at - pd.Timedelta(hours=1), side="right"))   # bars fully closed
    start = max(0, end - lookback)
    hs, ls = h1["high"].to_numpy(), h1["low"].to_numpy()
    best = None
    for i in range(start, end - k):            # fractal confirmed k bars later
        if d == 1 and hi[i] and hs[i] > entry and hs[i + 1:end].max(initial=-np.inf) <= hs[i]:
            best = hs[i] if best is None or hs[i] < best else best
        if d == -1 and lo[i] and ls[i] < entry and ls[i + 1:end].min(initial=np.inf) >= ls[i]:
            best = ls[i] if best is None or ls[i] > best else best
    return best


# ---------------------------------------------------------------- the lower-frame confirmation
def ltf_entry(ltf: pd.DataFrame, d: int, level: float, t0: pd.Timestamp, t1: pd.Timestamp, k: int,
              break_tol: float | None = None) -> dict | None:
    """Sweep of `level` between t0 and t1, then MSS, then the entry zone (FVG > IFVG > OB) of the break leg.
    d=-1 sell (level is a high being swept), +1 buy."""
    ix = ltf.index
    w = ltf.iloc[ix.searchsorted(t0 - pd.Timedelta(minutes=60)):ix.searchsorted(t1)]
    if len(w) < 10:
        return None
    o, h, l, c = (w[x].to_numpy() for x in ("open", "high", "low", "close"))
    tt = w.index
    first = int(tt.searchsorted(t0))
    n = len(w)
    # 1) sweep: the first bar inside the window that trades beyond the level
    sw = None
    for i in range(first, n):
        if (d == -1 and h[i] > level) or (d == 1 and l[i] < level):
            sw = i
            break
    if sw is None:
        return None
    ext_i = sw
    for i in range(sw, n):
        if (d == -1 and h[i] > h[ext_i]) or (d == 1 and l[i] < l[ext_i]):
            ext_i = i
        # 2) MSS: close through the swing that made the extreme (last confirmed opposite fractal before it)
        ref = None
        for j in range(ext_i - k, k - 1, -1):
            if d == -1 and l[j] == l[j - k:j + k + 1].min():
                ref = l[j]
                break
            if d == 1 and h[j] == h[j - k:j + k + 1].max():
                ref = h[j]
                break
        if ref is None or i <= ext_i:
            continue
        if (d == -1 and c[i] < ref) or (d == 1 and c[i] > ref):
            mss = i
            ext = h[ext_i] if d == -1 else l[ext_i]
            # 3) entry zone inside the break leg ext_i..mss
            zone = None
            if break_tol is not None:      # strict: the zone must sit at the broken level (price returns to the break)
                cands = []
                for m in range(ext_i + 2, mss + 1):
                    if d == -1 and l[m - 2] > h[m]:
                        cands.append(("FVG", h[m], l[m - 2]))
                    if d == 1 and h[m - 2] < l[m]:
                        cands.append(("FVG", l[m], h[m - 2]))
                for m in range(max(2, sw - 10), ext_i + 1):
                    if d == -1 and h[m - 2] < l[m] and (c[m + 1:mss + 1] < h[m - 2]).any():
                        cands.append(("IFVG", h[m - 2], l[m]))
                    if d == 1 and l[m - 2] > h[m] and (c[m + 1:mss + 1] > l[m - 2]).any():
                        cands.append(("IFVG", l[m - 2], h[m]))
                for m in range(ext_i, max(-1, ext_i - 10), -1):
                    if (d == -1 and c[m] > o[m]) or (d == 1 and c[m] < o[m]):
                        cands.append(("OB", l[m], h[m]) if d == -1 else ("OB", h[m], l[m]))
                        break
                ok = [z for z in cands if min(z[1], z[2]) <= ref + break_tol and max(z[1], z[2]) >= ref - break_tol
                      and ((d == -1 and z[1] > c[mss]) or (d == 1 and z[1] < c[mss]))]
                if not ok:
                    return None
                zone = min(ok, key=lambda z: abs(z[1] - ref))
            for m in (range(mss, ext_i + 1, -1) if zone is None else ()):   # newest FVG first (nearest the break)
                if d == -1 and l[m - 2] > h[m]:
                    zone = ("FVG", h[m], l[m - 2])
                    break
                if d == 1 and h[m - 2] < l[m]:
                    zone = ("FVG", l[m], h[m - 2])
                    break
            if zone is None:                               # IFVG: an FVG of the sweep leg closed through
                for m in range(max(2, sw - 10), ext_i + 1):
                    if d == -1 and h[m - 2] < l[m] and (c[m + 1:mss + 1] < h[m - 2]).any():
                        zone = ("IFVG", h[m - 2], l[m])
                    if d == 1 and l[m - 2] > h[m] and (c[m + 1:mss + 1] > l[m - 2]).any():
                        zone = ("IFVG", l[m - 2], h[m])
            if zone is None:                               # OB: last opposite candle at/before the extreme
                for m in range(ext_i, max(-1, ext_i - 10), -1):
                    if d == -1 and c[m] > o[m]:
                        zone = ("OB", l[m], h[m])
                        break
                    if d == 1 and c[m] < o[m]:
                        zone = ("OB", h[m], l[m])
                        break
            if zone is None:
                return None
            kind, entry, far = zone
            return {"sweep_t": tt[sw], "ext": float(ext), "ext_t": tt[ext_i], "mss_t": tt[mss], "mss_close": float(c[mss]),
                    "ref": float(ref), "zone": kind, "entry": float(entry), "zone_far": float(far),
                    "ready_t": tt[mss] + (tt[1] - tt[0])}
    return None


# ---------------------------------------------------------------- one golden block
def block_setups(day_local: pd.Timestamp, m30: pd.DataFrame, ltf: pd.DataFrame, zs30, zs60, h1, h1hi, h1lo,
                 p: Params, hour: int, minute: int = 0, h4: pd.DataFrame | None = None) -> dict | None:
    """Look at one golden hour (HH:00 then HH:30). Returns the setup (not yet filled) or None."""
    tz = p.tz
    t_hour = pd.Timestamp(day_local.date(), tz=tz) + pd.Timedelta(hours=hour, minutes=minute)
    candles = [(t_hour - pd.Timedelta(minutes=30), t_hour), (t_hour, t_hour + pd.Timedelta(minutes=30))]
    atr = None
    if p.strict:
        i0 = m30.index.searchsorted(t_hour.tz_convert("UTC") - pd.Timedelta(minutes=30))
        prev = m30.iloc[max(0, i0 - 14):i0]
        if len(prev) < 10:
            return None
        atr = float((prev["high"] - prev["low"]).mean())
    for ci, (prev_t, g_t) in enumerate(candles):
        pu, gu = prev_t.tz_convert("UTC"), g_t.tz_convert("UTC")
        if pu not in m30.index:          # the candle before must be closed (the golden one may still be forming)
            continue
        P = m30.loc[pu]
        g_end = gu + pd.Timedelta(minutes=30)
        sides = ((-1, float(P["high"])), (1, float(P["low"])))
        if p.strict:
            if gu not in m30.index:      # strict: the golden candle must have closed (false break check)
                return None
            G = m30.loc[gu]
            swept = [(d, lv) for d, lv in sides if (d == -1 and G["high"] > lv) or (d == 1 and G["low"] < lv)]
            sides = [(d, lv) for d, lv in swept if (d == -1 and G["close"] < lv) or (d == 1 and G["close"] > lv)]
            if ci == 0 and swept and not sides:
                return None              # the hour candle broke out for real (closed beyond): no turtle soup this hour
        found = None
        for d, level in sides:
            if p.htf_filter and h4 is not None:
                side = htf_side(h4, gu)
                if side != 0 and side != d:
                    continue
            if p.abnormal_filter and abnormal(m30, gu):
                continue
            e = ltf_entry(ltf, d, level, gu, g_end + pd.Timedelta(minutes=30), p.ltf_k,
                          p.break_tol_atr * atr if p.strict else None)
            if e is None or e["sweep_t"] >= g_end:
                continue                                        # the golden candle itself must make the sweep
            z = poi_hit(zs30, d, gu, level, e["ext"], pd.Timedelta(minutes=30 * p.zone_age_30m))
            tf_poi = "30m"
            if z is None:
                z = poi_hit(zs60, d, gu, level, e["ext"], pd.Timedelta(hours=p.zone_age_1h))
                tf_poi = "1h"
            if z is None:
                continue
            found = {"dir": d, "golden": g_t.strftime("%H:%M"), "prev": prev_t.strftime("%H:%M"), "level": level,
                     "poi": f"{z['kind']} {tf_poi}", **e}
            if p.strict:
                found["ready_t"] = max(found["ready_t"], g_end)   # the 30m false break is known at its close
                found["atr30"] = atr
            break
        if found:
            return found
        if p.strict and ci == 0 and sides:
            return None                  # video: the hour candle took the liquidity -> the half hour is not traded
    return None


def htf_side(h4: pd.DataFrame, at: pd.Timestamp) -> int:
    """4h direction from structure: last closed 4h close vs the 20-bar range mid and EMA50 (video: up / down / range)."""
    done = h4.iloc[max(0, h4.index.searchsorted(at - pd.Timedelta(hours=4), side="right") - 300):
                   h4.index.searchsorted(at - pd.Timedelta(hours=4), side="right")]
    if len(done) < 60:
        return 0
    c = done["close"]
    ema = c.ewm(span=50, adjust=False).mean()
    hh, ll = done["high"].iloc[-20:].max(), done["low"].iloc[-20:].min()
    mid = (hh + ll) / 2
    if c.iloc[-1] > ema.iloc[-1] and ema.iloc[-1] > ema.iloc[-6] and c.iloc[-1] > mid:
        return 1
    if c.iloc[-1] < ema.iloc[-1] and ema.iloc[-1] < ema.iloc[-6] and c.iloc[-1] < mid:
        return -1
    return 0


def abnormal(m30: pd.DataFrame, at: pd.Timestamp, n: int = 12) -> bool:
    """Second book: abnormal market = closes with wicks, not bodies. Average body/range of the last n 30m bars."""
    done = m30.iloc[max(0, m30.index.searchsorted(at) - n):m30.index.searchsorted(at)]
    if len(done) < n:
        return False
    rng = (done["high"] - done["low"]).replace(0, np.nan)
    body = (done["close"] - done["open"]).abs() / rng
    return float(body.mean()) < 0.40


def plan(setup: dict, h1, h1hi, h1lo, p: Params, spread: float) -> dict | None:
    """Stop beyond the sweep extreme, target = nearest 1h liquidity. None if the R:R rule fails."""
    d, entry = setup["dir"], setup["entry"]
    stop = setup["ext"] - d * spread          # a spread beyond the wick
    risk = (entry - stop) * d
    if risk <= spread * 1.5:
        return None
    if p.strict and setup.get("atr30") and risk > p.max_stop_atr * setup["atr30"]:
        return None                       # video: stop too big -> do not enter
    tgt = nearest_liquidity(h1, h1hi, h1lo, p.htf_k, setup["ready_t"], d, entry)
    if tgt is None:
        return None
    rr = (tgt - entry) * d / risk
    if rr < p.min_rr:
        return None
    if rr > p.max_rr:
        tgt = entry + d * p.max_rr * risk
        rr = p.max_rr
    return {**setup, "stop": float(stop), "target": float(tgt), "rr": float(rr)}


def resample(df1: pd.DataFrame, rule: str) -> pd.DataFrame:
    return df1.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
