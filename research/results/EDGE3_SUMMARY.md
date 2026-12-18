# Round 3: documented edges (daily) — 2026-12-18 20:49 UTC

DEV < 2023, HOLDOUT 2023+, net of spread + swap, vol-targeted 10%/yr per market.

| market | family | best | dev Sharpe | hold Sharpe | hold ret%/yr | hold maxDD% | grid dev+ | p | PASS |
|---|---|---|---|---|---|---|---|---|---|
| XAUUSD | tsmom | {'L': 60, 'long_only': True} | 0.04 | 1.16 | 12.0 | 11.0 | 1/8 | None | False |
| XAUUSD | trend | {'n': 100, 'long_only': True} | 0.01 | 1.23 | 12.6 | 11.4 | 1/8 | None | False |
| XAUUSD | breakout | {'N': 20, 'long_only': True} | 0.22 | 0.63 | 5.5 | 9.2 | 1/8 | None | False |
| XAGUSD | tsmom | {'L': 60, 'long_only': False} | -0.06 | -0.4 | -4.5 | 35.1 | 0/8 | None | False |
| XAGUSD | trend | {'n': 50, 'long_only': False} | -0.05 | 0.14 | 1.5 | 23.1 | 0/8 | None | False |
| XAGUSD | breakout | {'N': 100, 'long_only': True} | 0.05 | 0.6 | 5.7 | 14.9 | 1/8 | None | False |
| WTIUSD | tsmom | {'L': 20, 'long_only': False} | 0.36 | -0.81 | -8.9 | 16.4 | 5/8 | None | False |
| WTIUSD | trend | {'n': 20, 'long_only': False} | 0.18 | -0.42 | -4.5 | 8.4 | 3/8 | None | False |
| WTIUSD | breakout | {'N': 250, 'long_only': False} | 0.41 | -1.03 | -6.5 | 9.6 | 6/8 | None | False |
| EURUSD | tsmom | {'L': 120, 'long_only': False} | 0.19 | -0.36 | -3.9 | 29.9 | 1/8 | None | False |
| EURUSD | trend | {'n': 200, 'long_only': False} | 0.28 | -0.59 | -6.1 | 34.6 | 1/8 | None | False |
| EURUSD | breakout | {'N': 55, 'long_only': False} | 0.0 | -0.73 | -6.4 | 29.4 | 0/8 | None | False |
| GBPUSD | tsmom | {'L': 60, 'long_only': False} | 0.29 | -0.77 | -7.8 | 34.8 | 1/8 | None | False |
| GBPUSD | trend | {'n': 100, 'long_only': False} | 0.24 | -0.91 | -9.1 | 35.5 | 1/8 | None | False |
| GBPUSD | breakout | {'N': 100, 'long_only': False} | 0.17 | -1.11 | -8.9 | 33.1 | 2/8 | None | False |
| USDJPY | tsmom | {'L': 60, 'long_only': True} | 0.72 | 0.01 | 0.1 | 12.1 | 7/8 | None | False |
| USDJPY | trend | {'n': 100, 'long_only': True} | 0.63 | 0.07 | 0.5 | 11.8 | 6/8 | None | False |
| USDJPY | breakout | {'N': 100, 'long_only': True} | 0.88 | -0.47 | -3.6 | 21.5 | 7/8 | None | False |
| AUDUSD | tsmom | {'L': 250, 'long_only': False} | 0.06 | -0.36 | -3.8 | 23.4 | 1/8 | None | False |
| AUDUSD | trend | {'n': 200, 'long_only': False} | 0.17 | -0.78 | -8.1 | 39.8 | 1/8 | None | False |
| AUDUSD | breakout | {'N': 20, 'long_only': False} | 0.12 | -0.87 | -7.5 | 31.9 | 1/8 | None | False |
| GBPJPY | tsmom | {'L': 250, 'long_only': False} | 0.35 | 0.06 | 0.6 | 22.9 | 6/8 | None | False |
| GBPJPY | trend | {'n': 20, 'long_only': True} | 0.32 | -0.15 | -1.1 | 14.8 | 5/8 | None | False |
| GBPJPY | breakout | {'N': 20, 'long_only': True} | 0.35 | 0.11 | 0.8 | 14.8 | 7/8 | None | False |
| NSXUSD | tsmom | {'L': 120, 'long_only': True} | 0.55 | 0.67 | 6.6 | 10.1 | 7/8 | 0.5533333333333333 | False |
| NSXUSD | trend | {'n': 200, 'long_only': True} | 0.55 | 0.77 | 7.8 | 9.9 | 5/8 | 0.4266666666666667 | False |
| NSXUSD | breakout | {'N': 250, 'long_only': True} | 0.56 | 0.35 | 3.5 | 11.1 | 6/8 | None | False |
| NSXUSD | ibs | {'x': 0.3, 'sma200': False} | 0.45 | 0.9 | 5.5 | 6.3 | 6/6 | None | False |
| SPXUSD | tsmom | {'L': 120, 'long_only': True} | 0.37 | 0.44 | 4.5 | 11.4 | 6/8 | None | False |
| SPXUSD | trend | {'n': 200, 'long_only': True} | 0.24 | 0.51 | 5.1 | 10.2 | 2/8 | None | False |
| SPXUSD | breakout | {'N': 250, 'long_only': True} | 0.33 | 0.29 | 2.9 | 12.5 | 6/8 | None | False |
| SPXUSD | ibs | {'x': 0.2, 'sma200': False} | 0.48 | 0.77 | 3.5 | 5.3 | 6/6 | None | False |
| GRXEUR | tsmom | {'L': 120, 'long_only': True} | 0.1 | 0.53 | 58.3 | 15.4 | 1/8 | None | False |
| GRXEUR | trend | {'n': 200, 'long_only': True} | 0.12 | 0.52 | 54.7 | 17.1 | 2/8 | None | False |
| GRXEUR | breakout | {'N': 100, 'long_only': True} | 0.16 | 0.05 | 0.5 | 18.6 | 1/8 | None | False |
| GRXEUR | ibs | {'x': 0.1, 'sma200': True} | -0.08 | -1.04 | -3.5 | 13.9 | 0/6 | None | False |
| BTCUSDT | tsmom | {'L': 60, 'long_only': True} | 0.97 | 0.74 | 6.3 | 11.9 | 8/8 | 0.006666666666666667 | True |
| BTCUSDT | trend | {'n': 100, 'long_only': True} | 1.06 | 0.64 | 5.5 | 9.7 | 8/8 | 0.013333333333333334 | True |
| BTCUSDT | breakout | {'N': 20, 'long_only': True} | 1.05 | 0.5 | 3.8 | 14.5 | 8/8 | 0.01 | True |
| ETHUSDT | tsmom | {'L': 120, 'long_only': True} | 0.89 | 0.16 | 1.3 | 13.4 | 8/8 | None | False |
| ETHUSDT | trend | {'n': 20, 'long_only': True} | 1.13 | 0.32 | 2.4 | 9.3 | 8/8 | None | False |
| ETHUSDT | breakout | {'N': 20, 'long_only': True} | 1.03 | -0.11 | -0.8 | 13.8 | 8/8 | None | False |
| SOLUSDT | tsmom | {'L': 120, 'long_only': True} | 1.66 | 0.86 | 7.2 | 9.5 | 8/8 | 0.03 | True |
| SOLUSDT | trend | {'n': 200, 'long_only': False} | 1.69 | 0.02 | 0.2 | 19.3 | 8/8 | None | False |
| SOLUSDT | breakout | {'N': 100, 'long_only': True} | 1.97 | 0.55 | 4.3 | 10.5 | 8/8 | 0.09666666666666666 | False |
| XRPUSDT | tsmom | {'L': 250, 'long_only': True} | 0.84 | 0.34 | 2.9 | 11.6 | 6/8 | None | False |
| XRPUSDT | trend | {'n': 20, 'long_only': True} | 1.04 | 0.33 | 2.8 | 15.2 | 6/8 | None | False |
| XRPUSDT | breakout | {'N': 250, 'long_only': True} | 0.53 | 0.22 | 1.8 | 16.3 | 5/8 | None | False |
| DOGEUSDT | tsmom | {'L': 250, 'long_only': True} | 1.25 | 0.49 | 4.0 | 9.8 | 8/8 | 0.02666666666666667 | True |
| DOGEUSDT | trend | {'n': 50, 'long_only': True} | 1.42 | 0.69 | 5.9 | 13.0 | 8/8 | 0.0 | True |
| DOGEUSDT | breakout | {'N': 55, 'long_only': True} | 0.98 | 0.26 | 2.0 | 13.2 | 8/8 | None | False |
| USDCAD | tsmom | {'L': 20, 'long_only': True} | 0.17 | -0.36 | -2.7 | 18.6 | 4/8 | None | False |
| USDCAD | trend | {'n': 50, 'long_only': True} | 0.15 | -0.07 | -0.5 | 12.0 | 4/8 | None | False |
| USDCAD | breakout | {'N': 20, 'long_only': True} | 0.16 | -0.12 | -0.8 | 17.1 | 4/8 | None | False |
| USDCHF | tsmom | {'L': 60, 'long_only': True} | -0.38 | -0.64 | -4.0 | 22.6 | 0/8 | None | False |
| USDCHF | trend | {'n': 20, 'long_only': True} | -0.48 | -0.77 | -5.4 | 23.9 | 0/8 | None | False |
| USDCHF | breakout | {'N': 250, 'long_only': True} | -0.35 | 0.26 | 0.9 | 4.7 | 0/8 | None | False |
| NZDUSD | tsmom | {'L': 60, 'long_only': False} | -0.1 | -1.29 | -13.2 | 45.1 | 0/8 | None | False |
| NZDUSD | trend | {'n': 200, 'long_only': False} | -0.09 | -1.26 | -12.8 | 45.9 | 0/8 | None | False |
| NZDUSD | breakout | {'N': 55, 'long_only': False} | -0.08 | -1.43 | -12.1 | 42.2 | 0/8 | None | False |
| EURJPY | tsmom | {'L': 250, 'long_only': True} | 0.24 | 0.09 | 0.9 | 17.6 | 5/8 | None | False |
| EURJPY | trend | {'n': 100, 'long_only': True} | 0.26 | 0.26 | 2.1 | 14.5 | 3/8 | None | False |
| EURJPY | breakout | {'N': 55, 'long_only': True} | 0.12 | -0.07 | -0.5 | 14.4 | 3/8 | None | False |
| JPXJPY | tsmom | {'L': 250, 'long_only': True} | 0.42 | 0.88 | 9.5 | 13.9 | 5/8 | None | False |
| JPXJPY | trend | {'n': 200, 'long_only': True} | 0.27 | 0.56 | 5.8 | 17.8 | 4/8 | None | False |
| JPXJPY | breakout | {'N': 100, 'long_only': True} | 0.24 | 0.72 | 6.7 | 13.7 | 4/8 | None | False |
| JPXJPY | ibs | {'x': 0.2, 'sma200': False} | 0.15 | 0.18 | 0.9 | 11.5 | 3/6 | None | False |
| UKXGBP | tsmom | {'L': 250, 'long_only': True} | -0.21 | 0.23 | 2.4 | 17.0 | 0/8 | None | False |
| UKXGBP | trend | {'n': 200, 'long_only': True} | -0.43 | 0.16 | 1.7 | 18.4 | 0/8 | None | False |
| UKXGBP | breakout | {'N': 250, 'long_only': True} | -0.26 | 0.31 | 3.5 | 12.2 | 0/8 | None | False |
| UKXGBP | ibs | {'x': 0.1, 'sma200': False} | -0.18 | 0.17 | 0.7 | 9.3 | 0/6 | None | False |
| ADAUSDT | tsmom | {'L': 120, 'long_only': True} | 1.07 | 0.43 | 3.6 | 14.8 | 8/8 | 0.03 | True |
| ADAUSDT | trend | {'n': 200, 'long_only': True} | 1.13 | 0.02 | 0.2 | 14.5 | 8/8 | None | False |
| ADAUSDT | breakout | {'N': 55, 'long_only': True} | 1.17 | 0.55 | 3.8 | 8.4 | 8/8 | 0.006666666666666667 | True |
| BNBUSDT | tsmom | {'L': 20, 'long_only': True} | 1.05 | 0.33 | 2.9 | 15.6 | 8/8 | None | False |
| BNBUSDT | trend | {'n': 50, 'long_only': True} | 1.09 | 0.78 | 7.0 | 8.5 | 8/8 | 0.02666666666666667 | True |
| BNBUSDT | breakout | {'N': 20, 'long_only': True} | 0.99 | 0.62 | 5.4 | 9.8 | 8/8 | 0.06333333333333334 | False |
| LINKUSDT | tsmom | {'L': 20, 'long_only': True} | 1.21 | 0.22 | 1.7 | 13.4 | 8/8 | None | False |
| LINKUSDT | trend | {'n': 20, 'long_only': True} | 1.2 | 0.58 | 4.7 | 11.4 | 8/8 | 0.013333333333333334 | True |
| LINKUSDT | breakout | {'N': 250, 'long_only': True} | 0.83 | -0.38 | -2.3 | 20.2 | 8/8 | None | False |
| LTCUSDT | tsmom | {'L': 120, 'long_only': True} | 0.56 | 0.04 | 0.4 | 11.0 | 7/8 | None | False |
| LTCUSDT | trend | {'n': 20, 'long_only': False} | 0.68 | -0.5 | -5.6 | 34.5 | 7/8 | None | False |
| LTCUSDT | breakout | {'N': 55, 'long_only': True} | 0.54 | -0.21 | -1.7 | 17.8 | 7/8 | None | False |

## Overnight drift (indices)
- NSXUSD: {'dev_sharpe': 0.14, 'hold_sharpe': 0.61, 'nights': 2875, 'win_pct': 53.0, 'avg_bp': 1.18, 'pass': False}
- SPXUSD: {'dev_sharpe': -0.24, 'hold_sharpe': 0.4, 'nights': 2887, 'win_pct': 51.8, 'avg_bp': -0.4, 'pass': False}
- GRXEUR: {'dev_sharpe': -0.04, 'hold_sharpe': -0.2, 'nights': 2933, 'win_pct': 50.8, 'avg_bp': -0.41, 'pass': False}
- JPXJPY: {'dev_sharpe': -0.81, 'hold_sharpe': -0.19, 'nights': 2890, 'win_pct': 48.5, 'avg_bp': -4.58, 'pass': False}
- UKXGBP: {'dev_sharpe': -0.5, 'hold_sharpe': -0.17, 'nights': 2912, 'win_pct': 50.5, 'avg_bp': -1.96, 'pass': False}

## Fixed-config portfolios
- tsmom_all: dev {'sharpe': -0.01, 'ann_ret_pct': -0.1, 'max_dd_pct': 34.0, 'days': 3379, 'in_market_pct': 100.0, 'win_days_pct': 48.2} | hold {'sharpe': 0.03, 'ann_ret_pct': 0.3, 'max_dd_pct': 21.9, 'days': 1430, 'in_market_pct': 99.9, 'win_days_pct': 49.2} | by year {'2012': -6.4, '2013': 11.5, '2014': 2.4, '2015': -2.9, '2016': -1.4, '2017': 2.3, '2018': -11.6, '2019': -11.3, '2020': 6.3, '2021': 5.8, '2022': 4.4, '2023': 16.0, '2024': -1.7, '2025': -2.9, '2026': -9.5} | PASS=False
- tsmom_non_crypto: dev {'sharpe': -0.28, 'ann_ret_pct': -2.8, 'max_dd_pct': 42.1, 'days': 2855, 'in_market_pct': 100.0, 'win_days_pct': 48.2} | hold {'sharpe': 0.07, 'ann_ret_pct': 1.1, 'max_dd_pct': 20.6, 'days': 1007, 'in_market_pct': 99.9, 'win_days_pct': 49.3} | by year {'2012': -7.9, '2013': 14.2, '2014': 2.9, '2015': -3.6, '2016': -1.7, '2017': 2.9, '2018': -17.5, '2019': -17.5, '2020': 0.9, '2021': -3.0, '2022': -1.3, '2023': 18.7, '2024': -8.6, '2025': -0.1, '2026': -5.7} | PASS=False
- tsmom_crypto: dev {'sharpe': 0.7, 'ann_ret_pct': 5.8, 'max_dd_pct': 16.2, 'days': 1824, 'in_market_pct': 99.9, 'win_days_pct': 48.6} | hold {'sharpe': -0.05, 'ann_ret_pct': -0.5, 'max_dd_pct': 19.1, 'days': 1430, 'in_market_pct': 99.9, 'win_days_pct': 48.6} | by year {'2018': 4.4, '2019': 4.9, '2020': 9.6, '2021': 13.9, '2022': 9.2, '2023': 1.6, '2024': 8.9, '2025': -4.8, '2026': -8.4} | PASS=False
- trend_all: dev {'sharpe': -0.3, 'ann_ret_pct': -2.6, 'max_dd_pct': 38.6, 'days': 3379, 'in_market_pct': 100.0, 'win_days_pct': 47.5} | hold {'sharpe': -0.08, 'ann_ret_pct': -0.9, 'max_dd_pct': 20.6, 'days': 1430, 'in_market_pct': 99.9, 'win_days_pct': 49.4} | by year {'2012': -2.3, '2013': 3.7, '2014': 1.2, '2015': -9.5, '2016': -4.5, '2017': -9.0, '2018': 0.2, '2019': -10.3, '2020': 4.8, '2021': -2.4, '2022': -6.4, '2023': 5.7, '2024': -3.7, '2025': 1.6, '2026': -8.8} | PASS=False
- trend_non_crypto: dev {'sharpe': -0.57, 'ann_ret_pct': -5.7, 'max_dd_pct': 53.9, 'days': 2855, 'in_market_pct': 100.0, 'win_days_pct': 47.0} | hold {'sharpe': -0.08, 'ann_ret_pct': -1.2, 'max_dd_pct': 22.4, 'days': 1007, 'in_market_pct': 99.9, 'win_days_pct': 48.3} | by year {'2012': -2.9, '2013': 4.6, '2014': 1.5, '2015': -11.8, '2016': -5.6, '2017': -11.1, '2018': -3.6, '2019': -21.2, '2020': 4.7, '2021': -15.7, '2022': -2.9, '2023': 16.2, '2024': -7.5, '2025': 2.9, '2026': -16.6} | PASS=False
- trend_crypto: dev {'sharpe': 0.49, 'ann_ret_pct': 4.0, 'max_dd_pct': 17.5, 'days': 1824, 'in_market_pct': 99.9, 'win_days_pct': 48.9} | hold {'sharpe': -0.04, 'ann_ret_pct': -0.3, 'max_dd_pct': 21.2, 'days': 1430, 'in_market_pct': 99.9, 'win_days_pct': 49.4} | by year {'2018': 5.3, '2019': 11.6, '2020': 1.7, '2021': 17.5, '2022': -6.9, '2023': -12.5, '2024': 4.1, '2025': -1.3, '2026': 7.7} | PASS=False
- breakout_all: dev {'sharpe': -0.12, 'ann_ret_pct': -0.9, 'max_dd_pct': 26.7, 'days': 3379, 'in_market_pct': 100.0, 'win_days_pct': 48.6} | hold {'sharpe': -0.03, 'ann_ret_pct': -0.3, 'max_dd_pct': 19.6, 'days': 1430, 'in_market_pct': 99.9, 'win_days_pct': 50.2} | by year {'2012': -1.7, '2013': 4.1, '2014': -1.6, '2015': -7.8, '2016': -0.6, '2017': -4.8, '2018': -1.4, '2019': -5.0, '2020': 7.3, '2021': 3.5, '2022': -3.7, '2023': 8.5, '2024': -0.7, '2025': 2.2, '2026': -11.6} | PASS=False
- breakout_non_crypto: dev {'sharpe': -0.39, 'ann_ret_pct': -3.5, 'max_dd_pct': 39.1, 'days': 2855, 'in_market_pct': 100.0, 'win_days_pct': 48.7} | hold {'sharpe': -0.04, 'ann_ret_pct': -0.5, 'max_dd_pct': 21.0, 'days': 1007, 'in_market_pct': 99.9, 'win_days_pct': 49.8} | by year {'2012': -2.2, '2013': 5.1, '2014': -2.0, '2015': -9.7, '2016': -0.7, '2017': -6.0, '2018': -4.3, '2019': -12.3, '2020': 6.4, '2021': -9.7, '2022': -4.1, '2023': 14.9, '2024': -6.8, '2025': 4.9, '2026': -15.1} | PASS=False
- breakout_crypto: dev {'sharpe': 0.66, 'ann_ret_pct': 4.7, 'max_dd_pct': 12.3, 'days': 1824, 'in_market_pct': 99.9, 'win_days_pct': 49.8} | hold {'sharpe': 0.0, 'ann_ret_pct': 0.0, 'max_dd_pct': 17.1, 'days': 1430, 'in_market_pct': 99.9, 'win_days_pct': 49.0} | by year {'2018': 3.5, '2019': 8.5, '2020': 3.5, '2021': 19.3, '2022': -0.7, '2023': -6.1, '2024': 8.2, '2025': -3.1, '2026': 1.1} | PASS=False
- ibs_all: dev {'sharpe': 0.12, 'ann_ret_pct': 0.6, 'max_dd_pct': 9.5, 'days': 2836, 'in_market_pct': 100.0, 'win_days_pct': 18.3} | hold {'sharpe': 0.48, 'ann_ret_pct': 1.8, 'max_dd_pct': 6.9, 'days': 1000, 'in_market_pct': 99.9, 'win_days_pct': 20.5} | by year {'2012': -1.3, '2013': 1.9, '2014': -0.4, '2015': -1.9, '2016': 4.4, '2017': 4.4, '2018': -5.2, '2019': 0.9, '2020': 8.0, '2021': 0.1, '2022': -4.8, '2023': -3.9, '2024': 2.0, '2025': 2.6, '2026': 6.5} | PASS=False
- ibs_non_crypto: dev {'sharpe': 0.12, 'ann_ret_pct': 0.6, 'max_dd_pct': 9.5, 'days': 2836, 'in_market_pct': 100.0, 'win_days_pct': 18.3} | hold {'sharpe': 0.48, 'ann_ret_pct': 1.8, 'max_dd_pct': 6.9, 'days': 1000, 'in_market_pct': 99.9, 'win_days_pct': 20.5} | by year {'2012': -1.3, '2013': 1.9, '2014': -0.4, '2015': -1.9, '2016': 4.4, '2017': 4.4, '2018': -5.2, '2019': 0.9, '2020': 8.0, '2021': 0.1, '2022': -4.8, '2023': -3.9, '2024': 2.0, '2025': 2.6, '2026': 6.5} | PASS=False

PASSED: [{"market": "BTCUSDT", "family": "tsmom", "p": {"L": 60, "long_only": true}, "dev": {"sharpe": 0.97, "ann_ret_pct": 7.4, "max_dd_pct": 13.8, "days": 1824, "in_market_pct": 45.9, "win_days_pct": 52.7}, "hold": {"sharpe": 0.74, "ann_ret_pct": 6.3, "max_dd_pct": 11.9, "days": 1430, "in_market_pct": 58.9, "win_days_pct": 48.9}, "random_p": 0.006666666666666667}, {"market": "BTCUSDT", "family": "trend", "p": {"n": 100, "long_only": true}, "dev": {"sharpe": 1.06, "ann_ret_pct": 7.9, "max_dd_pct": 7.2, "days": 1824, "in_market_pct": 44.3, "win_days_pct": 52.7}, "hold": {"sharpe": 0.64, "ann_ret_pct": 5.5, "max_dd_pct": 9.7, "days": 1430, "in_market_pct": 61.1, "win_days_pct": 48.7}, "random_p": 0.013333333333333334}, {"market": "BTCUSDT", "family": "breakout", "p": {"N": 20, "long_only": true}, "dev": {"sharpe": 1.05, "ann_ret_pct": 7.5, "max_dd_pct": 11.9, "days": 1824, "in_market_pct": 42.7, "win_days_pct": 51.9}, "hold": {"sharpe": 0.5, "ann_ret_pct": 3.8, "max_dd_pct": 14.5, "days": 1430, "in_market_pct": 48.4, "win_days_pct": 48.7}, "random_p": 0.01}, {"market": "SOLUSDT", "family": "tsmom", "p": {"L": 120, "long_only": true}, "dev": {"sharpe": 1.66, "ann_ret_pct": 10.7, "max_dd_pct": 6.2, "days": 872, "in_market_pct": 42.0, "win_days_pct": 53.3}, "hold": {"sharpe": 0.86, "ann_ret_pct": 7.2, "max_dd_pct": 9.5, "days": 1430, "in_market_pct": 53.2, "win_days_pct": 49.9}, "random_p": 0.03}, {"market": "DOGEUSDT", "family": "tsmom", "p": {"L": 250, "long_only": true}, "dev": {"sharpe": 1.25, "ann_ret_pct": 16.4, "max_dd_pct": 6.7, "days": 1275, "in_market_pct": 43.6, "win_days_pct": 48.2}, "hold": {"sharpe": 0.49, "ann_ret_pct": 4.0, "max_dd_pct": 9.8, "days": 1430, "in_market_pct": 53.0, "win_days_pct": 47.8}, "random_p": 0.02666666666666667}, {"market": "DOGEUSDT", "family": "trend", "p": {"n": 50, "long_only": true}, "dev": {"sharpe": 1.42, "ann_ret_pct": 20.6, "max_dd_pct": 9.0, "days": 1275, "in_market_pct": 44.2, "win_days_pct": 48.7}, "hold": {"sharpe": 0.69, "ann_ret_pct": 5.9, "max_dd_pct": 13.0, "days": 1430, "in_market_pct": 40.3, "win_days_pct": 48.6}, "random_p": 0.0}, {"market": "ADAUSDT", "family": "tsmom", "p": {"L": 120, "long_only": true}, "dev": {"sharpe": 1.07, "ann_ret_pct": 8.2, "max_dd_pct": 8.7, "days": 1719, "in_market_pct": 43.0, "win_days_pct": 52.4}, "hold": {"sharpe": 0.43, "ann_ret_pct": 3.6, "max_dd_pct": 14.8, "days": 1430, "in_market_pct": 38.2, "win_days_pct": 48.9}, "random_p": 0.03}, {"market": "ADAUSDT", "family": "breakout", "p": {"N": 55, "long_only": true}, "dev": {"sharpe": 1.17, "ann_ret_pct": 7.7, "max_dd_pct": 7.1, "days": 1719, "in_market_pct": 27.9, "win_days_pct": 51.1}, "hold": {"sharpe": 0.55, "ann_ret_pct": 3.8, "max_dd_pct": 8.4, "days": 1430, "in_market_pct": 27.1, "win_days_pct": 47.4}, "random_p": 0.006666666666666667}, {"market": "BNBUSDT", "family": "trend", "p": {"n": 50, "long_only": true}, "dev": {"sharpe": 1.09, "ann_ret_pct": 8.7, "max_dd_pct": 8.0, "days": 1824, "in_market_pct": 50.9, "win_days_pct": 53.5}, "hold": {"sharpe": 0.78, "ann_ret_pct": 7.0, "max_dd_pct": 8.5, "days": 1430, "in_market_pct": 55.2, "win_days_pct": 52.0}, "random_p": 0.02666666666666667}, {"market": "LINKUSDT", "family": "trend", "p": {"n": 20, "long_only": true}, "dev": {"sharpe": 1.2, "ann_ret_pct": 9.9, "max_dd_pct": 8.3, "days": 1445, "in_market_pct": 50.5, "win_days_pct": 50.0}, "hold": {"sharpe": 0.58, "ann_ret_pct": 4.7, "max_dd_pct": 11.4, "days": 1430, "in_market_pct": 46.6, "win_days_pct": 48.6}, "random_p": 0.013333333333333334}]