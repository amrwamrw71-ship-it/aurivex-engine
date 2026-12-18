# ICT round 2 (2022 model, Silver Bullet, SMT, BE/partials) on 1-minute data — 2026-12-18 16:00 UTC

DEV 2019-2022, HOLDOUT 2023+, spread on every trade, same-minute stop+target = stop first.

## XAUUSD
setups {'2022': 526, 'silver_bullet': 5930}, configs 225, dev-positive 0/21
medians: {"2022": {"median_dev_exp": -0.18, "median_hold_exp": -0.2485, "median_wr": 32.15}, "silver_bullet": {"median_dev_exp": -0.431, "median_hold_exp": -0.2, "median_wr": 28.2}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': False} | 160 | 39.4 | -0.122 | 137 | 37.2 | -0.105 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 160 | 30.6 | -0.157 | 137 | 25.5 | -0.199 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 160 | 48.8 | -0.162 | 137 | 46.7 | -0.195 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 170 | 23.5 | -0.162 | 145 | 18.6 | -0.338 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 170 | 48.8 | -0.174 | 145 | 43.4 | -0.291 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 170 | 49.4 | -0.178 | 145 | 44.1 | -0.247 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': False} | 170 | 31.2 | -0.182 | 145 | 26.9 | -0.296 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 170 | 27.6 | -0.188 | 145 | 25.5 | -0.25 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'none', 'smt': False} | 170 | 35.3 | -0.195 | 145 | 33.1 | -0.227 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 160 | 48.1 | -0.232 | 137 | 45.3 | -0.257 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "edge", "target": "2R", "mgmt": "none", "smt": false}, "dev": {"n": 160, "wr": 39.4, "exp": -0.122, "pf": 0.83, "total_r": -19.6, "max_dd_r": 20.9, "per_year": 40.5, "avg_win": 1.55, "avg_loss": -1.21}, "holdout": {"n": 137, "wr": 37.2, "exp": -0.105, "pf": 0.85, "total_r": -14.4, "max_dd_r": 26.4, "per_year": 36.8, "avg_win": 1.63, "avg_loss": -1.13}, "all": {"n": 297, "wr": 38.4, "exp": -0.114, "pf": 0.84, "total_r": -33.9, "max_dd_r": 39.0, "per_year": 38.4, "avg_win": 1.58, "avg_loss": -1.17}, "random_p": null, "pass": false}

## EURUSD
setups {'2022': 597, 'silver_bullet': 5992}, configs 225, dev-positive 0/27
medians: {"2022": {"median_dev_exp": -0.2585, "median_hold_exp": -0.16, "median_wr": 27.049999999999997}, "silver_bullet": {"median_dev_exp": -0.634, "median_hold_exp": -0.644, "median_wr": 24.8}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'partial', 'smt': False} | 154 | 51.3 | -0.175 | 151 | 48.3 | -0.165 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'partial', 'smt': False} | 164 | 50.6 | -0.182 | 163 | 52.1 | -0.138 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'be', 'smt': False} | 154 | 13.0 | -0.201 | 151 | 21.2 | -0.132 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'be', 'smt': False} | 164 | 14.6 | -0.205 | 163 | 21.5 | -0.135 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': 'liq', 'mgmt': 'none', 'smt': False} | 154 | 24.0 | -0.219 | 151 | 25.8 | -0.205 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': 'liq', 'mgmt': 'none', 'smt': False} | 164 | 25.6 | -0.226 | 163 | 28.2 | -0.125 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 191 | 49.7 | -0.236 | 196 | 53.1 | -0.137 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 191 | 49.2 | -0.249 | 196 | 51.5 | -0.163 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 178 | 48.9 | -0.255 | 180 | 50.6 | -0.131 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 178 | 49.4 | -0.262 | 180 | 51.1 | -0.157 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "edge", "target": "liq", "mgmt": "partial", "smt": false}, "dev": {"n": 154, "wr": 51.3, "exp": -0.175, "pf": 0.69, "total_r": -26.9, "max_dd_r": 32.5, "per_year": 38.7, "avg_win": 0.75, "avg_loss": -1.15}, "holdout": {"n": 151, "wr": 48.3, "exp": -0.165, "pf": 0.72, "total_r": -24.9, "max_dd_r": 31.3, "per_year": 39.1, "avg_win": 0.9, "avg_loss": -1.16}, "all": {"n": 305, "wr": 49.8, "exp": -0.17, "pf": 0.71, "total_r": -51.8, "max_dd_r": 56.9, "per_year": 38.8, "avg_win": 0.82, "avg_loss": -1.16}, "random_p": null, "pass": false}

## GBPUSD
setups {'2022': 573, 'silver_bullet': 5979}, configs 225, dev-positive 0/21
medians: {"2022": {"median_dev_exp": -0.145, "median_hold_exp": -0.2185, "median_wr": 33.0}, "silver_bullet": {"median_dev_exp": -0.502, "median_hold_exp": -0.668, "median_wr": 26.2}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 171 | 54.4 | -0.087 | 175 | 48.0 | -0.222 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 171 | 29.8 | -0.097 | 175 | 27.4 | -0.215 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 178 | 54.5 | -0.113 | 190 | 48.9 | -0.211 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 171 | 53.2 | -0.121 | 175 | 46.9 | -0.276 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 178 | 53.9 | -0.121 | 190 | 48.9 | -0.252 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'be', 'smt': False} | 171 | 21.6 | -0.142 | 175 | 16.0 | -0.323 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 178 | 27.0 | -0.148 | 190 | 27.9 | -0.203 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 178 | 20.8 | -0.153 | 190 | 17.9 | -0.286 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'none', 'smt': False} | 171 | 36.8 | -0.167 | 175 | 37.1 | -0.16 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'none', 'smt': False} | 171 | 31.0 | -0.181 | 175 | 28.0 | -0.244 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "edge", "target": "2R", "mgmt": "partial", "smt": false}, "dev": {"n": 171, "wr": 54.4, "exp": -0.087, "pf": 0.84, "total_r": -14.9, "max_dd_r": 29.4, "per_year": 42.9, "avg_win": 0.83, "avg_loss": -1.18}, "holdout": {"n": 175, "wr": 48.0, "exp": -0.222, "pf": 0.64, "total_r": -38.9, "max_dd_r": 43.4, "per_year": 45.8, "avg_win": 0.81, "avg_loss": -1.17}, "all": {"n": 346, "wr": 51.2, "exp": -0.155, "pf": 0.73, "total_r": -53.7, "max_dd_r": 56.3, "per_year": 44.2, "avg_win": 0.82, "avg_loss": -1.18}, "random_p": null, "pass": false}

## NSXUSD
setups {'2022': 526, 'silver_bullet': 5905}, configs 225, dev-positive 0/21
medians: {"2022": {"median_dev_exp": -0.1535, "median_hold_exp": -0.161, "median_wr": 29.75}, "silver_bullet": {"median_dev_exp": -0.245, "median_hold_exp": -0.074, "median_wr": 27.2}}

| model | params | dev n | dev WR | dev exp | hold n | hold WR | hold exp |
|---|---|---|---|---|---|---|---|
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 158 | 51.9 | -0.105 | 152 | 46.7 | -0.121 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 158 | 51.9 | -0.109 | 152 | 46.7 | -0.191 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'partial', 'smt': False} | 169 | 52.1 | -0.111 | 165 | 47.9 | -0.13 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'partial', 'smt': False} | 169 | 52.1 | -0.112 | 165 | 47.3 | -0.152 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '2R', 'mgmt': 'be', 'smt': False} | 158 | 24.1 | -0.148 | 152 | 25.7 | -0.132 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'be', 'smt': False} | 169 | 20.1 | -0.151 | 165 | 17.6 | -0.192 |
| silver_bullet | {'target': '2R', 'mgmt': 'partial', 'smt': False} | 2082 | 52.6 | -0.155 | 1973 | 61.2 | 0.039 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '2R', 'mgmt': 'be', 'smt': False} | 169 | 24.9 | -0.156 | 165 | 23.0 | -0.167 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'edge', 'target': '3R', 'mgmt': 'be', 'smt': False} | 158 | 18.4 | -0.157 | 152 | 17.1 | -0.239 |
| 2022 | {'kz': 'both', 'fvgmin': 0.0, 'entry': 'ce', 'target': '3R', 'mgmt': 'none', 'smt': False} | 169 | 29.6 | -0.166 | 165 | 24.2 | -0.263 |

best: {"model": "2022", "p": {"kz": "both", "fvgmin": 0.0, "entry": "edge", "target": "2R", "mgmt": "partial", "smt": false}, "dev": {"n": 158, "wr": 51.9, "exp": -0.105, "pf": 0.8, "total_r": -16.5, "max_dd_r": 24.9, "per_year": 40.2, "avg_win": 0.78, "avg_loss": -1.06}, "holdout": {"n": 152, "wr": 46.7, "exp": -0.121, "pf": 0.79, "total_r": -18.4, "max_dd_r": 26.8, "per_year": 40.0, "avg_win": 0.97, "avg_loss": -1.08}, "all": {"n": 310, "wr": 49.4, "exp": -0.113, "pf": 0.79, "total_r": -34.9, "max_dd_r": 47.9, "per_year": 39.9, "avg_win": 0.87, "avg_loss": -1.07}, "random_p": null, "pass": false}

PASSED: []