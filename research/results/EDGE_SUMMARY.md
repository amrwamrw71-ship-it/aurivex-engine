# Edge study (from scratch) — 2026-12-17 13:25 UTC

Holdout from 2023-01-01. R per trade after spread + swap. Same-bar stop+target = loss. Configs tested: 368.

| market | family | chosen | dev n | dev WR | dev exp | hold n | hold WR | hold exp | PF all | grid+ | rand p | pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gold | donchian | {'n': 50, 'k': 3.0} | 54 | 42.6 | 0.144 | 19 | 47.4 | 1.01 | 1.86 | 2/6 | - | no |
| gold | pullback | {'th': 20, 'sk': 2.0} | 209 | 57.9 | -0.052 | 77 | 67.5 | 0.06 | 0.91 | 0/6 | - | no |
| gold | nr7 | {'rr': 3.0, 'trend': True} | 177 | 34.5 | 0.121 | 61 | 44.3 | 0.337 | 1.28 | 3/6 | 0.023333333333333334 | YES |
| gold | session | {'trend': False} | 1504 | 49.9 | 0.011 | 388 | 61.3 | 0.254 | 1.27 | 1/2 | - | no |
| gold | tom | {'enter': -1} | 131 | 48.1 | 0.017 | 47 | 59.6 | 0.108 | 1.25 | 1/3 | - | no |
| silver | donchian | {'n': 100, 'k': 3.0} | 36 | 38.9 | -0.034 | 15 | 46.7 | 0.699 | 1.37 | 0/6 | - | no |
| silver | pullback | {'th': 20, 'sk': 4.0} | 187 | 61.0 | -0.064 | 73 | 63.0 | -0.031 | 0.63 | 0/6 | - | no |
| silver | nr7 | {'rr': 1.0, 'trend': False} | 323 | 52.0 | -0.103 | 116 | 50.0 | -0.077 | 0.82 | 0/6 | - | no |
| silver | session | {'trend': True} | 997 | 14.9 | -0.242 | 177 | 39.5 | -0.091 | 0.13 | 0/2 | - | no |
| silver | tom | {'enter': -1} | 131 | 45.0 | -0.034 | 47 | 55.3 | 0.031 | 0.91 | 0/3 | - | no |
| oil | donchian | {'n': 50, 'k': 5.0} | 45 | 35.6 | 0.439 | 6 | 16.7 | -0.568 | 1.49 | 5/6 | - | no |
| oil | pullback | {'th': 5, 'sk': 2.0} | 61 | 70.5 | 0.087 | 10 | 90.0 | 0.3 | 1.81 | 4/6 | - | no |
| oil | nr7 | {'rr': 1.0, 'trend': True} | 194 | 62.9 | 0.206 | 18 | 61.1 | 0.186 | 1.52 | 5/6 | 0.0 | YES |
| oil | session | {'trend': False} | 0 | - | - | 0 | - | - | - | 0/2 | - | no |
| oil | tom | {'enter': -1} | 131 | 47.3 | -0.041 | 17 | 52.9 | -0.124 | 0.78 | 0/3 | - | no |
| EURUSD | donchian | {'n': 100, 'k': 5.0} | 35 | 20.0 | 0.06 | 12 | 33.3 | -0.509 | 0.89 | 2/6 | - | no |
| EURUSD | pullback | {'th': 5, 'sk': 2.0} | 52 | 65.4 | 0.03 | 22 | 68.2 | -0.134 | 0.91 | 3/6 | - | no |
| EURUSD | nr7 | {'rr': 1.0, 'trend': True} | 188 | 51.6 | -0.008 | 66 | 53.0 | -0.006 | 0.99 | 0/6 | - | no |
| EURUSD | session | {'trend': False} | 2790 | 49.5 | 0.001 | 910 | 54.5 | 0.042 | 1.08 | 1/2 | - | no |
| EURUSD | tom | {'enter': -2} | 131 | 46.6 | 0.003 | 47 | 51.1 | -0.033 | 0.97 | 1/3 | - | no |
| GBPUSD | donchian | {'n': 100, 'k': 3.0} | 44 | 36.4 | 0.074 | 15 | 13.3 | -0.628 | 0.82 | 1/6 | - | no |
| GBPUSD | pullback | {'th': 5, 'sk': 4.0} | 60 | 63.3 | 0.04 | 20 | 60.0 | 0.021 | 1.4 | 1/6 | - | no |
| GBPUSD | nr7 | {'rr': 1.0, 'trend': True} | 169 | 55.0 | 0.057 | 65 | 36.9 | -0.306 | 0.91 | 4/6 | - | no |
| GBPUSD | session | {'trend': False} | 2790 | 51.4 | 0.014 | 910 | 53.0 | 0.048 | 1.18 | 2/2 | - | no |
| GBPUSD | tom | {'enter': -2} | 131 | 44.3 | -0.022 | 47 | 51.1 | -0.035 | 0.86 | 0/3 | - | no |
| USDJPY | donchian | {'n': 50, 'k': 5.0} | 45 | 44.4 | 0.464 | 19 | 15.8 | -0.594 | 1.24 | 4/6 | - | no |
| USDJPY | pullback | {'th': 5, 'sk': 2.0} | 71 | 66.2 | 0.075 | 20 | 65.0 | -0.033 | 1.23 | 6/6 | - | no |
| USDJPY | nr7 | {'rr': 3.0, 'trend': True} | 184 | 34.8 | 0.06 | 58 | 43.1 | 0.343 | 1.2 | 3/6 | 0.043333333333333335 | YES |
| USDJPY | session | {'trend': True} | 1340 | 48.1 | -0.01 | 537 | 34.3 | -0.116 | 0.83 | 0/2 | - | no |
| USDJPY | tom | {'enter': -3} | 131 | 55.7 | 0.047 | 47 | 46.8 | -0.105 | 1.03 | 3/3 | - | no |
| AUDUSD | donchian | {'n': 50, 'k': 3.0} | 57 | 40.4 | 0.052 | 23 | 26.1 | -0.371 | 0.87 | 2/6 | - | no |
| AUDUSD | pullback | {'th': 10, 'sk': 2.0} | 124 | 65.3 | 0.081 | 44 | 63.6 | -0.047 | 1.26 | 4/6 | - | no |
| AUDUSD | nr7 | {'rr': 2.0, 'trend': True} | 180 | 36.7 | -0.009 | 62 | 32.3 | -0.182 | 0.92 | 0/6 | - | no |
| AUDUSD | session | {'trend': False} | 0 | - | - | 0 | - | - | - | 0/2 | - | no |
| AUDUSD | tom | {'enter': -1} | 131 | 48.9 | -0.018 | 47 | 61.7 | -0.002 | 0.92 | 0/3 | - | no |
| GBPJPY | donchian | {'n': 50, 'k': 5.0} | 39 | 35.9 | 0.356 | 18 | 27.8 | -0.363 | 1.2 | 4/6 | - | no |
| GBPJPY | pullback | {'th': 5, 'sk': 2.0} | 71 | 59.2 | 0.063 | 24 | 62.5 | -0.109 | 1.07 | 2/6 | - | no |
| GBPJPY | nr7 | {'rr': 1.0, 'trend': True} | 205 | 55.6 | 0.061 | 68 | 47.1 | -0.142 | 1.02 | 5/6 | - | no |
| GBPJPY | session | {'trend': False} | 2790 | 53.0 | 0.037 | 908 | 57.8 | 0.099 | 1.3 | 2/2 | - | no |
| GBPJPY | tom | {'enter': -3} | 131 | 55.0 | 0.023 | 47 | 42.6 | -0.099 | 0.96 | 3/3 | - | no |
| NAS100 | donchian | {'n': 50, 'k': 3.0} | 59 | 35.6 | 0.02 | 23 | 39.1 | 0.18 | 1.13 | 1/6 | - | no |
| NAS100 | pullback | {'th': 5, 'sk': 2.0} | 73 | 68.5 | 0.119 | 29 | 69.0 | 0.143 | 1.57 | 6/6 | 0.0 | YES |
| NAS100 | nr7 | {'rr': 3.0, 'trend': True} | 190 | 36.3 | 0.113 | 62 | 35.5 | 0.02 | 1.13 | 6/6 | - | no |
| NAS100 | session | {'trend': False} | 2765 | 45.3 | -0.025 | 996 | 50.8 | -0.007 | 0.91 | 0/2 | - | no |
| NAS100 | tom | {'enter': -3} | 131 | 58.0 | 0.038 | 47 | 63.8 | 0.053 | 1.22 | 3/3 | - | no |
| US500 | donchian | {'n': 100, 'k': 5.0} | 36 | 25.0 | 0.021 | 14 | 50.0 | 0.402 | 1.19 | 1/6 | - | no |
| US500 | pullback | {'th': 5, 'sk': 2.0} | 61 | 73.8 | 0.172 | 29 | 82.8 | 0.331 | 2.39 | 6/6 | 0.0 | YES |
| US500 | nr7 | {'rr': 2.0, 'trend': False} | 309 | 38.5 | 0.01 | 103 | 32.0 | -0.158 | 0.95 | 1/6 | - | no |
| US500 | session | {'trend': False} | 2765 | 45.4 | -0.018 | 997 | 49.5 | -0.028 | 0.91 | 0/2 | - | no |
| US500 | tom | {'enter': -3} | 131 | 54.2 | 0.041 | 47 | 61.7 | 0.02 | 1.19 | 3/3 | - | no |
| GER40 | donchian | {'n': 50, 'k': 3.0} | 50 | 38.0 | 0.012 | 28 | 28.6 | 3.707 | 3.56 | 1/6 | - | no |
| GER40 | pullback | {'th': 5, 'sk': 2.0} | 71 | 70.4 | 0.102 | 23 | 65.2 | 0.09 | 1.45 | 4/6 | 0.0 | YES |
| GER40 | nr7 | {'rr': 2.0, 'trend': False} | 298 | 37.9 | 0.063 | 114 | 38.6 | 0.008 | 1.07 | 2/6 | - | no |
| GER40 | session | {'trend': False} | 379 | 45.1 | -0.019 | 760 | 50.7 | -0.006 | 0.96 | 0/2 | - | no |
| GER40 | tom | {'enter': -1} | 131 | 55.0 | -0.001 | 47 | 51.1 | 1.983 | 3.67 | 0/3 | - | no |
| BTCUSDT | donchian | {'n': 20, 'k': 5.0} | 41 | 31.7 | 0.504 | 40 | 20.0 | -0.122 | 1.26 | 5/6 | - | no |
| BTCUSDT | pullback | {'th': 20, 'sk': 2.0} | 141 | 68.8 | 0.037 | 125 | 62.4 | -0.034 | 1.02 | 4/6 | - | no |
| BTCUSDT | nr7 | {'rr': 2.0, 'trend': True} | 122 | 44.3 | 0.229 | 101 | 37.6 | 0.036 | 1.23 | 6/6 | - | no |
| BTCUSDT | session | {'trend': False} | 1765 | 46.2 | -0.029 | 1430 | 39.9 | -0.071 | 0.76 | 0/2 | - | no |
| BTCUSDT | tom | {'enter': -3} | 59 | 59.3 | 0.154 | 47 | 44.7 | -0.034 | 1.5 | 3/3 | - | no |
| ETHUSDT | donchian | {'n': 50, 'k': 3.0} | 35 | 48.6 | 0.645 | 32 | 50.0 | 0.082 | 1.84 | 4/6 | 0.15 | no |
| ETHUSDT | pullback | {'th': 10, 'sk': 2.0} | 71 | 62.0 | -0.001 | 77 | 62.3 | -0.04 | 0.92 | 0/6 | - | no |
| ETHUSDT | nr7 | {'rr': 3.0, 'trend': True} | 122 | 46.7 | 0.513 | 97 | 24.7 | -0.222 | 1.3 | 6/6 | - | no |
| ETHUSDT | session | {'trend': False} | 1765 | 48.5 | -0.014 | 1430 | 43.1 | -0.036 | 0.87 | 0/2 | - | no |
| ETHUSDT | tom | {'enter': -3} | 59 | 64.4 | 0.249 | 47 | 38.3 | -0.102 | 1.64 | 3/3 | - | no |
| SOLUSDT | donchian | {'n': 20, 'k': 5.0} | 19 | 42.1 | 1.077 | 39 | 30.8 | 0.129 | 1.73 | 0/6 | - | no |
| SOLUSDT | pullback | {'th': 10, 'sk': 2.0} | 31 | 64.5 | 0.044 | 73 | 57.5 | -0.038 | 0.94 | 3/6 | - | no |
| SOLUSDT | nr7 | {'rr': 3.0, 'trend': True} | 51 | 45.1 | 0.255 | 98 | 34.7 | 0.02 | 1.17 | 5/6 | - | no |
| SOLUSDT | session | {'trend': True} | 358 | 53.1 | 0.033 | 750 | 44.7 | -0.053 | 0.88 | 2/2 | - | no |
| SOLUSDT | tom | {'enter': -3} | 28 | 67.9 | 0.338 | 47 | 34.0 | -0.055 | 1.5 | 0/3 | - | no |
| XRPUSDT | donchian | {'n': 50, 'k': 3.0} | 33 | 42.4 | 0.174 | 27 | 33.3 | 0.249 | 1.39 | 3/6 | 0.11666666666666667 | no |
| XRPUSDT | pullback | {'th': 20, 'sk': 4.0} | 114 | 61.4 | -0.047 | 119 | 66.4 | -0.027 | 0.73 | 0/6 | - | no |
| XRPUSDT | nr7 | {'rr': 1.0, 'trend': True} | 117 | 51.3 | -0.014 | 99 | 44.4 | -0.142 | 0.86 | 0/6 | - | no |
| XRPUSDT | session | {'trend': False} | 1643 | 50.4 | 0.004 | 1430 | 43.3 | -0.091 | 0.88 | 1/2 | - | no |
| XRPUSDT | tom | {'enter': -2} | 55 | 52.7 | 0.078 | 47 | 42.6 | -0.024 | 1.22 | 3/3 | - | no |
| DOGEUSDT | donchian | {'n': 50, 'k': 5.0} | 30 | 30.0 | 0.528 | 29 | 20.7 | -0.181 | 1.26 | 4/6 | - | no |
| DOGEUSDT | pullback | {'th': 5, 'sk': 2.0} | 36 | 66.7 | 0.336 | 34 | 50.0 | -0.208 | 1.24 | 6/6 | - | no |
| DOGEUSDT | nr7 | {'rr': 3.0, 'trend': True} | 86 | 38.4 | 0.109 | 103 | 32.0 | -0.129 | 0.97 | 5/6 | - | no |
| DOGEUSDT | session | {'trend': False} | 1216 | 47.3 | -0.038 | 1430 | 44.8 | -0.049 | 0.78 | 0/2 | - | no |
| DOGEUSDT | tom | {'enter': -3} | 41 | 51.2 | 0.154 | 47 | 34.0 | -0.013 | 1.33 | 3/3 | - | no |

## Session windows found on DEV

- XAUUSD: {'start': 18, 'len': 3, 'd': 1, 't': 5.638224012886958, 'days': 2836}
- XAGUSD: {'start': 17, 'len': 1, 'd': -1, 't': -9.853557162654077, 'days': 1984}
- WTIUSD: None
- EURUSD: {'start': 18, 'len': 2, 'd': 1, 't': 6.810519802920767, 'days': 2850}
- GBPUSD: {'start': 18, 'len': 2, 'd': 1, 't': 8.690569034910295, 'days': 2850}
- USDJPY: {'start': 17, 'len': 3, 'd': 1, 't': 6.238788068987882, 'days': 3210}
- AUDUSD: {'start': 16, 'len': 2, 'd': -1, 't': -9.347695482305149, 'days': 3216}
- GBPJPY: {'start': 18, 'len': 2, 'd': 1, 't': 11.588293525214459, 'days': 2850}
- NSXUSD: {'start': 0, 'len': 4, 'd': 1, 't': 4.668530386764246, 'days': 2826}
- SPXUSD: {'start': 0, 'len': 4, 'd': 1, 't': 4.759130968273237, 'days': 2827}
- GRXEUR: {'start': 0, 'len': 3, 'd': 1, 't': 3.007900082826812, 'days': 1202}
- BTCUSDT: {'start': 17, 'len': 1, 'd': 1, 't': 3.8598196023889524, 'days': 1825}
- ETHUSDT: {'start': 17, 'len': 1, 'd': 1, 't': 3.4751099020016625, 'days': 1825}
- SOLUSDT: {'start': 1, 'len': 1, 'd': 1, 't': 3.1457667522144654, 'days': 869}
- XRPUSDT: {'start': 14, 'len': 4, 'd': 1, 't': 3.7351482548206603, 'days': 1703}
- DOGEUSDT: {'start': 17, 'len': 1, 'd': 1, 't': 4.111949951730262, 'days': 1276}

## Passed

[
 {
  "market": "XAUUSD",
  "family": "nr7",
  "params": {
   "rr": 3.0,
   "trend": true
  },
  "holdout": {
   "n": 61,
   "wr": 44.3,
   "exp": 0.337,
   "pf": 1.62,
   "total_r": 20.6,
   "max_dd_r": 5.7,
   "per_year": 16.5,
   "avg_win": 2.0,
   "avg_loss": -0.98
  },
  "random_p": 0.023333333333333334
 },
 {
  "market": "WTIUSD",
  "family": "nr7",
  "params": {
   "rr": 1.0,
   "trend": true
  },
  "holdout": {
   "n": 18,
   "wr": 61.1,
   "exp": 0.186,
   "pf": 1.46,
   "total_r": 3.4,
   "max_dd_r": 2.1,
   "per_year": 4.8,
   "avg_win": 0.96,
   "avg_loss": -1.03
  },
  "random_p": 0.0
 },
 {
  "market": "USDJPY",
  "family": "nr7",
  "params": {
   "rr": 3.0,
   "trend": true
  },
  "holdout": {
   "n": 58,
   "wr": 43.1,
   "exp": 0.343,
   "pf": 1.59,
   "total_r": 19.9,
   "max_dd_r": 7.5,
   "per_year": 15.1,
   "avg_win": 2.14,
   "avg_loss": -1.02
  },
  "random_p": 0.043333333333333335
 },
 {
  "market": "NSXUSD",
  "family": "pullback",
  "params": {
   "th": 5,
   "sk": 2.0
  },
  "holdout": {
   "n": 29,
   "wr": 69.0,
   "exp": 0.143,
   "pf": 2.1,
   "total_r": 4.1,
   "max_dd_r": 2.0,
   "per_year": 7.7,
   "avg_win": 0.4,
   "avg_loss": -0.42
  },
  "random_p": 0.0
 },
 {
  "market": "SPXUSD",
  "family": "pullback",
  "params": {
   "th": 5,
   "sk": 2.0
  },
  "holdout": {
   "n": 29,
   "wr": 82.8,
   "exp": 0.331,
   "pf": 4.82,
   "total_r": 9.6,
   "max_dd_r": 1.0,
   "per_year": 7.9,
   "avg_win": 0.5,
   "avg_loss": -0.5
  },
  "random_p": 0.0
 },
 {
  "market": "GRXEUR",
  "family": "pullback",
  "params": {
   "th": 5,
   "sk": 2.0
  },
  "holdout": {
   "n": 23,
   "wr": 65.2,
   "exp": 0.09,
   "pf": 1.36,
   "total_r": 2.1,
   "max_dd_r": 2.5,
   "per_year": 6.5,
   "avg_win": 0.52,
   "avg_loss": -0.73
  },
  "random_p": 0.0
 }
]

## Portfolio of passed (holdout)

{
 "n": 218,
 "wr": 56.0,
 "exp": 0.274,
 "pf": 1.69,
 "total_r": 59.6,
 "max_dd_r": 8.3,
 "per_year": 56.8,
 "avg_win": 1.2,
 "avg_loss": -0.9,
 "months": 47,
 "green_months_pct": 63.8,
 "worst_month_r": -3.9,
 "best_month_r": 8.2,
 "by_year": {
  "2023": 20.8,
  "2024": 17.0,
  "2025": 17.9,
  "2026": 4.0
 }
}