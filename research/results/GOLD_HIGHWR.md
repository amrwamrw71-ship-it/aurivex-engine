# Gold scalping with a 60-80% win rate

Generated 2026-12-24 03:40 UTC. Method and gate: top of research/gold_highwr_study.py.

## XAUUSD

Data 2023-01-02 to 2026-11-13, spread 0.0100% (broker (100 samples)).

- configs tested: 5148, with enough trades: 4494
- win rate >= 60% in both periods: 1593
- of those, profitable after costs in both periods: 231
- chosen on dev by the full gate: 4 · passed everything: 4

### Win rate against money, by exit (median of configs, later period, after costs)

| exit | configs | win % | exp before costs | exp after costs |
|---|---|---|---|---|
| target 0.4R | 420 | 72 | +0.015 | -0.027 |
| target 0.6R | 419 | 63 | +0.022 | -0.018 |
| target 0.8R | 417 | 57 | +0.029 | -0.012 |
| target 1.0R | 412 | 52 | +0.036 | -0.004 |
| target 1.5R | 404 | 44 | +0.064 | +0.027 |
| half at 0.5R, stop to entry, rest 2.0R | 410 | 67 | +0.034 | -0.006 |
| half at 0.5R, stop to entry, rest 3.0R | 405 | 67 | +0.044 | +0.006 |
| half at 0.7R, stop to entry, rest 2.0R | 408 | 59 | +0.044 | +0.002 |
| half at 0.7R, stop to entry, rest 3.0R | 403 | 59 | +0.060 | +0.018 |
| half at 1.0R, stop to entry, rest 2.0R | 399 | 51 | +0.053 | +0.012 |
| half at 1.0R, stop to entry, rest 3.0R | 397 | 51 | +0.070 | +0.026 |

### Chosen on dev

| rule | dev n | win % | exp | t | later n | win % | exp | PF | 5 min late | cost x1.5 | random p | passed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 3.0R | 264 | 62.1 | +0.132 | 2.2 | 149 | 64.4 | +0.120 | 1.36 | +0.086 | +0.114 | 0.02 | YES |
| M60 donchian_trend · stop x1.5 · all · daily trend · target 0.4R | 206 | 78.2 | +0.082 | 2.04 | 151 | 77.5 | +0.076 | 1.34 | +0.054 | +0.070 | 0.02 | YES |
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 3.0R | 283 | 68.9 | +0.110 | 2.12 | 163 | 69.9 | +0.074 | 1.25 | +0.075 | +0.068 | 0.01 | YES |
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R | 299 | 69.2 | +0.096 | 2.02 | 169 | 69.2 | +0.057 | 1.19 | +0.051 | +0.051 | 0.01 | YES |

### Closest: >= 60% wins and positive in both periods (ranked with both visible, so NOT proof)

| rule | dev n | win % | exp | t | later n | win % | exp | PF |
|---|---|---|---|---|---|---|---|---|
| M30 ttm_squeeze · stop x2.5 · all · daily trend · half at 1.0R, stop to entry, rest 3.0R | 129 | 60.5 | +0.162 | 1.68 | 90 | 61.1 | +0.256 | 1.66 |
| M60 donchian_trend · stop x2.5 · london+ny · daily trend · target 0.8R | 103 | 67.0 | +0.190 | 2.36 | 73 | 67.1 | +0.151 | 1.46 |
| M60 donchian_trend · stop x1.0 · all · daily trend · half at 0.5R, stop to entry, rest 3.0R | 122 | 72.1 | +0.149 | 1.86 | 77 | 74.0 | +0.289 | 2.09 |
| M60 donchian_trend · stop x2.5 · london+ny · any · target 0.8R | 105 | 65.7 | +0.174 | 2.17 | 74 | 66.2 | +0.140 | 1.43 |
| M60 donchian_trend · stop x1.0 · all · any · half at 0.5R, stop to entry, rest 3.0R | 125 | 71.2 | +0.131 | 1.65 | 78 | 75.6 | +0.304 | 2.23 |
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 3.0R | 264 | 62.1 | +0.132 | 2.2 | 149 | 64.4 | +0.120 | 1.36 |
| M60 donchian_trend · stop x1.5 · all · daily trend · half at 0.5R, stop to entry, rest 3.0R | 107 | 71.0 | +0.117 | 1.41 | 71 | 73.2 | +0.235 | 1.87 |
| M60 squeeze_breakout · stop x1.5 · all · daily trend · half at 0.7R, stop to entry, rest 3.0R | 115 | 60.9 | +0.116 | 1.15 | 66 | 63.6 | +0.149 | 1.4 |
| M60 donchian_trend · stop x1.0 · all · daily trend · half at 0.5R, stop to entry, rest 2.0R | 134 | 73.9 | +0.116 | 1.74 | 95 | 70.5 | +0.208 | 1.69 |
| M60 donchian_trend · stop x1.5 · all · daily trend · half at 0.7R, stop to entry, rest 3.0R | 100 | 63.0 | +0.111 | 1.13 | 65 | 72.3 | +0.341 | 2.22 |
| M60 donchian_trend · stop x2.5 · all · daily trend · target 0.8R | 131 | 61.8 | +0.109 | 1.51 | 103 | 68.0 | +0.188 | 1.61 |
| M60 donchian_trend · stop x1.0 · london+ny · daily trend · half at 0.5R, stop to entry, rest 2.0R | 104 | 72.1 | +0.107 | 1.37 | 73 | 71.2 | +0.213 | 1.73 |
| M60 rsi2_pullback · stop x1.5 · london+ny · daily trend · half at 0.7R, stop to entry, rest 3.0R | 197 | 61.4 | +0.103 | 1.51 | 109 | 67.9 | +0.178 | 1.57 |
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 2.0R | 277 | 61.4 | +0.101 | 1.81 | 157 | 63.1 | +0.101 | 1.3 |
| M60 donchian_trend · stop x1.0 · all · any · half at 0.5R, stop to entry, rest 2.0R | 137 | 73.0 | +0.100 | 1.51 | 96 | 71.9 | +0.221 | 1.77 |
| M60 donchian_trend · stop x1.0 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R | 106 | 71.7 | +0.097 | 1.26 | 74 | 73.0 | +0.230 | 1.84 |
| M60 donchian_trend · stop x1.5 · all · any · half at 0.5R, stop to entry, rest 3.0R | 110 | 70.0 | +0.097 | 1.19 | 72 | 75.0 | +0.252 | 1.99 |
| M60 donchian_trend · stop x2.5 · london+ny · daily trend · target 0.6R | 112 | 67.9 | +0.095 | 1.4 | 79 | 70.9 | +0.090 | 1.31 |
| M60 donchian_trend · stop x2.5 · all · any · target 0.8R | 134 | 60.4 | +0.089 | 1.24 | 103 | 68.0 | +0.191 | 1.64 |
| M30 ttm_squeeze · stop x2.5 · all · daily trend · target 0.8R | 141 | 62.4 | +0.085 | 1.16 | 99 | 64.6 | +0.141 | 1.4 |
| M60 squeeze_breakout · stop x1.5 · london+ny · daily trend · target 0.8R | 124 | 62.1 | +0.084 | 1.07 | 60 | 65.0 | +0.147 | 1.41 |
| M60 donchian_trend · stop x2.5 · all · daily trend · target 0.6R | 150 | 67.3 | +0.084 | 1.43 | 119 | 69.7 | +0.096 | 1.33 |
| M60 rsi2_pullback · stop x1.5 · london+ny · daily trend · half at 0.5R, stop to entry, rest 3.0R | 213 | 68.5 | +0.083 | 1.43 | 122 | 73.0 | +0.129 | 1.48 |
| M60 rsi2_pullback · stop x1.5 · london+ny · daily trend · half at 0.7R, stop to entry, rest 2.0R | 204 | 60.8 | +0.083 | 1.28 | 114 | 67.5 | +0.156 | 1.49 |
| M60 donchian_trend · stop x1.5 · london+ny · daily trend · target 0.6R | 120 | 68.3 | +0.083 | 1.23 | 85 | 69.4 | +0.089 | 1.29 |

### Blind quarter-by-quarter test (2024 to now)

- 327 trades, 0.31 a day, win rate 58.7%, +0.016R before and -0.009R after costs, PF 0.98, total -3.1R, max drawdown 12.7R, months up 21/35
- at 1.5% risk per trade: average -0.001% of the account per working day; days with +2% or more: 2.8%; losing days: 15.3%; worst day -3.3%

## NAS100

Data 2023-01-02 to 2026-11-13, spread 0.0097% (broker (100 samples)).

- configs tested: 5148, with enough trades: 4591
- win rate >= 60% in both periods: 1505
- of those, profitable after costs in both periods: 111
- chosen on dev by the full gate: 6 · passed everything: 3

### Win rate against money, by exit (median of configs, later period, after costs)

| exit | configs | win % | exp before costs | exp after costs |
|---|---|---|---|---|
| target 0.4R | 420 | 70 | -0.009 | -0.068 |
| target 0.6R | 420 | 61 | -0.013 | -0.068 |
| target 0.8R | 420 | 55 | -0.005 | -0.065 |
| target 1.0R | 420 | 50 | -0.002 | -0.058 |
| target 1.5R | 419 | 42 | +0.007 | -0.051 |
| half at 0.5R, stop to entry, rest 2.0R | 417 | 65 | -0.002 | -0.060 |
| half at 0.5R, stop to entry, rest 3.0R | 416 | 65 | +0.003 | -0.058 |
| half at 0.7R, stop to entry, rest 2.0R | 416 | 57 | +0.000 | -0.057 |
| half at 0.7R, stop to entry, rest 3.0R | 415 | 58 | +0.007 | -0.048 |
| half at 1.0R, stop to entry, rest 2.0R | 416 | 50 | +0.007 | -0.049 |
| half at 1.0R, stop to entry, rest 3.0R | 412 | 50 | +0.015 | -0.043 |

### Chosen on dev

| rule | dev n | win % | exp | t | later n | win % | exp | PF | 5 min late | cost x1.5 | random p | passed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| M60 squeeze_breakout · stop x2.5 · all · any · target 0.8R | 211 | 64.5 | +0.144 | 2.43 | 98 | 63.3 | +0.124 | 1.34 | +0.096 | +0.114 | 0.01 | YES |
| M60 squeeze_breakout · stop x1.0 · all · any · target 0.8R | 248 | 63.7 | +0.115 | 2.09 | 113 | 60.2 | +0.051 | 1.12 | +0.060 | +0.035 | 0.01 | YES |
| M60 squeeze_breakout · stop x2.5 · all · any · target 0.6R | 237 | 70.5 | +0.106 | 2.24 | 106 | 66.0 | +0.042 | 1.12 | +0.010 | +0.031 | 0.01 | YES |
| M60 rsi2_pullback · stop x2.5 · london+ny · daily trend · target 0.4R | 301 | 77.1 | +0.070 | 2.1 | 173 | 72.3 | +0.014 | 1.05 | +0.010 | +0.008 | 0.01 | no |
| M30 vwap_reclaim · stop x2.5 · london+ny · any · half at 0.5R, stop to entry, rest 3.0R | 262 | 71.0 | +0.109 | 2.05 | 136 | 62.5 | -0.069 | 0.82 | -0.026 | -0.083 | 0.01 | no |
| M30 vwap_reclaim · stop x1.5 · all · any · half at 0.5R, stop to entry, rest 3.0R | 327 | 72.2 | +0.100 | 2.15 | 196 | 63.8 | -0.087 | 0.77 | -0.075 | -0.102 | 0.01 | no |

### Closest: >= 60% wins and positive in both periods (ranked with both visible, so NOT proof)

| rule | dev n | win % | exp | t | later n | win % | exp | PF |
|---|---|---|---|---|---|---|---|---|
| M60 squeeze_breakout · stop x2.5 · london+ny · any · half at 1.0R, stop to entry, rest 3.0R | 110 | 60.9 | +0.283 | 2.56 | 51 | 64.7 | +0.261 | 1.72 |
| M60 squeeze_breakout · stop x2.5 · london+ny · any · target 1.0R | 145 | 61.4 | +0.213 | 2.64 | 69 | 65.2 | +0.286 | 1.83 |
| M60 squeeze_breakout · stop x2.5 · london+ny · any · half at 0.7R, stop to entry, rest 2.0R | 124 | 68.5 | +0.205 | 2.49 | 57 | 68.4 | +0.198 | 1.62 |
| M60 squeeze_breakout · stop x2.5 · all · any · target 1.0R | 194 | 60.8 | +0.205 | 2.94 | 88 | 60.2 | +0.185 | 1.46 |
| M60 squeeze_breakout · stop x2.5 · london+ny · any · half at 0.7R, stop to entry, rest 3.0R | 114 | 69.3 | +0.271 | 2.86 | 53 | 69.8 | +0.185 | 1.6 |
| M60 squeeze_breakout · stop x2.5 · london+ny · any · target 0.8R | 161 | 65.2 | +0.158 | 2.35 | 78 | 66.7 | +0.187 | 1.56 |
| M60 squeeze_breakout · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 2.0R | 136 | 64.7 | +0.147 | 1.79 | 66 | 65.2 | +0.177 | 1.5 |
| M60 squeeze_breakout · stop x2.5 · all · any · half at 0.7R, stop to entry, rest 2.0R | 162 | 67.3 | +0.192 | 2.62 | 73 | 65.8 | +0.144 | 1.41 |
| M60 squeeze_breakout · stop x1.5 · all · any · half at 0.7R, stop to entry, rest 2.0R | 176 | 64.2 | +0.124 | 1.73 | 84 | 63.1 | +0.128 | 1.34 |
| M60 squeeze_breakout · stop x2.5 · all · any · target 0.8R | 211 | 64.5 | +0.144 | 2.43 | 98 | 63.3 | +0.124 | 1.34 |
| M60 squeeze_breakout · stop x2.5 · all · any · half at 0.7R, stop to entry, rest 3.0R | 146 | 68.5 | +0.247 | 2.95 | 68 | 66.2 | +0.123 | 1.36 |
| M60 squeeze_breakout · stop x2.5 · london+ny · daily trend · target 0.8R | 114 | 63.2 | +0.122 | 1.51 | 60 | 66.7 | +0.187 | 1.57 |
| M60 squeeze_breakout · stop x1.0 · london+ny · any · half at 0.5R, stop to entry, rest 3.0R | 151 | 69.5 | +0.107 | 1.41 | 69 | 69.6 | +0.119 | 1.38 |
| M60 squeeze_breakout · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 3.0R | 127 | 63.8 | +0.174 | 1.84 | 57 | 64.9 | +0.104 | 1.29 |
| M60 squeeze_breakout · stop x1.0 · london+ny · any · half at 0.7R, stop to entry, rest 2.0R | 147 | 65.3 | +0.155 | 1.96 | 70 | 60.0 | +0.092 | 1.22 |
| M60 squeeze_breakout · stop x2.5 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R | 128 | 73.4 | +0.181 | 2.46 | 59 | 69.5 | +0.090 | 1.29 |
| M60 squeeze_breakout · stop x1.0 · london+ny · any · target 0.8R | 191 | 62.8 | +0.099 | 1.56 | 90 | 62.2 | +0.088 | 1.22 |
| M60 squeeze_breakout · stop x1.5 · all · any · half at 0.5R, stop to entry, rest 2.0R | 189 | 69.3 | +0.088 | 1.43 | 87 | 70.1 | +0.084 | 1.28 |
| M60 squeeze_breakout · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R | 147 | 68.7 | +0.082 | 1.17 | 69 | 69.6 | +0.124 | 1.4 |
| M60 squeeze_breakout · stop x1.5 · london+ny · any · target 0.8R | 182 | 61.5 | +0.080 | 1.22 | 84 | 61.9 | +0.093 | 1.24 |
| M60 squeeze_breakout · stop x2.5 · all · daily trend · half at 0.7R, stop to entry, rest 3.0R | 102 | 64.7 | +0.164 | 1.63 | 54 | 63.0 | +0.080 | 1.21 |
| M60 squeeze_breakout · stop x2.5 · london+ny · daily trend · target 0.6R | 129 | 69.0 | +0.080 | 1.23 | 64 | 68.8 | +0.087 | 1.28 |
| M60 squeeze_breakout · stop x1.0 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R | 160 | 69.4 | +0.078 | 1.17 | 75 | 70.7 | +0.104 | 1.34 |
| M60 squeeze_breakout · stop x2.5 · all · daily trend · target 0.8R | 148 | 60.8 | +0.078 | 1.08 | 77 | 61.0 | +0.084 | 1.22 |
| M60 squeeze_breakout · stop x2.5 · london+ny · any · target 0.6R | 183 | 70.5 | +0.106 | 1.96 | 85 | 68.2 | +0.078 | 1.25 |

### Blind quarter-by-quarter test (2024 to now)

- 277 trades, 0.26 a day, win rate 61.4%, +0.003R before and -0.038R after costs, PF 0.91, total -10.6R, max drawdown 19.8R, months up 19/34
- at 1.5% risk per trade: average -0.022% of the account per working day; days with +2% or more: 1.3%; losing days: 12.3%; worst day -3.9%

