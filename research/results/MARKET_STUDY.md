# Market selection and scalping study

Generated 2026-12-23 09:19 UTC. Rules, costs and honesty checks: top of research/market_study.py.

## Costs against candle size

| market | spread % | source | M1 range % | M5 range % | M15 range % | round-trip cost as share of an M5 candle |
|---|---|---|---|---|---|---|
| AUDUSD | 0.0169 | broker (2 samples) | 0.013 | 0.033 | 0.059 | 64% |
| BTCUSD | 0.0600 | assumed | 0.061 | 0.161 | 0.297 | 47% |
| ETHUSD | 0.3173 | broker (1 samples) | 0.083 | 0.213 | 0.386 | 186% |
| EURUSD | 0.0065 | broker (1 samples) | 0.010 | 0.025 | 0.045 | 32% |
| GBPJPY | 0.0160 | assumed | 0.014 | 0.033 | 0.059 | 61% |
| GBPUSD | 0.0063 | broker (1 samples) | 0.011 | 0.026 | 0.046 | 30% |
| NAS100 | 0.0070 | assumed | 0.041 | 0.095 | 0.168 | 9% |
| SOLUSD | 0.1200 | assumed | 0.102 | 0.253 | 0.453 | 59% |
| US500 | 0.0286 | broker (1 samples) | 0.023 | 0.056 | 0.099 | 64% |
| USDCAD | 0.0104 | broker (1 samples) | 0.008 | 0.020 | 0.037 | 64% |
| USDJPY | 0.0062 | broker (1 samples) | 0.014 | 0.034 | 0.061 | 23% |
| XAUUSD | 0.0100 | assumed | 0.045 | 0.108 | 0.191 | 12% |
| XRPUSD | 0.1500 | assumed | 0.097 | 0.243 | 0.437 | 77% |

Spreads are the median of the samples counted above, one or two per market so far, taken on 2026-12-23 between 09:00 and 09:20 UTC. News and the daily rollover are wider, so real costs are not lower than these.

## Every rule tested, by timeframe (all markets of the group)

| set | group | TF | configs | profitable before costs (holdout) | profitable after costs (dev AND holdout) | median exp before costs | median exp after costs |
|---|---|---|---|---|---|---|---|
| new | A gold | M1 | 160 | 74 | 0 | -0.002 | -0.171 |
| new | A gold | M3 | 160 | 115 | 0 | +0.015 | -0.115 |
| new | A gold | M5 | 160 | 76 | 0 | +0.000 | -0.102 |
| new | A gold | M15 | 160 | 112 | 3 | +0.019 | -0.041 |
| new | B gold+forex | M1 | 759 | 340 | 2 | -0.005 | -0.194 |
| new | B gold+forex | M3 | 890 | 435 | 0 | -0.001 | -0.186 |
| new | B gold+forex | M5 | 981 | 428 | 0 | -0.005 | -0.180 |
| new | B gold+forex | M15 | 1100 | 575 | 3 | +0.004 | -0.142 |
| new | C crypto | M1 | 208 | 127 | 0 | +0.021 | -0.182 |
| new | C crypto | M3 | 347 | 203 | 0 | +0.019 | -0.184 |
| new | C crypto | M5 | 402 | 244 | 0 | +0.024 | -0.173 |
| new | C crypto | M15 | 461 | 195 | 0 | -0.013 | -0.196 |
| new | (ref) US indices | M1 | 222 | 100 | 0 | -0.005 | -0.170 |
| new | (ref) US indices | M3 | 284 | 154 | 0 | +0.004 | -0.140 |
| new | (ref) US indices | M5 | 302 | 173 | 0 | +0.009 | -0.117 |
| new | (ref) US indices | M15 | 309 | 137 | 4 | -0.014 | -0.122 |
| old | A gold | M5 | 60 | 53 | 1 | +0.044 | -0.024 |
| old | A gold | M15 | 60 | 46 | 21 | +0.117 | +0.067 |
| old | B gold+forex | M5 | 411 | 124 | 1 | -0.036 | -0.191 |
| old | B gold+forex | M15 | 420 | 184 | 24 | -0.017 | -0.129 |
| old | C crypto | M5 | 189 | 99 | 0 | +0.002 | -0.174 |
| old | C crypto | M15 | 207 | 149 | 6 | +0.045 | -0.088 |
| old | (ref) US indices | M5 | 108 | 60 | 7 | +0.015 | -0.146 |
| old | (ref) US indices | M15 | 117 | 61 | 14 | +0.003 | -0.084 |

## Portfolios from blind walk-forward trades only (2024 to now)

| set | group | trades | per day | win % | exp before | exp after | PF | total R | max DD R | Sharpe | months up | worst losing run | losing-year chance | 95% DD at 0.5% risk |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| new | A gold | 756 | 0.72 | 35.6 | -0.000 | -0.059 | 0.91 | -44.9 | 62.1 | -0.58 | 13/33 | 12 | 74% | 32.1% |
| new | B gold+forex | 1024 | 0.98 | 34.9 | -0.024 | -0.108 | 0.85 | -110.8 | 114.2 | -1.21 | 12/35 | 13 | 90% | 45.7% |
| new | C crypto | 452 | 0.42 | 33.2 | -0.033 | -0.214 | 0.72 | -96.5 | 106.3 | -1.71 | 3/32 | 14 | 97% | 36.8% |
| new | (ref) US indices | 907 | 0.87 | 39.3 | -0.014 | -0.080 | 0.87 | -73.0 | 85.7 | -0.94 | 10/35 | 13 | 86% | 33.5% |
| old | A gold | 507 | 0.48 | 31.4 | +0.097 | +0.052 | 1.08 | 26.4 | 31.9 | 0.4 | 12/26 | 12 | 32% | 22.1% |
| old | B gold+forex | 2108 | 2.01 | 32.7 | +0.015 | -0.062 | 0.91 | -130.4 | 151.5 | -0.85 | 14/35 | 15 | 83% | 64.8% |
| old | C crypto | 629 | 0.59 | 30.2 | +0.002 | -0.137 | 0.82 | -85.9 | 92.5 | -1.19 | 6/30 | 13 | 91% | 40.1% |
| old | (ref) US indices | 1021 | 0.98 | 31.1 | +0.068 | +0.022 | 1.03 | 22.3 | 40.3 | 0.21 | 17/35 | 16 | 41% | 29.5% |

## Same, per market

| set | market | trades | win % | exp before | exp after | PF | total R | max DD R |
|---|---|---|---|---|---|---|---|---|
| new | BTCUSD | 74 | 21.6 | -0.341 | -0.529 | 0.41 | -39.1 | 40.9 |
| new | GBPJPY | 81 | 34.6 | +0.045 | -0.150 | 0.81 | -12.2 | 13.4 |
| new | GBPUSD | 57 | 28.1 | -0.212 | -0.344 | 0.57 | -19.6 | 24.2 |
| new | NAS100 | 812 | 39.5 | -0.028 | -0.081 | 0.87 | -65.5 | 78.2 |
| new | SOLUSD | 21 | 33.3 | -0.009 | -0.216 | 0.73 | -4.5 | 6.4 |
| new | US500 | 95 | 36.8 | +0.100 | -0.079 | 0.89 | -7.5 | 14.6 |
| new | USDCAD | 41 | 31.7 | -0.151 | -0.347 | 0.58 | -14.2 | 15.1 |
| new | USDJPY | 89 | 34.8 | -0.107 | -0.223 | 0.69 | -19.9 | 24.2 |
| new | XAUUSD | 756 | 35.6 | -0.000 | -0.059 | 0.91 | -44.9 | 62.1 |
| new | XRPUSD | 357 | 35.6 | +0.030 | -0.148 | 0.8 | -52.9 | 61.4 |
| old | BTCUSD | 42 | 26.2 | +0.038 | -0.147 | 0.83 | -6.2 | 15.4 |
| old | EURUSD | 324 | 36.4 | -0.022 | -0.092 | 0.85 | -29.7 | 42.5 |
| old | GBPJPY | 89 | 40.4 | -0.066 | -0.183 | 0.7 | -16.3 | 28.6 |
| old | GBPUSD | 238 | 25.2 | -0.013 | -0.117 | 0.86 | -27.7 | 42.3 |
| old | NAS100 | 1021 | 31.1 | +0.068 | +0.022 | 1.03 | 22.3 | 40.3 |
| old | SOLUSD | 587 | 30.5 | -0.000 | -0.136 | 0.82 | -79.7 | 84.4 |
| old | USDCAD | 86 | 36.0 | +0.077 | -0.092 | 0.88 | -7.9 | 17.1 |
| old | USDJPY | 864 | 33.0 | -0.009 | -0.087 | 0.87 | -75.2 | 87.3 |
| old | XAUUSD | 507 | 31.4 | +0.097 | +0.052 | 1.08 | 26.4 | 31.9 |

## Chosen on dev: 0 of 9880 configs; passed every check: 0

(With 9880 tries, about 227 would reach t >= 2 by luck alone if the rules had no edge and no costs.)

| market | set | rule | dev n | dev exp | dev t | hold n | hold win % | hold exp | hold PF | exp, 5 min late | exp, cost x1.5 | random p | passed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|

## Closest to passing: 61 configs positive after costs in both periods, none strong enough

Ranked with both periods visible, so this list is NOT proof of an edge. It only says what is worth watching without orders.

| market | set | rule | dev n | dev exp | dev PF | dev t | hold n | hold win % | hold exp | hold PF |
|---|---|---|---|---|---|---|---|---|---|---|
| NAS100 | old | 15 trend_pullback 4.0 1.0 | 737 | +0.079 | 1.12 | 1.2 | 402 | 32.8 | +0.122 | 1.18 |
| XAUUSD | old | 15 donchian_trend 3.5 1.5 | 442 | +0.070 | 1.13 | 1.03 | 228 | 44.7 | +0.192 | 1.37 |
| NAS100 | old | 15 trend_pullback 4.0 1.5 | 713 | +0.068 | 1.1 | 1.03 | 395 | 32.7 | +0.105 | 1.16 |
| NAS100 | old | 15 trend_pullback 3.5 1.0 | 746 | +0.061 | 1.09 | 0.98 | 406 | 34.2 | +0.119 | 1.18 |
| XAUUSD | old | 15 donchian_trend 3.0 1.5 | 452 | +0.061 | 1.11 | 0.93 | 233 | 44.2 | +0.150 | 1.29 |
| XAUUSD | old | 15 donchian_trend 3.0 1.0 | 485 | +0.055 | 1.09 | 0.82 | 251 | 40.6 | +0.183 | 1.32 |
| NAS100 | old | 15 ttm_squeeze 4.0 1.0 | 395 | +0.114 | 1.15 | 1.13 | 204 | 26.5 | +0.053 | 1.07 |
| NAS100 | old | 15 trend_pullback 3.5 1.5 | 721 | +0.052 | 1.08 | 0.84 | 400 | 34.2 | +0.116 | 1.18 |
| NAS100 | old | 15 trend_pullback 3.0 1.0 | 756 | +0.049 | 1.07 | 0.84 | 418 | 35.6 | +0.100 | 1.16 |
| XAUUSD | old | 15 donchian_trend 4.0 1.5 | 434 | +0.048 | 1.09 | 0.68 | 224 | 44.6 | +0.229 | 1.45 |
| XAUUSD | old | 15 supertrend_flip 4.0 1.0 | 157 | +0.048 | 1.1 | 0.49 | 83 | 45.8 | +0.175 | 1.4 |
| XAUUSD | old | 15 donchian_trend 3.5 1.0 | 471 | +0.047 | 1.08 | 0.66 | 244 | 40.2 | +0.153 | 1.26 |
| NAS100 | old | 15 squeeze_breakout 3.5 1.5 | 560 | +0.047 | 1.06 | 0.58 | 331 | 27.2 | +0.046 | 1.06 |
| XAUUSD | old | 15 donchian_trend 4.0 1.0 | 462 | +0.046 | 1.07 | 0.62 | 237 | 40.5 | +0.207 | 1.36 |
| NAS100 | old | 15 squeeze_breakout 3.5 1.0 | 578 | +0.045 | 1.06 | 0.56 | 344 | 27.0 | +0.074 | 1.1 |
| NAS100 | old | 15 ttm_squeeze 3.5 1.0 | 396 | +0.088 | 1.12 | 0.94 | 205 | 28.3 | +0.045 | 1.06 |
| XAUUSD | new | 15 burst any all 3.0 1.5 | 1081 | +0.047 | 1.07 | 1.07 | 633 | 37.0 | +0.043 | 1.07 |
| XAUUSD | old | 15 trend_pullback 3.0 1.5 | 707 | +0.043 | 1.07 | 0.73 | 424 | 34.2 | +0.094 | 1.15 |
| XAUUSD | old | 15 supertrend_flip 3.5 1.0 | 157 | +0.042 | 1.09 | 0.43 | 83 | 45.8 | +0.159 | 1.36 |
| NAS100 | old | 15 squeeze_breakout 4.0 1.0 | 572 | +0.041 | 1.05 | 0.47 | 335 | 25.1 | +0.068 | 1.09 |
| XAUUSD | old | 15 trend_pullback 4.0 1.0 | 705 | +0.040 | 1.06 | 0.6 | 416 | 32.5 | +0.091 | 1.13 |
| XAUUSD | old | 15 trend_pullback 4.0 1.5 | 674 | +0.040 | 1.06 | 0.6 | 405 | 32.6 | +0.101 | 1.15 |
| XAUUSD | old | 15 supertrend_flip 4.0 1.5 | 157 | +0.034 | 1.07 | 0.35 | 83 | 45.8 | +0.168 | 1.39 |
| NAS100 | old | 15 squeeze_breakout 3.0 1.5 | 567 | +0.062 | 1.08 | 0.83 | 339 | 28.9 | +0.032 | 1.04 |
| XAUUSD | old | 15 supertrend_flip 3.0 1.0 | 157 | +0.031 | 1.07 | 0.32 | 83 | 45.8 | +0.123 | 1.28 |
| XAUUSD | old | 15 trend_pullback 3.5 1.5 | 687 | +0.029 | 1.04 | 0.47 | 412 | 32.8 | +0.080 | 1.12 |
| XAUUSD | old | 15 trend_pullback 3.5 1.0 | 718 | +0.027 | 1.04 | 0.43 | 424 | 33.3 | +0.098 | 1.15 |
| XAUUSD | old | 15 supertrend_flip 3.5 1.5 | 157 | +0.026 | 1.06 | 0.27 | 83 | 45.8 | +0.155 | 1.36 |
| XAUUSD | new | 15 burst any liquid 3.0 1.5 | 807 | +0.049 | 1.08 | 0.97 | 391 | 36.3 | +0.023 | 1.04 |
| SOLUSD | old | 15 vwap_reclaim 4.0 1.5 | 841 | +0.041 | 1.06 | 0.67 | 417 | 34.3 | +0.022 | 1.03 |
| BTCUSD | old | 15 donchian_trend 4.0 1.5 | 606 | +0.021 | 1.03 | 0.33 | 354 | 35.0 | +0.046 | 1.07 |
| SOLUSD | old | 15 vwap_reclaim 3.5 1.0 | 849 | +0.033 | 1.05 | 0.55 | 416 | 33.9 | +0.019 | 1.03 |
| NAS100 | old | 5 supertrend_flip 3.5 1.0 | 479 | +0.018 | 1.04 | 0.31 | 257 | 42.0 | +0.020 | 1.04 |
| NAS100 | old | 15 trend_pullback 3.0 1.5 | 730 | +0.018 | 1.03 | 0.31 | 403 | 35.7 | +0.095 | 1.15 |
| NAS100 | old | 15 fvg_retest 3.0 1.0 | 1277 | +0.017 | 1.02 | 0.36 | 761 | 31.3 | +0.018 | 1.03 |
| NAS100 | old | 5 donchian_trend 3.5 1.0 | 1491 | +0.016 | 1.03 | 0.4 | 858 | 37.6 | +0.053 | 1.09 |
| SOLUSD | old | 15 vwap_reclaim 3.5 1.5 | 843 | +0.030 | 1.04 | 0.52 | 417 | 34.5 | +0.015 | 1.02 |
| USDJPY | old | 15 rsi2_pullback 3.5 1.5 | 1217 | +0.015 | 1.03 | 0.37 | 698 | 40.4 | +0.035 | 1.07 |
| NAS100 | new | 15 three any liquid 3.0 1.5 | 1533 | +0.025 | 1.04 | 0.68 | 863 | 36.6 | +0.014 | 1.02 |
| XAUUSD | old | 15 supertrend_flip 3.0 1.5 | 157 | +0.013 | 1.03 | 0.14 | 83 | 45.8 | +0.119 | 1.28 |
| USDJPY | old | 15 rsi2_pullback 4.0 1.5 | 1205 | +0.012 | 1.02 | 0.29 | 694 | 40.3 | +0.051 | 1.09 |
| BTCUSD | old | 15 donchian_trend 3.5 1.5 | 614 | +0.011 | 1.02 | 0.18 | 363 | 34.7 | +0.024 | 1.04 |
| NAS100 | new | 15 three any all 3.0 1.5 | 1864 | +0.011 | 1.02 | 0.33 | 1138 | 37.2 | +0.012 | 1.02 |
| XAUUSD | old | 15 rsi2_pullback 3.5 1.5 | 1132 | +0.011 | 1.02 | 0.27 | 642 | 40.3 | +0.032 | 1.06 |
| NAS100 | old | 15 ttm_squeeze 3.0 1.0 | 399 | +0.010 | 1.01 | 0.12 | 207 | 31.4 | +0.085 | 1.12 |
| XAUUSD | old | 15 vwap_reclaim 3.0 1.5 | 564 | +0.009 | 1.01 | 0.15 | 299 | 35.8 | +0.154 | 1.25 |
| GBPJPY | new | 1 burst matched all 3.0 1.5 | 252 | +0.008 | 1.01 | 0.08 | 54 | 46.3 | +0.118 | 1.19 |
| NAS100 | new | 15 burst any all 2.0 1.0 | 1462 | +0.007 | 1.01 | 0.18 | 710 | 35.9 | +0.009 | 1.01 |
| NAS100 | old | 5 donchian_trend 3.0 1.5 | 1437 | +0.007 | 1.01 | 0.2 | 832 | 40.0 | +0.048 | 1.09 |
| GBPJPY | new | 1 burst any all 3.0 1.5 | 339 | +0.006 | 1.01 | 0.08 | 56 | 46.4 | +0.124 | 1.2 |
| NAS100 | old | 5 supertrend_flip 4.0 1.0 | 479 | +0.013 | 1.03 | 0.22 | 257 | 41.2 | +0.006 | 1.01 |
| NAS100 | old | 5 supertrend_flip 4.0 1.5 | 476 | +0.009 | 1.02 | 0.15 | 257 | 41.6 | +0.006 | 1.01 |
| XAUUSD | old | 15 rsi2_pullback 3.0 1.0 | 1266 | +0.005 | 1.01 | 0.11 | 703 | 37.3 | +0.006 | 1.01 |
| NAS100 | old | 5 squeeze_breakout 3.0 1.5 | 1375 | +0.013 | 1.02 | 0.29 | 918 | 31.8 | +0.004 | 1.01 |
| XAUUSD | new | 15 burst matched liquid 3.0 1.5 | 515 | +0.007 | 1.01 | 0.12 | 232 | 35.3 | +0.004 | 1.01 |
| XAUUSD | old | 5 supertrend_flip 3.5 1.0 | 444 | +0.028 | 1.05 | 0.45 | 253 | 43.9 | +0.003 | 1.01 |
| NAS100 | new | 15 three matched liquid 3.0 1.5 | 972 | +0.023 | 1.04 | 0.52 | 581 | 36.1 | +0.002 | 1.0 |
| NAS100 | old | 5 donchian_trend 3.0 1.0 | 1529 | +0.002 | 1.0 | 0.04 | 883 | 38.2 | +0.043 | 1.07 |
| USDJPY | old | 15 rsi2_pullback 3.0 1.5 | 1224 | +0.002 | 1.0 | 0.04 | 704 | 40.6 | +0.028 | 1.05 |
| SOLUSD | old | 15 trend_pullback 3.0 1.5 | 1114 | +0.001 | 1.0 | 0.02 | 516 | 35.3 | +0.025 | 1.04 |
| XAUUSD | old | 15 squeeze_breakout 4.0 1.5 | 559 | +0.001 | 1.0 | 0.01 | 374 | 26.5 | +0.052 | 1.07 |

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
