"""Strategy library. Each strategy turns a feature frame into candidate trades.

A candidate is decided on a CLOSED bar t and enters at that bar's close. Stops/targets are
computed only from data available at t (no look-ahead). Params:
  r_target  — take-profit distance in multiples of risk (R)
  sl_mult   — stop buffer multiplier (in ATR units)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class StrategyInfo:
    key: str
    name_ar: str
    name_en: str
    idea_ar: str
    fits_regimes: tuple[str, ...]


STRATEGIES: dict[str, StrategyInfo] = {
    "trend_pullback": StrategyInfo(
        "trend_pullback", "الارتداد مع الاتجاه", "Trend pullback",
        "السوق في اتجاه واضح، والسعر يرتد إلى متوسط 20 ثم يستأنف حركته مع الاتجاه.",
        ("trend_up", "trend_down")),
    "squeeze_breakout": StrategyInfo(
        "squeeze_breakout", "اختراق بعد انضغاط", "Squeeze breakout",
        "بعد فترة هدوء وانضغاط في التذبذب، يخترق السعر قمة أو قاع آخر 20 شمعة باتجاه المتوسطات.",
        ("quiet", "range", "trend_up", "trend_down")),
    "range_reversion": StrategyInfo(
        "range_reversion", "الارتداد داخل النطاق", "Range reversion",
        "السوق عرضي بلا اتجاه، والسعر يخرج عن حد بولينجر ثم يعود داخله.",
        ("range", "quiet")),
    "liquidity_sweep": StrategyInfo(
        "liquidity_sweep", "سحب السيولة (SMC)", "Liquidity sweep",
        "السعر يكسر قمة أو قاعاً سابقاً ليسحب أوامر الوقف، ثم يغلق عائداً داخل النطاق برفض واضح.",
        ("range", "trend_up", "trend_down", "quiet")),
    "rsi2_pullback": StrategyInfo(
        "rsi2_pullback", "التصحيح القصير في اتجاه قوي", "RSI-2 pullback",
        "السعر فوق متوسط 200 (اتجاه صاعد طويل)، ومؤشر RSI(2) هبط بقوة. نشتري التصحيح القصير متوقعين عودة سريعة.",
        ("trend_up", "trend_down", "range")),
    "donchian_trend": StrategyInfo(
        "donchian_trend", "اختراق قمة 55 شمعة", "55-bar breakout",
        "متابعة الاتجاه: السعر يخترق أعلى قمة أو أدنى قاع لآخر 55 شمعة مع توافق الإطار الأعلى.",
        ("trend_up", "trend_down", "quiet")),
    "supertrend_flip": StrategyInfo(
        "supertrend_flip", "انقلاب سوبر ترند", "Supertrend flip",
        "مؤشر سوبر ترند ينقلب في اتجاه الإطار الأعلى مع اتجاه قوي (ADX فوق 20). الوقف خلف خط سوبر ترند.",
        ("trend_up", "trend_down", "range")),
    "fvg_retest": StrategyInfo(
        "fvg_retest", "إعادة اختبار فجوة القيمة (ICT)", "Fair-value-gap retest",
        "حركة اندفاعية تترك فجوة سعرية (FVG)، ثم يعود السعر إليها ويُرفض منها في اتجاه الترند.",
        ("trend_up", "trend_down")),
    "vwap_reclaim": StrategyInfo(
        "vwap_reclaim", "استعادة متوسط VWAP", "VWAP reclaim",
        "في اتجاه صاعد أو هابط واضح، يعود السعر عبر متوسط السعر المرجّح بالحجم (VWAP) بعد تصحيح قصير.",
        ("trend_up", "trend_down")),
    "ttm_squeeze": StrategyInfo(
        "ttm_squeeze", "انطلاق بعد ضغط (TTM)", "TTM squeeze release",
        "نطاق بولينجر كان داخل قناة كيلتنر (ضغط)، ثم انفك الضغط مع زخم واضح في اتجاه الإطار الأعلى.",
        ("quiet", "range", "trend_up", "trend_down")),
    # 2026-12-14 popular-strategy study (research/popular_strategies.py): the only two social-media strategies that
    # passed the honest test (dev + 2025-26 holdout, costs, beats random timing). Crypto, 4-hour chart, 3R target.
    "macd_ema200": StrategyInfo(
        "macd_ema200", "ماكد مع متوسط 200", "MACD + 200 EMA",
        "السعر فوق متوسط 200، وخط الماكد يقطع خط الإشارة صعوداً وهو تحت الصفر (والعكس للبيع). الوقف تحت قاع آخر 5 شموع.",
        ("trend_up", "trend_down", "range")),
    "stochrsi_3ema": StrategyInfo(
        "stochrsi_3ema", "ستوكاستك RSI مع 3 متوسطات", "Stoch RSI + 3 EMAs",
        "المتوسطات 8 و14 و50 مرتبة في اتجاه واحد، ومؤشر ستوكاستك RSI يقطع صعوداً من تحت 20 (والعكس للبيع). الوقف خلف متوسط 50.",
        ("trend_up", "trend_down")),
}

# Where a strategy may trade (asset classes, timeframes). Strategies not listed may trade everywhere their
# per-market validation passes. Scoped ones only passed the study on these markets.
SCOPE: dict[str, tuple[set[str], set[str]]] = {
    "macd_ema200": ({"crypto"}, {"4h"}),
    "stochrsi_3ema": ({"crypto"}, {"4h"}),
}


def allowed(key: str, asset_class: str, tf: str) -> bool:
    sc = SCOPE.get(key)
    return sc is None or (asset_class in sc[0] and tf in sc[1])

PARAM_GRID = [
    {"r_target": r, "sl_mult": s} for r in (3.0, 3.5, 4.0) for s in (1.0, 1.5)   # owner's rule: TP2 = 3 to 4R
]


def _frame(f: pd.DataFrame, long_mask: pd.Series, short_mask: pd.Series,
           long_stop: pd.Series, short_stop: pd.Series, r_target: float) -> pd.DataFrame:
    entry = f["close"]
    rows = []
    for direction, mask, stop in ((1, long_mask, long_stop), (-1, short_mask, short_stop)):
        m = mask.fillna(False).astype(bool)
        if not m.any():
            continue
        e = entry[m]
        s = stop[m]
        risk = (e - s) * direction
        ok = risk > 0
        e, s, risk = e[ok], s[ok], risk[ok]
        t = e + direction * risk * r_target
        rows.append(pd.DataFrame({"direction": direction, "entry": e, "stop": s, "target": t, "risk": risk}))
    if not rows:
        return pd.DataFrame(columns=["direction", "entry", "stop", "target", "risk"], index=f.index[:0], dtype=float)
    return pd.concat(rows).sort_index()


def trend_pullback(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    up = (f["close"] > f["ema50"]) & (f["ema50"] > f["ema200"]) & (f["adx"] > 18)
    dn = (f["close"] < f["ema50"]) & (f["ema50"] < f["ema200"]) & (f["adx"] > 18)
    touch_long = (f["low"] <= f["ema20"] + 0.25 * a) & (f["close"] > f["ema20"]) & (f["close"] > f["open"])
    touch_short = (f["high"] >= f["ema20"] - 0.25 * a) & (f["close"] < f["ema20"]) & (f["close"] < f["open"])
    long_m = up & touch_long & (f["rsi"].between(42, 68)) & (f["macd_hist"] > f["macd_hist"].shift(1)) & (f["htf_trend"] == 1)
    short_m = dn & touch_short & (f["rsi"].between(32, 58)) & (f["macd_hist"] < f["macd_hist"].shift(1)) & (f["htf_trend"] == -1)
    lstop = np.minimum(f["low"].rolling(5).min() - 0.2 * a, f["close"] - sl_mult * a)
    sstop = np.maximum(f["high"].rolling(5).max() + 0.2 * a, f["close"] + sl_mult * a)
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def squeeze_breakout(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    squeezed = f["bb_width_pct"].shift(1).rolling(5).min() < 0.2
    vol_ok = f["volume"] >= f["vol_ma"] * 0.9 if f["volume"].sum() > 0 else True
    long_m = squeezed & (f["close"] > f["dc_hi"]) & (f["close"] > f["ema50"]) & (f["adx"] > f["adx"].shift(3)) & vol_ok & (f["htf_trend"] >= 0)
    short_m = squeezed & (f["close"] < f["dc_lo"]) & (f["close"] < f["ema50"]) & (f["adx"] > f["adx"].shift(3)) & vol_ok & (f["htf_trend"] <= 0)
    lstop = f["close"] - (1.0 + 0.5 * sl_mult) * a
    sstop = f["close"] + (1.0 + 0.5 * sl_mult) * a
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def range_reversion(f: pd.DataFrame, r_target: float = 1.0, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    ranging = f["adx"] < 20
    long_m = ranging & (f["close"].shift(1) < f["bb_lo"].shift(1)) & (f["close"] > f["bb_lo"]) & \
        (f["close"] > f["open"]) & (f["rsi"].shift(1) < 35)
    short_m = ranging & (f["close"].shift(1) > f["bb_up"].shift(1)) & (f["close"] < f["bb_up"]) & \
        (f["close"] < f["open"]) & (f["rsi"].shift(1) > 65)
    lstop = f["low"].rolling(3).min() - 0.3 * sl_mult * a
    sstop = f["high"].rolling(3).max() + 0.3 * sl_mult * a
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def liquidity_sweep(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    rng = (f["high"] - f["low"]).replace(0, np.nan)
    lower_wick = (np.minimum(f["open"], f["close"]) - f["low"]) / rng
    upper_wick = (f["high"] - np.maximum(f["open"], f["close"])) / rng
    prev_sl, prev_sh = f["last_sl"].shift(1), f["last_sh"].shift(1)
    long_m = (f["low"] < prev_sl) & (f["close"] > prev_sl) & (lower_wick > 0.5) & (f["close"] > f["open"]) & \
        (f["rsi"] < 55)
    short_m = (f["high"] > prev_sh) & (f["close"] < prev_sh) & (upper_wick > 0.5) & (f["close"] < f["open"]) & \
        (f["rsi"] > 45)
    lstop = f["low"] - 0.25 * sl_mult * a
    sstop = f["high"] + 0.25 * sl_mult * a
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def rsi2_pullback(f: pd.DataFrame, r_target: float = 1.0, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    long_m = (f["close"] > f["sma200"]) & (f["rsi2"] < 10) & (f["htf_trend"] >= 0)
    short_m = (f["close"] < f["sma200"]) & (f["rsi2"] > 90) & (f["htf_trend"] <= 0)
    lstop = f["close"] - (1.5 + sl_mult) * a
    sstop = f["close"] + (1.5 + sl_mult) * a
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def donchian_trend(f: pd.DataFrame, r_target: float = 2.0, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    long_m = (f["close"] > f["dc55_hi"]) & (f["close"].shift(1) <= f["dc55_hi"].shift(1)) & (f["htf_trend"] == 1) & (f["adx"] > 18)
    short_m = (f["close"] < f["dc55_lo"]) & (f["close"].shift(1) >= f["dc55_lo"].shift(1)) & (f["htf_trend"] == -1) & (f["adx"] > 18)
    lstop = f["close"] - (1.5 + sl_mult) * a
    sstop = f["close"] + (1.5 + sl_mult) * a
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def supertrend_flip(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    flip_up = (f["st_dir"] == 1) & (f["st_dir"].shift(1) == -1)
    flip_dn = (f["st_dir"] == -1) & (f["st_dir"].shift(1) == 1)
    long_m = flip_up & (f["htf_trend"] == 1) & (f["adx"] > 20) & (f["close"] > f["ema50"])
    short_m = flip_dn & (f["htf_trend"] == -1) & (f["adx"] > 20) & (f["close"] < f["ema50"])
    lstop = np.minimum(f["st_line"] - 0.3 * sl_mult * a, f["close"] - 0.8 * a)
    sstop = np.maximum(f["st_line"] + 0.3 * sl_mult * a, f["close"] + 0.8 * a)
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def fvg_retest(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    btop, bbot = f["fvg_bull_top_live"].shift(1), f["fvg_bull_bot_live"].shift(1)
    stop_, sbot = f["fvg_bear_top_live"].shift(1), f["fvg_bear_bot_live"].shift(1)
    up = (f["close"] > f["ema50"]) & (f["ema50"] > f["ema200"]) & (f["htf_trend"] >= 0)
    dn = (f["close"] < f["ema50"]) & (f["ema50"] < f["ema200"]) & (f["htf_trend"] <= 0)
    long_m = up & (f["low"] <= btop) & (f["low"] >= bbot - 0.2 * a) & (f["close"] > btop) & (f["close"] > f["open"])
    short_m = dn & (f["high"] >= sbot) & (f["high"] <= stop_ + 0.2 * a) & (f["close"] < sbot) & (f["close"] < f["open"])
    lstop = np.minimum(bbot - 0.3 * sl_mult * a, f["low"] - 0.1 * a)
    sstop = np.maximum(stop_ + 0.3 * sl_mult * a, f["high"] + 0.1 * a)
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def vwap_reclaim(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    vw = f["vwap50"]
    below_recent = (f["close"].shift(1) < vw.shift(1)) | (f["close"].shift(2) < vw.shift(2))
    above_recent = (f["close"].shift(1) > vw.shift(1)) | (f["close"].shift(2) > vw.shift(2))
    long_m = (f["ema50"] > f["ema200"]) & (f["htf_trend"] == 1) & below_recent & (f["close"] > vw) & \
        (f["close"] > f["open"]) & (f["rsi"] > 50)
    short_m = (f["ema50"] < f["ema200"]) & (f["htf_trend"] == -1) & above_recent & (f["close"] < vw) & \
        (f["close"] < f["open"]) & (f["rsi"] < 50)
    lstop = np.minimum(f["low"].rolling(4).min() - 0.2 * sl_mult * a, f["close"] - 0.8 * a)
    sstop = np.maximum(f["high"].rolling(4).max() + 0.2 * sl_mult * a, f["close"] + 0.8 * a)
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def ttm_squeeze(f: pd.DataFrame, r_target: float = 1.5, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    was_on = f["ttm_on"].shift(1).fillna(False).astype(int).rolling(6).sum() >= 5
    released = was_on & ~f["ttm_on"].fillna(False).astype(bool)
    mom = f["close"] - f["ema20"]
    long_m = released & (mom > 0) & (f["macd_hist"] > 0) & (f["htf_trend"] >= 0) & (f["close"] > f["open"])
    short_m = released & (mom < 0) & (f["macd_hist"] < 0) & (f["htf_trend"] <= 0) & (f["close"] < f["open"])
    lstop = f["close"] - (1.0 + 0.5 * sl_mult) * a
    sstop = f["close"] + (1.0 + 0.5 * sl_mult) * a
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def _ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def _cross_up(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a > b) & (a.shift(1) <= b.shift(1))


def macd_ema200(f: pd.DataFrame, r_target: float = 3.0, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    long_m = _cross_up(f["macd"], f["macd_sig"]) & (f["macd"] < 0) & (f["close"] > f["ema200"])
    short_m = _cross_up(f["macd_sig"], f["macd"]) & (f["macd"] > 0) & (f["close"] < f["ema200"])
    lstop = np.minimum(f["low"].rolling(5).min() - 0.2 * a, f["close"] - sl_mult * a)
    sstop = np.maximum(f["high"].rolling(5).max() + 0.2 * a, f["close"] + sl_mult * a)
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


def stochrsi_3ema(f: pd.DataFrame, r_target: float = 3.0, sl_mult: float = 1.0) -> pd.DataFrame:
    a = f["atr"]
    r = f["rsi"]
    st = (r - r.rolling(14).min()) / (r.rolling(14).max() - r.rolling(14).min()).replace(0, np.nan) * 100
    k = st.rolling(3).mean()
    d = k.rolling(3).mean()
    e8, e14, e50 = _ema(f["close"], 8), _ema(f["close"], 14), f["ema50"]
    long_m = (e8 > e14) & (e14 > e50) & (f["close"] > e50) & _cross_up(k, d) & (k.shift(1) < 20)
    short_m = (e8 < e14) & (e14 < e50) & (f["close"] < e50) & _cross_up(d, k) & (k.shift(1) > 80)
    lstop = np.minimum(e50 - 0.2 * a, f["close"] - sl_mult * a)
    sstop = np.maximum(e50 + 0.2 * a, f["close"] + sl_mult * a)
    return _frame(f, long_m, short_m, lstop, sstop, r_target)


FUNCS = {
    "trend_pullback": trend_pullback,
    "squeeze_breakout": squeeze_breakout,
    "range_reversion": range_reversion,
    "liquidity_sweep": liquidity_sweep,
    "rsi2_pullback": rsi2_pullback,
    "donchian_trend": donchian_trend,
    "supertrend_flip": supertrend_flip,
    "fvg_retest": fvg_retest,
    "vwap_reclaim": vwap_reclaim,
    "ttm_squeeze": ttm_squeeze,
    "macd_ema200": macd_ema200,
    "stochrsi_3ema": stochrsi_3ema,
}


def candidates(key: str, f: pd.DataFrame, params: dict) -> pd.DataFrame:
    out = FUNCS[key](f, **params)
    return out[out["risk"] > 0.15 * f["atr"].reindex(out.index)]  # skip absurdly tight stops
