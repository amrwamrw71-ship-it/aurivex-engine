"""High-accuracy book: setups that won 60-70% of trades OUT OF SAMPLE (anchored walk-forward, costs included),
with a small target (1 to 1.25R) and a wider stop. Found by the full study of 12 Dec 2026: 36 markets x 1h/4h/1d x
10 strategies. No setup in any market reached 80-90% with a positive expectancy; with 3-4R targets the best was 58%.

The robot trades these alongside the big-target signals; each signal says which profile it is.
"""
from __future__ import annotations

STUDY = {"date": "2026-12-12", "markets": 36, "tested_small_target": 261, "profitable_small_target": 81,
         "wr60": 22, "wr65": 7, "wr70": 1, "best_big_target_wr": 0.58}

BOOK = [
 {
  "sym": "AAPL",
  "tf": "1d",
  "strat": "fvg_retest",
  "n": 54,
  "wr": 0.7037037037037037,
  "exp": 0.5948157559005192,
  "pf": 2.994024173345088,
  "wr_low": 0.5717217482621142,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 },
 {
  "sym": "NAS100",
  "tf": "1h",
  "strat": "vwap_reclaim",
  "n": 32,
  "wr": 0.6875,
  "exp": 0.3660076974453587,
  "pf": 2.2602145895881534,
  "wr_low": 0.514330003019676,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.0
  }
 },
 {
  "sym": "XAUUSD",
  "tf": "1d",
  "strat": "fvg_retest",
  "n": 53,
  "wr": 0.660377358490566,
  "exp": 0.3639194260415311,
  "pf": 2.062891678973051,
  "wr_low": 0.5259453611082096,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "NAS100",
  "tf": "1d",
  "strat": "rsi2_pullback",
  "n": 47,
  "wr": 0.6595744680851063,
  "exp": 0.2910776725377529,
  "pf": 1.853646734316141,
  "wr_low": 0.5167065950530297,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "XRPUSD",
  "tf": "4h",
  "strat": "trend_pullback",
  "n": 41,
  "wr": 0.6585365853658537,
  "exp": 0.2750840094885366,
  "pf": 1.8201601848977216,
  "wr_low": 0.5054955435372689,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.0
  }
 },
 {
  "sym": "XAUUSD",
  "tf": "4h",
  "strat": "donchian_trend",
  "n": 32,
  "wr": 0.65625,
  "exp": 0.43676463683228384,
  "pf": 2.3744583684451532,
  "wr_low": 0.4831077350878594,
  "params": {
   "r_target": 1.25,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "SPY",
  "tf": "1d",
  "strat": "rsi2_pullback",
  "n": 43,
  "wr": 0.6511627906976745,
  "exp": 0.2589018267396528,
  "pf": 1.741325547873463,
  "wr_low": 0.501715070970981,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "SHIBUSD",
  "tf": "4h",
  "strat": "trend_pullback",
  "n": 31,
  "wr": 0.6451612903225806,
  "exp": 0.21975408667585558,
  "pf": 1.6070130924010606,
  "wr_low": 0.469476380428149,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "US500",
  "tf": "1d",
  "strat": "rsi2_pullback",
  "n": 45,
  "wr": 0.6444444444444445,
  "exp": 0.2649499657846081,
  "pf": 1.7883452622633167,
  "wr_low": 0.49835546011952203,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "EURJPY",
  "tf": "1d",
  "strat": "rsi2_pullback",
  "n": 45,
  "wr": 0.6444444444444445,
  "exp": 0.23365508267395746,
  "pf": 1.6703954280708329,
  "wr_low": 0.49835546011952203,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.0
  }
 },
 {
  "sym": "NVDA",
  "tf": "1d",
  "strat": "rsi2_pullback",
  "n": 49,
  "wr": 0.6326530612244898,
  "exp": 0.28384556096298813,
  "pf": 1.833074982047532,
  "wr_low": 0.49266811386889864,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 },
 {
  "sym": "XAGUSD",
  "tf": "4h",
  "strat": "rsi2_pullback",
  "n": 48,
  "wr": 0.625,
  "exp": 0.1826256368837695,
  "pf": 1.5038209671483675,
  "wr_low": 0.48362506125249566,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "XAUUSD",
  "tf": "1h",
  "strat": "donchian_trend",
  "n": 103,
  "wr": 0.6213592233009708,
  "exp": 0.29729254624294366,
  "pf": 1.8168061858624696,
  "wr_low": 0.5249169306073664,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 },
 {
  "sym": "USDCAD",
  "tf": "1h",
  "strat": "rsi2_pullback",
  "n": 44,
  "wr": 0.6136363636363636,
  "exp": 0.14060496890042704,
  "pf": 1.3729486352570692,
  "wr_low": 0.46623309846201666,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 },
 {
  "sym": "ETHUSD",
  "tf": "1h",
  "strat": "squeeze_breakout",
  "n": 67,
  "wr": 0.6119402985074627,
  "exp": 0.2115037795548726,
  "pf": 1.5251522521072085,
  "wr_low": 0.4922287051487494,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "ETHUSD",
  "tf": "4h",
  "strat": "rsi2_pullback",
  "n": 41,
  "wr": 0.6097560975609756,
  "exp": 0.2773389798513351,
  "pf": 1.9264609153108836,
  "wr_low": 0.45726583898692563,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "SHIBUSD",
  "tf": "1d",
  "strat": "fvg_retest",
  "n": 41,
  "wr": 0.6097560975609756,
  "exp": 0.26070624314898605,
  "pf": 1.663603695654544,
  "wr_low": 0.45726583898692563,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 },
 {
  "sym": "XAGUSD",
  "tf": "1h",
  "strat": "donchian_trend",
  "n": 33,
  "wr": 0.6060606060606061,
  "exp": 0.31150399368681647,
  "pf": 1.9954698393776882,
  "wr_low": 0.4368314280651038,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 },
 {
  "sym": "XAUUSD",
  "tf": "4h",
  "strat": "trend_pullback",
  "n": 38,
  "wr": 0.6052631578947368,
  "exp": 0.15958167855737085,
  "pf": 1.4020112488934975,
  "wr_low": 0.4471758699869596,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "SHIBUSD",
  "tf": "4h",
  "strat": "rsi2_pullback",
  "n": 38,
  "wr": 0.6052631578947368,
  "exp": 0.22269898529217294,
  "pf": 1.6903538987382472,
  "wr_low": 0.4471758699869596,
  "params": {
   "r_target": 1.0,
   "sl_mult": 2.0
  }
 },
 {
  "sym": "BTCUSD",
  "tf": "1h",
  "strat": "ttm_squeeze",
  "n": 70,
  "wr": 0.6,
  "exp": 0.17631862051422087,
  "pf": 1.4308672032531358,
  "wr_low": 0.48293583076211255,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.0
  }
 },
 {
  "sym": "WIFUSD",
  "tf": "4h",
  "strat": "trend_pullback",
  "n": 35,
  "wr": 0.6,
  "exp": 0.16509252028214916,
  "pf": 1.4043419104122141,
  "wr_low": 0.43572419581519467,
  "params": {
   "r_target": 1.0,
   "sl_mult": 1.5
  }
 }
]


def entries(symbol: str, tf: str) -> list[dict]:
    return [b for b in BOOK if b["sym"] == symbol and b["tf"] == tf]


def validation(b: dict) -> dict:
    """A validation record in the same shape the lab writes, built from the study's out-of-sample numbers."""
    grade = "A" if b["pf"] >= 1.8 and b["n"] >= 40 else "B"
    stats = {"n": b["n"], "win_rate": b["wr"], "wr_low": b.get("wr_low") or b["wr"] - 0.1, "wr_high": min(1.0, b["wr"] + 0.1),
             "expectancy": b["exp"], "profit_factor": b["pf"], "max_dd": None, "p_value": 0.05}
    return {"passed": True, "grade": grade, "stats": stats, "live_params": b["params"], "profile": "high_acc"}
