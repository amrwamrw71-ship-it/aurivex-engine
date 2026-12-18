# ICT round 2 (2022 model, Silver Bullet, SMT, BE/partials) on 1-minute data — 2026-12-18 17:05 UTC

DEV 2019-2022, HOLDOUT 2023+, spread on every trade, same-minute stop+target = stop first.

## XAUUSD
setups {'2022': 526, 'silver_bullet': 5930}, configs 225, dev-positive 0/21
medians: {"2022": {"median_dev_exp": -0.2025, "median_hold_exp": -0.2565, "median_wr": 32.3}, "silver_bullet": {"median_dev_exp": -0.507, "median_hold_exp": -0.262, "median_wr": 27.8}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': False} | 160 | 38.8 | -0.156 | 137 | 36.5 | -0.104 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': False} | 170 | 32.4 | -0.174 | 145 | 26.9 | -0.295 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 170 | 24.1 | -0.177 | 145 | 18.6 | -0.343 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 160 | 29.4 | -0.191 | 137 | 26.3 | -0.192 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 170 | 48.8 | -0.192 | 145 | 42.8 | -0.3 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 160 | 47.5 | -0.197 | 137 | 46.7 | -0.198 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'none', 'smt': False} | 170 | 35.9 | -0.208 | 145 | 33.1 | -0.225 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 170 | 48.2 | -0.211 | 145 | 43.4 | -0.257 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 170 | 27.6 | -0.215 | 145 | 25.5 | -0.256 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'none', 'smt': False} | 160 | 31.9 | -0.242 | 137 | 27.7 | -0.23 |

gross (before spread) median R/trade over all configs: 0.015

Smaller samples (dev n >= 60, NOT enough to pass, shown to see SMT / single-killzone variants):
| model | params | dev n | dev WR | dev exp | hold n | hold exp | gross |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': True} | 72 | 31.9 | 0.041 | 66 | -0.43 | -0.018 |
| 2022 | {'kz': 'both', 'fvgmin': 0.3, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 64 | 32.8 | -0.001 | 45 | -0.173 | 0.096 |
| 2022 | {'kz': 'both', 'fvgmin': 0.3, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 64 | 37.5 | -0.017 | 45 | -0.114 | 0.111 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': True} | 72 | 36.1 | -0.033 | 66 | -0.423 | -0.053 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': True} | 69 | 40.6 | -0.048 | 64 | -0.203 | 0.059 |
| 2022 | {'kz': 'both', 'fvgmin': 0.3, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 64 | 54.7 | -0.049 | 45 | -0.186 | 0.063 |
| 2022 | {'kz': 'both', 'fvgmin': 0.3, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 64 | 54.7 | -0.049 | 45 | -0.215 | 0.05 |
| 2022 | {'kz': 'both', 'fvgmin': 0.3, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': False} | 64 | 37.5 | -0.051 | 45 | -0.311 | 0.01 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'be', 'smt': True} | 69 | 29.0 | -0.052 | 64 | -0.339 | -0.009 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': True} | 72 | 51.4 | -0.053 | 66 | -0.395 | -0.05 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'none', 'smt': True} | 69 | 36.2 | -0.068 | 64 | -0.357 | -0.026 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 81 | 30.9 | -0.079 | 79 | -0.242 | -0.041 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "edge", "target": "2R", "mgmt": "none", "smt": false}, "dev": {"n": 160, "wr": 38.8, "exp": -0.156, "pf": 0.79, "total_r": -24.9, "max_dd_r": 26.3, "per_year": 40.5, "avg_win": 1.53, "avg_loss": -1.22}, "holdout": {"n": 137, "wr": 36.5, "exp": -0.104, "pf": 0.85, "total_r": -14.2, "max_dd_r": 26.3, "per_year": 36.8, "avg_win": 1.66, "avg_loss": -1.12}, "all": {"n": 297, "wr": 37.7, "exp": -0.132, "pf": 0.82, "total_r": -39.1, "max_dd_r": 44.2, "per_year": 38.4, "avg_win": 1.59, "avg_loss": -1.17}, "random_p": null, "pass": false}

## EURUSD
setups {'2022': 597, 'silver_bullet': 5992}, configs 225, dev-positive 0/27
medians: {"2022": {"median_dev_exp": -0.2845, "median_hold_exp": -0.1845, "median_wr": 26.3}, "silver_bullet": {"median_dev_exp": -0.711, "median_hold_exp": -0.713, "median_wr": 27.3}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'partial', 'smt': False} | 164 | 50.0 | -0.201 | 163 | 50.9 | -0.131 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'partial', 'smt': False} | 154 | 51.3 | -0.205 | 151 | 47.0 | -0.194 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'be', 'smt': False} | 164 | 14.6 | -0.218 | 163 | 22.1 | -0.082 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'be', 'smt': False} | 154 | 13.6 | -0.222 | 151 | 21.9 | -0.136 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'none', 'smt': False} | 154 | 23.4 | -0.227 | 151 | 25.8 | -0.209 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'none', 'smt': False} | 164 | 25.0 | -0.228 | 163 | 27.6 | -0.126 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 191 | 48.7 | -0.255 | 196 | 52.0 | -0.162 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 191 | 48.7 | -0.266 | 196 | 50.5 | -0.178 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 178 | 48.9 | -0.281 | 180 | 49.4 | -0.169 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 178 | 49.4 | -0.288 | 180 | 50.0 | -0.191 |

gross (before spread) median R/trade over all configs: 0.112

Smaller samples (dev n >= 60, NOT enough to pass, shown to see SMT / single-killzone variants):
| model | params | dev n | dev WR | dev exp | hold n | hold exp | gross |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'none', 'smt': True} | 73 | 31.5 | 0.225 | 68 | -0.028 | 0.352 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'none', 'smt': True} | 74 | 31.1 | 0.128 | 75 | -0.098 | 0.245 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'be', 'smt': True} | 73 | 17.8 | 0.071 | 68 | 0.077 | 0.323 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'be', 'smt': True} | 74 | 17.6 | 0.03 | 75 | -0.084 | 0.204 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'partial', 'smt': True} | 73 | 60.3 | 0.029 | 68 | -0.077 | 0.227 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'partial', 'smt': True} | 74 | 58.1 | -0.003 | 75 | -0.144 | 0.157 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'none', 'smt': True} | 81 | 30.9 | -0.072 | 82 | -0.301 | 0.048 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'none', 'smt': False} | 68 | 36.8 | -0.073 | 79 | -0.148 | 0.065 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': True} | 85 | 57.6 | -0.073 | 90 | -0.225 | 0.065 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': True} | 81 | 58.0 | -0.075 | 82 | -0.196 | 0.1 |
| 2022 | {'kz': 'both', 'fvgmin': 0.3, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 60 | 31.7 | -0.076 | 69 | -0.09 | 0.177 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': True} | 85 | 57.6 | -0.079 | 90 | -0.261 | 0.044 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "ce", "target": "liq", "mgmt": "partial", "smt": false}, "dev": {"n": 164, "wr": 50.0, "exp": -0.201, "pf": 0.66, "total_r": -32.9, "max_dd_r": 36.6, "per_year": 41.2, "avg_win": 0.78, "avg_loss": -1.18}, "holdout": {"n": 163, "wr": 50.9, "exp": -0.131, "pf": 0.78, "total_r": -21.3, "max_dd_r": 36.7, "per_year": 42.2, "avg_win": 0.9, "avg_loss": -1.2}, "all": {"n": 327, "wr": 50.5, "exp": -0.166, "pf": 0.72, "total_r": -54.2, "max_dd_r": 56.8, "per_year": 41.6, "avg_win": 0.84, "avg_loss": -1.19}, "random_p": null, "pass": false}

## GBPUSD
setups {'2022': 573, 'silver_bullet': 5979}, configs 225, dev-positive 0/21
medians: {"2022": {"median_dev_exp": -0.159, "median_hold_exp": -0.2605, "median_wr": 32.7}, "silver_bullet": {"median_dev_exp": -0.602, "median_hold_exp": -0.759, "median_wr": 27.9}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 178 | 52.8 | -0.13 | 190 | 48.4 | -0.269 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 171 | 52.6 | -0.132 | 175 | 46.9 | -0.276 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 171 | 29.2 | -0.133 | 175 | 26.9 | -0.254 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 178 | 53.4 | -0.133 | 190 | 48.4 | -0.234 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 178 | 21.3 | -0.148 | 190 | 17.9 | -0.297 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 171 | 51.5 | -0.158 | 175 | 46.3 | -0.333 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 178 | 27.0 | -0.16 | 190 | 27.4 | -0.224 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'be', 'smt': False} | 171 | 21.6 | -0.168 | 175 | 15.4 | -0.369 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'none', 'smt': False} | 171 | 30.4 | -0.184 | 175 | 27.4 | -0.267 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': False} | 171 | 35.7 | -0.186 | 175 | 36.0 | -0.194 |

gross (before spread) median R/trade over all configs: -0.028

Smaller samples (dev n >= 60, NOT enough to pass, shown to see SMT / single-killzone variants):
| model | params | dev n | dev WR | dev exp | hold n | hold exp | gross |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': True} | 78 | 59.0 | -0.0 | 86 | -0.266 | 0.12 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'none', 'smt': False} | 61 | 36.1 | -0.01 | 60 | -0.344 | 0.037 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': True} | 83 | 57.8 | -0.016 | 90 | -0.243 | 0.101 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': True} | 78 | 32.1 | -0.021 | 86 | -0.231 | 0.128 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': True} | 83 | 31.3 | -0.04 | 90 | -0.229 | 0.097 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 61 | 57.4 | -0.046 | 60 | -0.366 | 0.007 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': True} | 83 | 56.6 | -0.047 | 90 | -0.281 | 0.066 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 61 | 31.1 | -0.057 | 60 | -0.329 | 0.02 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': False} | 61 | 39.3 | -0.069 | 60 | -0.267 | 0.045 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': True} | 78 | 56.4 | -0.073 | 86 | -0.315 | 0.059 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 63 | 55.6 | -0.08 | 67 | -0.324 | -0.014 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 61 | 57.4 | -0.082 | 60 | -0.458 | -0.057 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "ce", "target": "3R", "mgmt": "partial", "smt": false}, "dev": {"n": 178, "wr": 52.8, "exp": -0.13, "pf": 0.76, "total_r": -23.2, "max_dd_r": 30.2, "per_year": 44.7, "avg_win": 0.8, "avg_loss": -1.17}, "holdout": {"n": 190, "wr": 48.4, "exp": -0.269, "pf": 0.57, "total_r": -51.0, "max_dd_r": 54.7, "per_year": 49.7, "avg_win": 0.74, "avg_loss": -1.21}, "all": {"n": 368, "wr": 50.5, "exp": -0.202, "pf": 0.66, "total_r": -74.2, "max_dd_r": 78.2, "per_year": 47.0, "avg_win": 0.77, "avg_loss": -1.19}, "random_p": null, "pass": false}

## NSXUSD
setups {'2022': 526, 'silver_bullet': 5905}, configs 225, dev-positive 0/21
medians: {"2022": {"median_dev_exp": -0.14250000000000002, "median_hold_exp": -0.1615, "median_wr": 29.15}, "silver_bullet": {"median_dev_exp": -0.324, "median_hold_exp": -0.127, "median_wr": 27.7}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 158 | 52.5 | -0.098 | 152 | 46.1 | -0.165 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 158 | 52.5 | -0.1 | 152 | 46.1 | -0.109 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 169 | 51.5 | -0.12 | 165 | 46.1 | -0.132 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'be', 'smt': False} | 158 | 20.3 | -0.121 | 152 | 18.4 | -0.188 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 169 | 51.5 | -0.121 | 165 | 46.1 | -0.153 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 158 | 25.9 | -0.126 | 152 | 27.0 | -0.103 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 169 | 20.1 | -0.159 | 165 | 18.2 | -0.169 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 169 | 24.9 | -0.163 | 165 | 23.6 | -0.158 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': False} | 169 | 29.0 | -0.167 | 165 | 24.2 | -0.265 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': False} | 158 | 33.5 | -0.176 | 152 | 33.6 | -0.098 |

gross (before spread) median R/trade over all configs: 0.074

Smaller samples (dev n >= 60, NOT enough to pass, shown to see SMT / single-killzone variants):
| model | params | dev n | dev WR | dev exp | hold n | hold exp | gross |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'none', 'smt': False} | 68 | 30.9 | 0.33 | 66 | 0.043 | 0.291 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'be', 'smt': False} | 62 | 22.6 | 0.3 | 65 | -0.035 | 0.232 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'none', 'smt': True} | 72 | 27.8 | 0.288 | 59 | -0.583 | 0.038 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'none', 'smt': True} | 68 | 26.5 | 0.285 | 61 | -0.518 | 0.049 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'none', 'smt': False} | 62 | 27.4 | 0.252 | 65 | 0.068 | 0.261 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'be', 'smt': False} | 68 | 22.1 | 0.181 | 66 | -0.046 | 0.171 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'partial', 'smt': False} | 62 | 56.5 | 0.155 | 65 | -0.027 | 0.166 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'partial', 'smt': False} | 68 | 57.4 | 0.111 | 66 | -0.003 | 0.157 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'be', 'smt': False} | 75 | 25.3 | 0.108 | 81 | 0.027 | 0.158 |
| 2022 | {'kz': 'ny', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': False} | 82 | 35.4 | 0.105 | 89 | 0.036 | 0.159 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'partial', 'smt': True} | 68 | 63.2 | 0.099 | 61 | -0.232 | 0.087 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': True} | 77 | 62.3 | 0.08 | 70 | -0.261 | 0.05 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "edge", "target": "3R", "mgmt": "partial", "smt": false}, "dev": {"n": 158, "wr": 52.5, "exp": -0.098, "pf": 0.81, "total_r": -15.4, "max_dd_r": 28.2, "per_year": 40.2, "avg_win": 0.8, "avg_loss": -1.09}, "holdout": {"n": 152, "wr": 46.1, "exp": -0.165, "pf": 0.72, "total_r": -25.1, "max_dd_r": 31.4, "per_year": 40.0, "avg_win": 0.91, "avg_loss": -1.08}, "all": {"n": 310, "wr": 49.4, "exp": -0.131, "pf": 0.76, "total_r": -40.6, "max_dd_r": 57.2, "per_year": 39.9, "avg_win": 0.85, "avg_loss": -1.09}, "random_p": null, "pass": false}

PASSED: []