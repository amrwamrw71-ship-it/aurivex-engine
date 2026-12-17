"""JJ Simon «Fair Pricing» 1-minute scalping strategy (Chart Fanatics, video KHEQ5g55dQ4), coded rule by rule.

Every rule below is quoted from the video, in order. All candles are 1-minute and only CLOSED candles count
("as soon as it hits the next minute you know the candle closed").

 1. Market: NQ (Nasdaq-100 futures). Points below are NQ points; other markets get the same size scaled by
    their own 1-minute volatility (Params.scale = price units per NQ point).
 2. Sessions: "first 90 minutes of every single session. New York, Asia, New York PM" (+ "works for London").
    New York 9:30, New York PM 2:00 PM, Asia = the 6:00 PM (NY) futures re-open, London 3:00 AM. NY clock.
 3. Fair price = the opening price of the session ("I see this is the fair price, I trade toward and from it").
    Fair price "is always based on the latest most recent session open". News: expected 8:30 red-folder news
    makes the PRE-NEWS price the fair price (Params.news: an 8:30 candle >= news_mult x the normal candle).
 4. Trade 1, continuation (once per session): "the color of the first candle, as long as it breaks structure
    of the previous candles", in line with the bias "reversion of the previous 6 to 12 hours" -> SL 25 / TP 38.
    "If the opening candle is larger than 25 points" -> SL 50 / TP 76 (half size, same money risk).
 5. Reversion trades back toward the fair price:
     - displacement candle: body bigger than the previous candle's body AND close beyond the previous candle's
       wick, and it must displace a candle of the OTHER colour ("not displacement because it's not displacing
       the red candle");
     - break of structure (BOS): a structure high/low is a wick higher/lower than the candle before AND the
       candle after; a candle CLOSE through it toward the fair price is the entry.
    Evaluation mode: displacement or BOS, static 25 SL / 38 TP ("never less than 25 points in New York").
    Funded/live mode: BOS only, static stop, target = the fair price.
    No entry when price is already at the fair price ("too close to fair price").
 6. "Three losses in a row in one session" -> done for that session. One trade at a time.
 7. Trades are only taken inside the 90 minutes (after 11:00 the 9:30 price is not a target any more).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

SESSIONS = {"NY": (9, 30), "PM": (14, 0), "ASIA": (18, 0), "LONDON": (3, 0)}


@dataclass
class Params:
    tz: str = "America/New_York"
    sessions: tuple = ("NY", "ASIA", "PM")
    window_min: int = 90
    sl_pts: float = 25.0
    tp_pts: float = 38.0
    big_sl_pts: float = 50.0
    big_tp_pts: float = 76.0
    mode: str = "eval"              # "eval" = displacement + BOS, static TP; "live" = BOS only, TP = fair price
    continuation: bool = True
    bias_filter: bool = True        # continuation must be the reversion of the last 6-12 hours
    bias_hours: tuple = (6, 12)
    reversion: bool = True
    news: bool = False              # 8:30 news candle -> pre-news price is the NY fair price
    news_mult: float = 4.0
    pm_fair: str = "open"           # "open" (latest session open) or "930" (video: trade 2 PM back to 9:30)
    max_losses: int = 3
    hold_min: int = 600
    scale: float = 1.0              # price units per NQ point (1.0 on NQ itself)
    extra: dict = field(default_factory=dict)


def _swings(h: np.ndarray, l: np.ndarray):
    """Structure high/low: wick above/below the candle before and the candle after (index = the middle candle)."""
    sh = np.zeros(len(h), bool)
    sl = np.zeros(len(h), bool)
    sh[1:-1] = (h[1:-1] > h[:-2]) & (h[1:-1] > h[2:])
    sl[1:-1] = (l[1:-1] < l[:-2]) & (l[1:-1] < l[2:])
    return sh, sl


def _last_swing(flags: np.ndarray, i: int, lo: int) -> int:
    """Most recent structure point usable at candle i (it needs its right-hand candle, so index <= i-2)."""
    for j in range(i - 2, lo - 1, -1):
        if flags[j]:
            return j
    return -1


def _exit(o, h, l, c, i0: int, d: int, stop: float, tgt: float, end: int):
    """Walk forward from candle i0 (the first candle after entry). Stop and target in the same minute = loss."""
    end = min(end, len(c))
    if i0 >= end:
        return None
    hh, ll = h[i0:end], l[i0:end]
    hit_s = (ll <= stop) if d == 1 else (hh >= stop)
    hit_t = (hh >= tgt) if d == 1 else (ll <= tgt)
    s = int(np.argmax(hit_s)) if hit_s.any() else 10**9
    t = int(np.argmax(hit_t)) if hit_t.any() else 10**9
    if s == 10**9 and t == 10**9:
        return ("time", end - 1, c[end - 1])
    if s <= t:
        return ("stop", i0 + s, stop)
    return ("target", i0 + t, tgt)


def session_trades(idx: pd.DatetimeIndex, o, h, l, c, sh, slw, k0: int, fair: float, p: Params,
                   spread: float, scale: float, session: str, bias_ref: tuple | None = None) -> list[dict]:
    """All trades of one session. k0 = position of the session's opening candle.

    bias_ref = (price 6h ago, price 12h ago) for the continuation bias."""
    out: list[dict] = []
    t_open = idx[k0]
    t_end = t_open + pd.Timedelta(minutes=p.window_min)
    kend = int(idx.searchsorted(t_end))
    lo = max(0, k0 - 120)                         # structure before the open counts ("previous candles")
    losses = 0
    busy_until = k0                               # one trade at a time
    sl_u, tp_u = p.sl_pts * scale, p.tp_pts * scale

    def add(kind, i, d, stop_d, tgt):
        nonlocal losses, busy_until
        entry = c[i]
        stop = entry - d * stop_d
        ex = _exit(o, h, l, c, i + 1, d, stop, tgt, i + 1 + p.hold_min)
        if ex is None:
            return
        why, ke, px = ex
        r = ((px - entry) * d - spread) / stop_d
        out.append({"t": str(idx[i]), "session": session, "kind": kind, "dir": d, "entry": float(entry),
                    "stop": float(stop), "target": float(tgt), "fair": float(fair), "exit": why, "mins": int(ke - i),
                    "r": float(r)})
        losses = losses + 1 if r < 0 else 0
        busy_until = ke + 1

    # ---- trade 1: continuation, the opening candle
    if p.continuation and kend > k0:
        i = k0
        d = 1 if c[i] > o[i] else (-1 if c[i] < o[i] else 0)
        if d:
            j = _last_swing(sh if d == 1 else slw, i, lo)
            broke = j >= 0 and ((d == 1 and c[i] > h[j]) or (d == -1 and c[i] < l[j]))
            ok_bias = True
            if p.bias_filter:
                if bias_ref is None or any(np.isnan(x) for x in bias_ref):
                    ok_bias = False
                else:                              # reversion: the last 6-12h moved the other way
                    ok_bias = all((o[k0] - x) * d < 0 for x in bias_ref)
            if broke and ok_bias:
                big = (h[i] - l[i]) > sl_u
                sd = p.big_sl_pts * scale if big else sl_u
                td = p.big_tp_pts * scale if big else tp_u
                add("continuation", i, d, sd, c[i] + d * td)

    # ---- reversion trades toward the fair price
    if p.reversion:
        for i in range(k0 + 1, kend):
            if losses >= p.max_losses:
                break
            if i < busy_until:
                continue
            d = 1 if c[i] < fair else -1          # below fair -> buy back up to it, above -> sell
            dist = (fair - c[i]) * d
            trig = None
            j = _last_swing(sh if d == 1 else slw, i, lo)
            if j >= 0:
                lvl = h[j] if d == 1 else l[j]
                if (d == 1 and c[i] > lvl and c[i - 1] <= lvl) or (d == -1 and c[i] < lvl and c[i - 1] >= lvl):
                    trig = "bos"
            if trig is None and p.mode == "eval":
                prev_col = np.sign(c[i - 1] - o[i - 1])
                body, pbody = abs(c[i] - o[i]), abs(c[i - 1] - o[i - 1])
                if (np.sign(c[i] - o[i]) == d and prev_col == -d and body > pbody
                        and ((d == 1 and c[i] > h[i - 1]) or (d == -1 and c[i] < l[i - 1]))):
                    trig = "displacement"
            if trig is None:
                continue
            if p.mode == "eval":
                if dist < tp_u:                    # target would be past the fair price: "too close"
                    continue
                add(trig, i, d, sl_u, c[i] + d * tp_u)
            else:
                if dist < sl_u:                    # less than 1R left to the fair price
                    continue
                add(trig, i, d, sl_u, fair)
    return out


def run_sessions(m1: pd.DataFrame, p: Params, spread: float, scale_by_day: pd.Series | None = None) -> list[dict]:
    """Run every session day by day on 1-minute bars (UTC or any tz index)."""
    ny = m1.index.tz_convert(p.tz)
    o, h, l, c = (m1[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    sh, slw = _swings(h, l)
    days = pd.date_range(ny[0].normalize(), ny[-1].normalize(), freq="D")
    out: list[dict] = []
    open930: dict = {}
    for day in days:
        for name in p.sessions:
            hh, mm = SESSIONS[name] if name in SESSIONS else p.extra["sessions"][name]
            if name == "ASIA" and day.weekday() in (4, 5):        # Friday/Saturday 6 PM: market closed
                continue
            if name != "ASIA" and day.weekday() >= 5:
                continue
            t0 = day + pd.Timedelta(hours=hh, minutes=mm)
            k0 = int(ny.searchsorted(t0))
            if k0 >= len(ny) or ny[k0] != t0:
                continue
            fair = o[k0]
            if name == "NY":
                open930[day.date()] = fair
                if p.news:
                    kn = int(ny.searchsorted(day + pd.Timedelta(hours=8, minutes=30)))
                    if kn < k0 and ny[kn] == day + pd.Timedelta(hours=8, minutes=30) and kn > 60:
                        normal = np.median(h[kn - 60:kn] - l[kn - 60:kn])
                        if normal > 0 and (h[kn] - l[kn]) >= p.news_mult * normal:
                            fair = o[kn]                         # pre-news price
            if name == "PM" and p.pm_fair == "930" and day.date() in open930:
                fair = open930[day.date()]
            sc = p.scale
            if scale_by_day is not None:
                v = scale_by_day.get(day.date())
                if v is None or not np.isfinite(v):
                    continue
                sc = float(v)
            refs = []
            for hrs in p.bias_hours:
                kb = int(ny.searchsorted(t0 - pd.Timedelta(hours=hrs)))
                refs.append(o[kb] if kb < k0 and (ny[kb] - (t0 - pd.Timedelta(hours=hrs))) <= pd.Timedelta(minutes=30) else np.nan)
            out += session_trades(ny, o, h, l, c, sh, slw, k0, fair, p, spread, sc, name, tuple(refs))
    return out
