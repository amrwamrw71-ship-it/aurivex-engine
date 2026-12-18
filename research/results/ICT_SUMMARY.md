# ICT + Quarterly Theory + CRT — 2026-12-18 13:07 UTC

5m HistData 2015 -> now, holdout 2023+, spread on every trade, same-bar stop+target = loss.

## XAUUSD
configs 144, dev-positive 7/129

| cfg | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': 'crt', 'timing': 'any', 'true_open': True, 'bias': 'trend'} | 192 | 42.7 | 0.063 | 95 | 44.2 | -0.028 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'any', 'true_open': True, 'bias': 'none'} | 402 | 39.6 | 0.02 | 219 | 37.0 | -0.048 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '2R', 'timing': 'any', 'true_open': True, 'bias': 'trend'} | 216 | 42.1 | 0.012 | 106 | 41.5 | -0.086 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'any', 'true_open': True, 'bias': 'trend'} | 216 | 39.4 | 0.011 | 106 | 37.7 | -0.124 |
| {'tf': '4H', 'entry': 'model1', 'target': 'crt', 'timing': 'any', 'true_open': True, 'bias': 'trend'} | 596 | 41.6 | 0.009 | 257 | 41.6 | -0.057 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': 'crt', 'timing': 'any', 'true_open': True, 'bias': 'none'} | 357 | 42.9 | 0.009 | 202 | 40.1 | -0.07 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 431 | 38.3 | 0.006 | 184 | 39.1 | 0.002 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '2R', 'timing': 'any', 'true_open': False, 'bias': 'trend'} | 408 | 42.9 | -0.006 | 181 | 43.1 | -0.043 |

Friends-like (MSS+FVG entry, killzones, 3R target):

| cfg | all n | all WR | all exp | hold WR | hold exp |
|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 375 | 34.7 | -0.059 | 35.6 | -0.002 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 187 | 33.2 | -0.117 | 37.3 | 0.025 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 186 | 35.5 | -0.04 | 36.1 | 0.003 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 216 | 32.9 | -0.094 | 33.3 | -0.07 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 105 | 36.2 | -0.077 | 42.1 | 0.103 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 108 | 34.3 | -0.027 | 33.3 | -0.053 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 1675 | 30.0 | -0.125 | 32.9 | 0.01 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 904 | 29.5 | -0.126 | 33.0 | 0.032 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 915 | 30.1 | -0.112 | 30.9 | -0.03 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 942 | 28.2 | -0.177 | 28.3 | -0.103 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 503 | 27.8 | -0.183 | 28.6 | -0.07 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 489 | 28.8 | -0.156 | 27.2 | -0.144 |

best: {"cfg": {"tf": "4H", "entry": "mss_fvg", "target": "crt", "timing": "any", "true_open": true, "bias": "trend"}, "dev": {"n": 192, "wr": 42.7, "exp": 0.063, "pf": 1.12, "total_r": 12.1, "max_dd_r": 19.9, "per_year": 24.4, "avg_win": 1.4, "avg_loss": -0.94}, "holdout": {"n": 95, "wr": 44.2, "exp": -0.028, "pf": 0.95, "total_r": -2.6, "max_dd_r": 14.6, "per_year": 24.8, "avg_win": 1.21, "avg_loss": -1.01}, "all": {"n": 287, "wr": 43.2, "exp": 0.033, "pf": 1.06, "total_r": 9.5, "max_dd_r": 28.8, "per_year": 24.4, "avg_win": 1.34, "avg_loss": -0.96}, "random_p": null, "pass": false, "trades_per_day": 1.02}

## EURUSD
configs 144, dev-positive 5/135

| cfg | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 152 | 36.2 | 0.052 | 60 | 38.3 | -0.057 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 385 | 35.1 | 0.036 | 159 | 38.4 | 0.035 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '2R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 152 | 42.1 | 0.028 | 60 | 40.0 | -0.133 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 362 | 37.8 | 0.025 | 161 | 31.1 | -0.267 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 202 | 35.1 | 0.015 | 80 | 41.2 | 0.052 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'any', 'true_open': True, 'bias': 'none'} | 453 | 40.6 | -0.012 | 190 | 44.7 | 0.069 |
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 680 | 40.6 | -0.014 | 283 | 37.1 | -0.179 |
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 362 | 41.7 | -0.017 | 161 | 36.0 | -0.215 |

Friends-like (MSS+FVG entry, killzones, 3R target):

| cfg | all n | all WR | all exp | hold WR | hold exp |
|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 544 | 36.0 | 0.036 | 38.4 | 0.035 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 282 | 36.9 | 0.025 | 41.2 | 0.052 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 266 | 33.5 | -0.025 | 43.6 | 0.201 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 212 | 36.8 | 0.021 | 38.3 | -0.057 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 115 | 35.7 | -0.07 | 41.2 | -0.088 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 97 | 30.9 | -0.102 | 45.8 | 0.011 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 1761 | 27.3 | -0.24 | 25.2 | -0.353 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 935 | 27.6 | -0.246 | 22.0 | -0.501 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 930 | 27.2 | -0.247 | 23.8 | -0.402 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 958 | 25.6 | -0.318 | 22.5 | -0.493 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 495 | 25.5 | -0.346 | 21.9 | -0.589 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 482 | 25.9 | -0.319 | 23.3 | -0.522 |

best: {"cfg": {"tf": "4H", "entry": "mss_fvg", "target": "3R", "timing": "kz", "true_open": true, "bias": "none"}, "dev": {"n": 152, "wr": 36.2, "exp": 0.052, "pf": 1.08, "total_r": 7.9, "max_dd_r": 21.1, "per_year": 19.2, "avg_win": 1.97, "avg_loss": -1.04}, "holdout": {"n": 60, "wr": 38.3, "exp": -0.057, "pf": 0.91, "total_r": -3.4, "max_dd_r": 17.6, "per_year": 16.4, "avg_win": 1.59, "avg_loss": -1.08}, "all": {"n": 212, "wr": 36.8, "exp": 0.021, "pf": 1.03, "total_r": 4.5, "max_dd_r": 34.0, "per_year": 18.2, "avg_win": 1.86, "avg_loss": -1.05}, "random_p": null, "pass": false, "trades_per_day": 1.02}

## GBPUSD
configs 144, dev-positive 9/138

| cfg | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 195 | 37.4 | 0.089 | 78 | 30.8 | -0.286 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 391 | 39.9 | 0.056 | 148 | 31.1 | -0.271 |
| {'tf': '4H', 'entry': 'model1', 'target': 'crt', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 372 | 42.7 | 0.047 | 140 | 31.4 | -0.407 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'any', 'true_open': True, 'bias': 'pd'} | 227 | 45.4 | 0.032 | 90 | 42.2 | -0.193 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'any', 'true_open': True, 'bias': 'pd'} | 713 | 41.8 | 0.023 | 305 | 38.7 | -0.162 |
| {'tf': '4H', 'entry': 'model1', 'target': 'crt', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 342 | 40.1 | 0.022 | 139 | 32.4 | -0.32 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 365 | 37.8 | 0.018 | 150 | 29.3 | -0.252 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'any', 'true_open': False, 'bias': 'pd'} | 536 | 40.1 | 0.009 | 231 | 35.5 | -0.206 |

Friends-like (MSS+FVG entry, killzones, 3R target):

| cfg | all n | all WR | all exp | hold WR | hold exp |
|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 547 | 30.9 | -0.124 | 31.2 | -0.191 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 273 | 35.5 | -0.018 | 30.8 | -0.286 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 270 | 30.7 | -0.129 | 32.5 | -0.182 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 240 | 35.0 | -0.031 | 37.7 | 0.002 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 117 | 38.5 | -0.036 | 40.6 | -0.152 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 115 | 33.9 | -0.073 | 36.1 | -0.106 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 1743 | 32.0 | -0.107 | 32.4 | -0.121 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 958 | 31.3 | -0.129 | 29.3 | -0.211 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 952 | 31.2 | -0.108 | 31.4 | -0.105 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 968 | 31.0 | -0.152 | 32.1 | -0.15 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 490 | 32.4 | -0.092 | 31.8 | -0.156 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 495 | 31.3 | -0.14 | 29.5 | -0.2 |

best: {"cfg": {"tf": "4H", "entry": "mss_fvg", "target": "3R", "timing": "kz", "true_open": false, "bias": "pd"}, "dev": {"n": 195, "wr": 37.4, "exp": 0.089, "pf": 1.13, "total_r": 17.3, "max_dd_r": 23.9, "per_year": 24.7, "avg_win": 2.03, "avg_loss": -1.07}, "holdout": {"n": 78, "wr": 30.8, "exp": -0.286, "pf": 0.63, "total_r": -22.3, "max_dd_r": 21.4, "per_year": 20.3, "avg_win": 1.56, "avg_loss": -1.11}, "all": {"n": 273, "wr": 35.5, "exp": -0.018, "pf": 0.97, "total_r": -5.0, "max_dd_r": 24.2, "per_year": 23.2, "avg_win": 1.91, "avg_loss": -1.08}, "random_p": null, "pass": false, "trades_per_day": 1.03}

## NSXUSD
configs 144, dev-positive 0/130

| cfg | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 472 | 38.3 | -0.047 | 173 | 41.0 | 0.074 |
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 288 | 37.8 | -0.065 | 111 | 43.2 | 0.142 |
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'any', 'true_open': False, 'bias': 'pd'} | 1011 | 38.4 | -0.067 | 411 | 42.8 | 0.064 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 624 | 30.8 | -0.078 | 304 | 27.3 | -0.038 |
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'any', 'true_open': False, 'bias': 'trend'} | 1037 | 38.2 | -0.08 | 438 | 45.0 | 0.089 |
| {'tf': '4H', 'entry': 'model1', 'target': '2R', 'timing': 'any', 'true_open': True, 'bias': 'pd'} | 584 | 37.8 | -0.08 | 241 | 41.9 | 0.099 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'any', 'true_open': False, 'bias': 'trend'} | 1036 | 33.5 | -0.083 | 437 | 40.7 | 0.107 |
| {'tf': '4H', 'entry': 'model1', 'target': '3R', 'timing': 'any', 'true_open': False, 'bias': 'pd'} | 1010 | 32.9 | -0.084 | 411 | 38.9 | 0.115 |

Friends-like (MSS+FVG entry, killzones, 3R target):

| cfg | all n | all WR | all exp | hold WR | hold exp |
|---|---|---|---|---|---|
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 401 | 28.9 | -0.169 | 28.9 | -0.067 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 195 | 29.7 | -0.14 | 27.5 | -0.169 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 203 | 28.1 | -0.241 | 29.6 | -0.089 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 222 | 26.6 | -0.238 | 21.7 | -0.284 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 105 | 26.7 | -0.261 | 23.8 | -0.284 |
| {'tf': '4H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 110 | 24.5 | -0.354 | 32.1 | -0.046 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'none'} | 1705 | 27.0 | -0.18 | 25.0 | -0.144 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'pd'} | 896 | 26.5 | -0.2 | 29.9 | 0.031 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': False, 'bias': 'trend'} | 928 | 29.6 | -0.065 | 27.3 | -0.038 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'none'} | 942 | 25.5 | -0.23 | 23.4 | -0.19 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'pd'} | 479 | 26.7 | -0.176 | 30.3 | 0.075 |
| {'tf': '1H', 'entry': 'mss_fvg', 'target': '3R', 'timing': 'kz', 'true_open': True, 'bias': 'trend'} | 481 | 27.7 | -0.126 | 25.0 | -0.1 |

best: {"cfg": {"tf": "4H", "entry": "model1", "target": "2R", "timing": "kz", "true_open": false, "bias": "pd"}, "dev": {"n": 472, "wr": 38.3, "exp": -0.047, "pf": 0.93, "total_r": -22.2, "max_dd_r": 62.4, "per_year": 59.3, "avg_win": 1.68, "avg_loss": -1.12}, "holdout": {"n": 173, "wr": 41.0, "exp": 0.074, "pf": 1.12, "total_r": 12.8, "max_dd_r": 10.1, "per_year": 44.9, "avg_win": 1.7, "avg_loss": -1.06}, "all": {"n": 645, "wr": 39.1, "exp": -0.015, "pf": 0.98, "total_r": -9.4, "max_dd_r": 62.4, "per_year": 54.4, "avg_win": 1.69, "avg_loss": -1.1}, "random_p": null, "pass": false, "trades_per_day": 1.05}

PASSED: []