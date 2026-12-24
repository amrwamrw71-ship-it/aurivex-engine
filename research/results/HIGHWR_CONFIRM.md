# Fresh-data check of the high win rate rules

## XAUUSD

Fresh data 2012-01-02 to 2022-12-30, 3,887,655 minutes, today's spread 0.0100% of the price.

| rule (1h) | trades | win % | exp before | exp after | PF | t | cost x1.5 | 5 min late | random p | years up |
|---|---|---|---|---|---|---|---|---|---|---|
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 3.0R | 1290 | 58.4 | +0.031 | +0.013 | 1.03 | 0.48 | +0.003 | -0.002 | 0.106 | 5/11 |
| M60 donchian_trend · stop x1.5 · all · daily trend · target 0.4R | 925 | 70.2 | -0.012 | -0.029 | 0.9 | -1.4 | -0.038 | -0.041 | 0.598 | 4/11 |
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 3.0R | 1405 | 66.3 | +0.029 | +0.011 | 1.03 | 0.49 | +0.002 | -0.003 | 0.120 | 6/11 |
| M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R | 1459 | 66.3 | +0.021 | +0.002 | 1.01 | 0.1 | -0.007 | -0.008 | 0.189 | 5/11 |

By year (trades, average R): 
- M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.7R, stop to entry, rest 3.0R: 2012: 122 / -0.06, 2013: 129 / +0.05, 2014: 114 / -0.00, 2015: 112 / +0.10, 2016: 106 / -0.04, 2017: 112 / +0.14, 2018: 109 / -0.08, 2019: 130 / +0.05, 2020: 117 / -0.06, 2021: 113 / -0.00, 2022: 126 / +0.05
- M60 donchian_trend · stop x1.5 · all · daily trend · target 0.4R: 2012: 66 / -0.10, 2013: 83 / +0.01, 2014: 79 / +0.03, 2015: 68 / -0.16, 2016: 100 / -0.01, 2017: 87 / -0.06, 2018: 95 / -0.04, 2019: 77 / +0.03, 2020: 99 / +0.05, 2021: 74 / -0.09, 2022: 97 / -0.05
- M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 3.0R: 2012: 133 / -0.04, 2013: 135 / -0.02, 2014: 122 / -0.02, 2015: 121 / +0.07, 2016: 119 / +0.03, 2017: 122 / +0.12, 2018: 119 / -0.06, 2019: 145 / +0.00, 2020: 132 / +0.00, 2021: 124 / -0.01, 2022: 133 / +0.05
- M60 rsi2_pullback · stop x1.5 · london+ny · any · half at 0.5R, stop to entry, rest 2.0R: 2012: 141 / -0.04, 2013: 140 / -0.03, 2014: 132 / -0.01, 2015: 125 / +0.05, 2016: 121 / +0.01, 2017: 129 / +0.12, 2018: 123 / -0.08, 2019: 147 / -0.01, 2020: 135 / -0.03, 2021: 131 / +0.02, 2022: 135 / +0.03

## NAS100

Fresh data 2012-01-03 to 2022-12-30, 3,681,523 minutes, today's spread 0.0097% of the price.

| rule (1h) | trades | win % | exp before | exp after | PF | t | cost x1.5 | 5 min late | random p | years up |
|---|---|---|---|---|---|---|---|---|---|---|
| M60 squeeze_breakout · stop x2.5 · all · any · target 0.8R | 1021 | 60.8 | +0.094 | +0.069 | 1.17 | 2.5 | +0.056 | +0.084 | 0.003 | 10/11 |
| M60 squeeze_breakout · stop x1.0 · all · any · target 0.8R | 1196 | 62.0 | +0.115 | +0.078 | 1.2 | 3.09 | +0.059 | +0.090 | 0.003 | 9/11 |
| M60 squeeze_breakout · stop x2.5 · all · any · target 0.6R | 1134 | 67.2 | +0.075 | +0.051 | 1.15 | 2.26 | +0.038 | +0.061 | 0.003 | 8/11 |

By year (trades, average R): 
- M60 squeeze_breakout · stop x2.5 · all · any · target 0.8R: 2012: 103 / +0.08, 2013: 86 / +0.12, 2014: 99 / +0.01, 2015: 89 / -0.05, 2016: 82 / +0.01, 2017: 93 / +0.00, 2018: 103 / +0.11, 2019: 94 / +0.01, 2020: 80 / +0.18, 2021: 84 / +0.13, 2022: 108 / +0.16
- M60 squeeze_breakout · stop x1.0 · all · any · target 0.8R: 2012: 113 / +0.07, 2013: 101 / +0.04, 2014: 119 / +0.06, 2015: 107 / -0.11, 2016: 90 / +0.06, 2017: 106 / +0.16, 2018: 121 / +0.14, 2019: 115 / -0.01, 2020: 93 / +0.16, 2021: 100 / +0.14, 2022: 131 / +0.15
- M60 squeeze_breakout · stop x2.5 · all · any · target 0.6R: 2012: 110 / +0.05, 2013: 94 / +0.04, 2014: 111 / +0.01, 2015: 101 / -0.01, 2016: 87 / -0.03, 2017: 103 / +0.08, 2018: 116 / +0.11, 2019: 102 / -0.02, 2020: 89 / +0.10, 2021: 95 / +0.10, 2022: 126 / +0.11

