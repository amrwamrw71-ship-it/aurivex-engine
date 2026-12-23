# Market selection and scalping study

Generated 2026-12-23 09:22 UTC. Rules, costs and honesty checks: top of research/market_study.py.

## Costs against candle size

| market | spread % | source | M1 range % | M5 range % | M15 range % | round-trip cost as share of an M5 candle |
|---|---|---|---|---|---|---|
| AUDUSD | 0.0169 | broker (2 samples) | 0.013 | 0.033 | 0.059 | 64% |
| BTCUSD | 0.1267 | broker (1 samples) | 0.061 | 0.161 | 0.297 | 98% |
| ETHUSD | 0.3172 | broker (2 samples) | 0.083 | 0.213 | 0.386 | 186% |
| EURUSD | 0.0070 | broker (2 samples) | 0.010 | 0.025 | 0.045 | 35% |
| GBPJPY | 0.0145 | broker (1 samples) | 0.014 | 0.033 | 0.059 | 55% |
| GBPUSD | 0.0063 | broker (2 samples) | 0.011 | 0.026 | 0.046 | 30% |
| NAS100 | 0.0109 | broker (1 samples) | 0.041 | 0.095 | 0.168 | 14% |
| SOLUSD | 0.2878 | broker (1 samples) | 0.102 | 0.253 | 0.453 | 142% |
| US500 | 0.0286 | broker (1 samples) | 0.023 | 0.056 | 0.099 | 64% |
| USDCAD | 0.0101 | broker (2 samples) | 0.008 | 0.020 | 0.037 | 62% |
| USDJPY | 0.0062 | broker (2 samples) | 0.014 | 0.034 | 0.061 | 23% |
| XAUUSD | 0.0100 | broker (1 samples) | 0.045 | 0.108 | 0.191 | 12% |
| XRPUSD | 0.4022 | broker (1 samples) | 0.097 | 0.243 | 0.437 | 207% |

Spreads are the median of the samples counted above, few per market so far, all taken on the morning of 2026-12-23 UTC. News and the daily rollover are wider, so real costs are not lower than these.

## Every rule tested, by timeframe (all markets of the group)

| set | group | TF | configs | profitable before costs (holdout) | profitable after costs (dev AND holdout) | median exp before costs | median exp after costs |
|---|---|---|---|---|---|---|---|
| new | A gold | M1 | 160 | 75 | 0 | -0.003 | -0.171 |
| new | A gold | M3 | 160 | 115 | 0 | +0.015 | -0.114 |
| new | A gold | M5 | 160 | 76 | 0 | +0.000 | -0.102 |
| new | A gold | M15 | 160 | 112 | 3 | +0.019 | -0.041 |
| new | B gold+forex | M1 | 776 | 344 | 0 | -0.006 | -0.195 |
| new | B gold+forex | M3 | 922 | 444 | 0 | -0.001 | -0.189 |
| new | B gold+forex | M5 | 1004 | 444 | 0 | -0.004 | -0.178 |
| new | B gold+forex | M15 | 1108 | 599 | 3 | +0.006 | -0.144 |
| new | C crypto | M1 | 2 | 2 | 0 | +0.083 | -0.118 |
| new | C crypto | M3 | 27 | 9 | 0 | -0.028 | -0.243 |
| new | C crypto | M5 | 47 | 32 | 0 | +0.049 | -0.162 |
| new | C crypto | M15 | 122 | 55 | 0 | -0.013 | -0.218 |
| new | (ref) US indices | M1 | 222 | 91 | 0 | -0.004 | -0.182 |
| new | (ref) US indices | M3 | 284 | 161 | 0 | +0.005 | -0.160 |
| new | (ref) US indices | M5 | 302 | 178 | 0 | +0.010 | -0.142 |
| new | (ref) US indices | M15 | 309 | 134 | 0 | -0.014 | -0.135 |
| old | A gold | M5 | 60 | 53 | 1 | +0.044 | -0.024 |
| old | A gold | M15 | 60 | 46 | 21 | +0.117 | +0.067 |
| old | B gold+forex | M5 | 414 | 114 | 1 | -0.039 | -0.195 |
| old | B gold+forex | M15 | 420 | 187 | 24 | -0.017 | -0.124 |
| old | C crypto | M5 | 90 | 35 | 0 | -0.020 | -0.218 |
| old | C crypto | M15 | 144 | 79 | 0 | +0.005 | -0.179 |
| old | (ref) US indices | M5 | 108 | 60 | 0 | +0.015 | -0.154 |
| old | (ref) US indices | M15 | 117 | 61 | 11 | +0.003 | -0.088 |

## Portfolios from blind walk-forward trades only (2024 to now)

| set | group | trades | per day | win % | exp before | exp after | PF | total R | max DD R | Sharpe | months up | worst losing run | losing-year chance | 95% DD at 0.5% risk |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| new | A gold | 756 | 0.72 | 35.6 | -0.000 | -0.059 | 0.91 | -44.8 | 62.0 | -0.57 | 13/33 | 12 | 74% | 32.1% |
| new | B gold+forex | 1000 | 0.96 | 35.2 | -0.019 | -0.102 | 0.85 | -101.6 | 103.8 | -1.11 | 11/35 | 16 | 89% | 43.0% |
| new | C crypto | 8 | 0.01 | 25.0 | -0.003 | -0.215 | 0.68 | -1.7 | 3.0 | -1.18 | 1/2 | 4 | 92% | 15.0% |
| new | (ref) US indices | 349 | 0.33 | 34.1 | -0.006 | -0.114 | 0.84 | -39.7 | 42.8 | -1.15 | 4/15 | 13 | 93% | 34.9% |
| old | A gold | 507 | 0.48 | 31.4 | +0.097 | +0.052 | 1.08 | 26.5 | 31.8 | 0.4 | 12/26 | 12 | 32% | 22.1% |
| old | B gold+forex | 2121 | 2.03 | 32.6 | +0.013 | -0.065 | 0.9 | -137.7 | 158.0 | -0.89 | 14/35 | 15 | 85% | 66.1% |
| old | C crypto | 100 | 0.09 | 29.0 | -0.008 | -0.203 | 0.72 | -20.3 | 28.9 | -1.59 | 3/9 | 9 | 96% | 28.0% |
| old | (ref) US indices | 750 | 0.72 | 32.7 | +0.071 | +0.016 | 1.02 | 12.2 | 34.7 | 0.14 | 15/33 | 12 | 43% | 25.6% |

## Same, per market

| set | market | trades | win % | exp before | exp after | PF | total R | max DD R |
|---|---|---|---|---|---|---|---|---|
| new | BTCUSD | 8 | 25.0 | -0.003 | -0.215 | 0.68 | -1.7 | 3.0 |
| new | GBPUSD | 57 | 28.1 | -0.212 | -0.344 | 0.57 | -19.6 | 24.2 |
| new | NAS100 | 254 | 33.1 | -0.046 | -0.126 | 0.82 | -32.1 | 38.4 |
| new | US500 | 95 | 36.8 | +0.100 | -0.079 | 0.89 | -7.5 | 14.6 |
| new | USDCAD | 98 | 36.7 | +0.032 | -0.177 | 0.76 | -17.3 | 23.0 |
| new | USDJPY | 89 | 34.8 | -0.107 | -0.223 | 0.69 | -19.9 | 24.2 |
| new | XAUUSD | 756 | 35.6 | -0.000 | -0.059 | 0.91 | -44.8 | 62.0 |
| old | BTCUSD | 91 | 28.6 | -0.000 | -0.196 | 0.72 | -17.8 | 26.5 |
| old | EURUSD | 324 | 36.4 | -0.022 | -0.097 | 0.85 | -31.3 | 43.8 |
| old | GBPJPY | 89 | 40.4 | -0.066 | -0.172 | 0.71 | -15.3 | 27.8 |
| old | GBPUSD | 238 | 25.2 | -0.013 | -0.117 | 0.86 | -27.7 | 42.3 |
| old | NAS100 | 750 | 32.7 | +0.071 | +0.016 | 1.02 | 12.2 | 34.7 |
| old | SOLUSD | 9 | 33.3 | -0.084 | -0.271 | 0.65 | -2.4 | 5.8 |
| old | USDCAD | 99 | 33.3 | +0.022 | -0.148 | 0.81 | -14.6 | 24.5 |
| old | USDJPY | 864 | 33.0 | -0.009 | -0.087 | 0.87 | -75.2 | 87.3 |
| old | XAUUSD | 507 | 31.4 | +0.097 | +0.052 | 1.08 | 26.5 | 31.8 |

## Chosen on dev: 0 of 9880 configs; passed every check: 0

(With 9880 tries, about 227 would reach t >= 2 by luck alone if the rules had no edge and no costs.)

| market | set | rule | dev n | dev exp | dev t | hold n | hold win % | hold exp | hold PF | exp, 5 min late | exp, cost x1.5 | random p | passed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

## Closest to passing: 39 configs positive after costs in both periods, none strong enough

Ranked with both periods visible, so this list is NOT proof of an edge. It only says what is worth watching without orders.

| market | set | rule | dev n | dev exp | dev PF | dev t | hold n | hold win % | hold exp | hold PF |
|---|---|---|---|---|---|---|---|---|---|---|
| XAUUSD | old | 15 donchian_trend 3.5 1.5 | 442 | +0.071 | 1.13 | 1.03 | 228 | 44.7 | +0.192 | 1.37 |
| NAS100 | old | 15 trend_pullback 4.0 1.0 | 734 | +0.061 | 1.09 | 0.92 | 399 | 32.8 | +0.110 | 1.16 |
| XAUUSD | old | 15 donchian_trend 3.0 1.5 | 452 | +0.061 | 1.11 | 0.93 | 233 | 44.2 | +0.150 | 1.29 |
| XAUUSD | old | 15 donchian_trend 3.0 1.0 | 485 | +0.055 | 1.09 | 0.82 | 251 | 40.6 | +0.183 | 1.32 |
| NAS100 | old | 15 trend_pullback 4.0 1.5 | 712 | +0.048 | 1.07 | 0.73 | 395 | 32.4 | +0.084 | 1.12 |
| XAUUSD | old | 15 donchian_trend 4.0 1.5 | 434 | +0.048 | 1.09 | 0.68 | 224 | 44.6 | +0.229 | 1.45 |
| XAUUSD | old | 15 supertrend_flip 4.0 1.0 | 157 | +0.048 | 1.1 | 0.49 | 83 | 45.8 | +0.175 | 1.4 |
| XAUUSD | old | 15 donchian_trend 3.5 1.0 | 471 | +0.047 | 1.08 | 0.66 | 244 | 40.2 | +0.153 | 1.26 |
| XAUUSD | old | 15 donchian_trend 4.0 1.0 | 462 | +0.046 | 1.07 | 0.62 | 237 | 40.5 | +0.207 | 1.36 |
| XAUUSD | new | 15 burst any all 3.0 1.5 | 1081 | +0.047 | 1.07 | 1.08 | 633 | 37.0 | +0.043 | 1.07 |
| XAUUSD | old | 15 trend_pullback 3.0 1.5 | 707 | +0.043 | 1.07 | 0.73 | 424 | 34.2 | +0.094 | 1.15 |
| NAS100 | old | 15 trend_pullback 3.5 1.0 | 743 | +0.042 | 1.06 | 0.67 | 403 | 34.2 | +0.107 | 1.16 |
| XAUUSD | old | 15 supertrend_flip 3.5 1.0 | 157 | +0.042 | 1.09 | 0.43 | 83 | 45.8 | +0.159 | 1.36 |
| XAUUSD | old | 15 trend_pullback 4.0 1.0 | 705 | +0.040 | 1.06 | 0.6 | 416 | 32.5 | +0.091 | 1.13 |
| XAUUSD | old | 15 trend_pullback 4.0 1.5 | 674 | +0.040 | 1.06 | 0.61 | 405 | 32.6 | +0.101 | 1.15 |
| XAUUSD | old | 15 supertrend_flip 4.0 1.5 | 157 | +0.034 | 1.07 | 0.35 | 83 | 45.8 | +0.168 | 1.39 |
| NAS100 | old | 15 trend_pullback 3.5 1.5 | 720 | +0.032 | 1.05 | 0.52 | 400 | 34.0 | +0.095 | 1.14 |
| NAS100 | old | 15 ttm_squeeze 4.0 1.0 | 395 | +0.081 | 1.1 | 0.8 | 203 | 26.6 | +0.032 | 1.04 |
| XAUUSD | old | 15 supertrend_flip 3.0 1.0 | 157 | +0.031 | 1.07 | 0.32 | 83 | 45.8 | +0.123 | 1.28 |
| NAS100 | old | 15 trend_pullback 3.0 1.0 | 753 | +0.030 | 1.05 | 0.52 | 415 | 35.7 | +0.087 | 1.13 |
| XAUUSD | old | 15 trend_pullback 3.5 1.5 | 687 | +0.029 | 1.04 | 0.47 | 412 | 32.8 | +0.080 | 1.12 |
| XAUUSD | old | 15 trend_pullback 3.5 1.0 | 718 | +0.027 | 1.04 | 0.43 | 424 | 33.3 | +0.098 | 1.15 |
| XAUUSD | old | 15 supertrend_flip 3.5 1.5 | 157 | +0.026 | 1.06 | 0.27 | 83 | 45.8 | +0.155 | 1.36 |
| NAS100 | old | 15 ttm_squeeze 3.5 1.0 | 396 | +0.055 | 1.07 | 0.59 | 204 | 28.4 | +0.023 | 1.03 |
| XAUUSD | new | 15 burst any liquid 3.0 1.5 | 807 | +0.049 | 1.08 | 0.98 | 391 | 36.3 | +0.023 | 1.04 |
| NAS100 | old | 15 squeeze_breakout 3.5 1.5 | 559 | +0.019 | 1.02 | 0.23 | 331 | 27.2 | +0.021 | 1.03 |
| USDJPY | old | 15 rsi2_pullback 3.5 1.5 | 1217 | +0.015 | 1.03 | 0.37 | 698 | 40.4 | +0.035 | 1.07 |
| XAUUSD | old | 15 supertrend_flip 3.0 1.5 | 157 | +0.013 | 1.03 | 0.14 | 83 | 45.8 | +0.119 | 1.28 |
| USDJPY | old | 15 rsi2_pullback 4.0 1.5 | 1205 | +0.012 | 1.02 | 0.29 | 694 | 40.3 | +0.051 | 1.09 |
| XAUUSD | old | 15 rsi2_pullback 3.5 1.5 | 1132 | +0.011 | 1.02 | 0.27 | 642 | 40.3 | +0.032 | 1.06 |
| XAUUSD | old | 15 vwap_reclaim 3.0 1.5 | 564 | +0.010 | 1.02 | 0.15 | 299 | 35.8 | +0.154 | 1.25 |
| NAS100 | old | 15 squeeze_breakout 3.0 1.5 | 566 | +0.034 | 1.04 | 0.45 | 339 | 28.9 | +0.006 | 1.01 |
| NAS100 | old | 15 squeeze_breakout 3.5 1.0 | 576 | +0.006 | 1.01 | 0.08 | 344 | 27.0 | +0.045 | 1.06 |
| XAUUSD | old | 15 rsi2_pullback 3.0 1.0 | 1266 | +0.005 | 1.01 | 0.12 | 703 | 37.3 | +0.006 | 1.01 |
| XAUUSD | new | 15 burst matched liquid 3.0 1.5 | 515 | +0.007 | 1.01 | 0.12 | 232 | 35.3 | +0.004 | 1.01 |
| XAUUSD | old | 5 supertrend_flip 3.5 1.0 | 444 | +0.028 | 1.05 | 0.45 | 253 | 43.9 | +0.003 | 1.01 |
| USDJPY | old | 15 rsi2_pullback 3.0 1.5 | 1224 | +0.002 | 1.0 | 0.04 | 704 | 40.6 | +0.028 | 1.05 |
| NAS100 | old | 15 squeeze_breakout 4.0 1.0 | 570 | +0.001 | 1.0 | 0.01 | 335 | 25.1 | +0.038 | 1.05 |
| XAUUSD | old | 15 squeeze_breakout 4.0 1.5 | 559 | +0.001 | 1.0 | 0.02 | 374 | 26.5 | +0.052 | 1.07 |

## Daily correlation (last ~2 years)

| | AUDUSD | BTCUSD | ETHUSD | EURUSD | GBPJPY | GBPUSD | NAS100 | SOLUSD | US500 | USDCAD | USDJPY | XAUUSD | XRPUSD |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AUDUSD | 1.00 | 0.38 | 0.35 | 0.64 | 0.17 | 0.68 | 0.50 | 0.30 | 0.51 | -0.68 | -0.35 | 0.46 | 0.31 |
| BTCUSD | 0.38 | 1.00 | 0.85 | 0.14 | 0.27 | 0.22 | 0.51 | 0.82 | 0.50 | -0.23 | 0.06 | 0.27 | 0.80 |
| ETHUSD | 0.35 | 0.85 | 1.00 | 0.11 | 0.27 | 0.21 | 0.51 | 0.82 | 0.50 | -0.18 | 0.08 | 0.21 | 0.77 |
| EURUSD | 0.64 | 0.14 | 0.11 | 1.00 | 0.03 | 0.81 | 0.07 | 0.10 | 0.06 | -0.63 | -0.58 | 0.41 | 0.10 |
| GBPJPY | 0.17 | 0.27 | 0.27 | 0.03 | 1.00 | 0.26 | 0.32 | 0.23 | 0.32 | -0.08 | 0.69 | 0.06 | 0.22 |
| GBPUSD | 0.68 | 0.22 | 0.21 | 0.81 | 0.26 | 1.00 | 0.19 | 0.16 | 0.21 | -0.60 | -0.53 | 0.40 | 0.16 |
| NAS100 | 0.50 | 0.51 | 0.51 | 0.07 | 0.32 | 0.19 | 1.00 | 0.46 | 0.95 | -0.22 | 0.14 | 0.22 | 0.43 |
| SOLUSD | 0.30 | 0.82 | 0.82 | 0.10 | 0.23 | 0.16 | 0.46 | 1.00 | 0.45 | -0.17 | 0.07 | 0.18 | 0.79 |
| US500 | 0.51 | 0.50 | 0.50 | 0.06 | 0.32 | 0.21 | 0.95 | 0.45 | 1.00 | -0.24 | 0.13 | 0.20 | 0.41 |
| USDCAD | -0.68 | -0.23 | -0.18 | -0.63 | -0.08 | -0.60 | -0.22 | -0.17 | -0.24 | 1.00 | 0.37 | -0.37 | -0.19 |
| USDJPY | -0.35 | 0.06 | 0.08 | -0.58 | 0.69 | -0.53 | 0.14 | 0.07 | 0.13 | 0.37 | 1.00 | -0.26 | 0.06 |
| XAUUSD | 0.46 | 0.27 | 0.21 | 0.41 | 0.06 | 0.40 | 0.22 | 0.18 | 0.20 | -0.37 | -0.26 | 1.00 | 0.22 |
| XRPUSD | 0.31 | 0.80 | 0.77 | 0.10 | 0.22 | 0.16 | 0.43 | 0.79 | 0.41 | -0.19 | 0.06 | 0.22 | 1.00 |
