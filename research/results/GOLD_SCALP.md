# Gold scalp search — 2026-12-18 10:52 UTC

Gold 5m 2015-01-01 23:00:00+00:00 -> 2026-11-13 21:55:00+00:00. Holdout 2023+. Spread max(0.30, 0.01%).

| family | chosen | dev n | dev WR | dev exp | hold n | hold WR | hold exp | PF all | grid+ | rand p | pass |
|---|---|---|---|---|---|---|---|---|---|---|---|
| london_asia | {'stop': 'far', 'rr': 2.0, 'trend': True} | 817 | 44.6 | 0.012 | 383 | 49.1 | 0.077 | 1.08 | 1/12 | None | no |
| comex_open | {'stop': 'far', 'rr': 2.0, 'trend': True} | 937 | 38.8 | -0.08 | 420 | 41.2 | 0.047 | 0.93 | 0/12 | None | no |
| intra_mom | {'q': 0.5, 'sk': 1.0} | 606 | 37.0 | 0.006 | 297 | 40.4 | 0.021 | 1.02 | 1/4 | None | no |
| hour_drift | {'sk': 0.5} | 2061 | 49.3 | 0.002 | 945 | 55.8 | 0.035 | 1.11 | 1/2 | None | no |
| trend_dip15 | {'th': 20, 'rr': 1.5} | 5255 | 45.6 | -0.048 | 2387 | 45.6 | -0.044 | 0.9 | 0/4 | None | no |

hour window (dev): {'start': 19, 'len': 2, 'd': 1, 't': 5.6}

## meta_ml
```
{
 "candidates": 102224,
 "base_wr": 43.3,
 "base_exp": -0.064,
 "thresholds": {
  "0.5": {
   "th": 0.43,
   "valid": {
    "n": 1843,
    "wr": 42.5,
    "exp": -0.062,
    "pf": 0.89,
    "total_r": -114.2,
    "max_dd_r": 147.3,
    "per_year": 928.5,
    "avg_win": 1.19,
    "avg_loss": -0.99
   },
   "holdout": {
    "n": 3234,
    "wr": 43.1,
    "exp": -0.04,
    "pf": 0.93,
    "total_r": -130.5,
    "max_dd_r": 167.1,
    "per_year": 837.7,
    "avg_win": 1.16,
    "avg_loss": -0.95
   }
  },
  "0.6": {
   "th": 0.445,
   "valid": {
    "n": 1609,
    "wr": 42.6,
    "exp": -0.061,
    "pf": 0.89,
    "total_r": -97.7,
    "max_dd_r": 129.7,
    "per_year": 810.6,
    "avg_win": 1.19,
    "avg_loss": -0.99
   },
   "holdout": {
    "n": 2859,
    "wr": 43.5,
    "exp": -0.04,
    "pf": 0.93,
    "total_r": -114.0,
    "max_dd_r": 144.5,
    "per_year": 740.6,
    "avg_win": 1.15,
    "avg_loss": -0.96
   }
  },
  "0.7": {
   "th": 0.462,
   "valid": {
    "n": 1313,
    "wr": 43.4,
    "exp": -0.047,
    "pf": 0.92,
    "total_r": -61.8,
    "max_dd_r": 108.0,
    "per_year": 661.5,
    "avg_win": 1.19,
    "avg_loss": -0.99
   },
   "holdout": {
    "n": 2430,
    "wr": 44.2,
    "exp": -0.028,
    "pf": 0.95,
    "total_r": -68.5,
    "max_dd_r": 115.7,
    "per_year": 629.5,
    "avg_win": 1.14,
    "avg_loss": -0.95
   }
  },
  "0.8": {
   "th": 0.484,
   "valid": {
    "n": 987,
    "wr": 44.9,
    "exp": -0.026,
    "pf": 0.95,
    "total_r": -25.4,
    "max_dd_r": 74.2,
    "per_year": 497.2,
    "avg_win": 1.16,
    "avg_loss": -0.99
   },
   "holdout": {
    "n": 1888,
    "wr": 44.3,
    "exp": -0.031,
    "pf": 0.94,
    "total_r": -59.2,
    "max_dd_r": 94.8,
    "per_year": 489.1,
    "avg_win": 1.13,
    "avg_loss": -0.95
   }
  },
  "0.9": {
   "th": 0.517,
   "valid": {
    "n": 562,
    "wr": 41.6,
    "exp": -0.092,
    "pf": 0.84,
    "total_r": -51.7,
    "max_dd_r": 72.9,
    "per_year": 283.1,
    "avg_win": 1.18,
    "avg_loss": -1.0
   },
   "holdout": {
    "n": 1204,
    "wr": 43.8,
    "exp": -0.038,
    "pf": 0.93,
    "total_r": -45.8,
    "max_dd_r": 83.4,
    "per_year": 311.9,
    "avg_win": 1.13,
    "avg_loss": -0.94
   }
  },
  "0.95": {
   "th": 0.547,
   "valid": {
    "n": 305,
    "wr": 41.0,
    "exp": -0.119,
    "pf": 0.8,
    "total_r": -36.2,
    "max_dd_r": 52.3,
    "per_year": 153.7,
    "avg_win": 1.13,
    "avg_loss": -0.99
   },
   "holdout": {
    "n": 715,
    "wr": 44.6,
    "exp": -0.015,
    "pf": 0.97,
    "total_r": -10.7,
    "max_dd_r": 38.9,
    "per_year": 185.2,
    "avg_win": 1.12,
    "avg_loss": -0.93
   }
  }
 },
 "chosen_q": 0.8,
 "pass": false
}
```

passed: []
portfolio holdout: None