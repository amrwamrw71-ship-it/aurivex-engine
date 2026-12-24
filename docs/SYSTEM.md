# How Aurivex is built (after the 2026-12-23 reengineering)

Runs in the cloud every ~5 minutes: `engine-mt5.yml` (Windows runner, MT5 terminal + bridge EA) in the public repo
`aurivex-engine` calls `python -m aurivex cloud-run`. Code is edited and tested in `aurivex-dev`, then copied to the engine.

## The 12 engines and where they live

| Engine | Files | Job |
|---|---|---|
| Market data | `data/market.py`, `data/providers.py` | closed candles, freshness and gap checks |
| Broker data | `brokerscan.py`, `mt5fleet.py` | what the broker offers and has open, contract details, measured spreads |
| Features and regime | `quant/features.py`, `quant/regime.py` | indicators, trend / range / volatile |
| Day and swing strategies | `strategies.py`, `engine.py` | candidates from strategies that passed the lab |
| Scalping | `scalper.py`, `scalprules.py`, `data/scalp_setups.json` | separate rules, regime and hours, cost limit, own results |
| Validation | `quant/` lab via `validate.yml`; `research/` branch | backtest with costs; nothing trades before it passes |
| Decision | `agents.py`, `quant/goldfilter.py` | agent votes; safety agents have a veto |
| News | `calendar.py` | blocks entries around strong news |
| Risk | `riskengine.py`, `risk.py` | account limits; pure code, no AI, unknown numbers block |
| Execution | `accounts.py`, `brokers.py`, `mt5file.py` | sizing, duplicate protection, orders, closing, recovery after a lost reply |
| Learning | `learning.py` | daily re-weighting, adopted only if better on unseen trades |
| Monitoring | `statuspage.py` → `STATUS.md`, `forensics.py`, `notify.py` | counts, reasons, spreads, results, alerts |

A market or a strategy that fails is logged and skipped; the round continues.

## Account limits (`riskengine.py`)

3 open trades · 1.5% risk each (2% at most when the smallest lot needs it) · 5% total open risk · 2 trades on the same bet ·
3% loss in a day stops new trades until tomorrow · 10% drawdown stops until the owner turns auto on again ·
4 losses in a row pause 24 h. Lots are never raised after losses.

## Real-money switch

`config.live_trading()` is True only if `state/live-trading.txt` in `aurivex-engine` holds exactly `1` (or the environment
variable `AURIVEX_LIVE_TRADING` is `1`). The engine reads the file every round. **Opened on 2026-12-23 by the owner's choice at
1.5% risk per trade, before the paper plan below had finished.**

To lock: write `0` in that file and push; it works within about 5 minutes. While locked, every order path to a live account
refuses; stops and targets of open trades stay at the broker. The demo copy keeps taking the same signals either way.

## Paper plan

1. At least 4 weeks and 60 closed demo trades.
2. Pass: average above +0.05R after costs, profit factor above 1.15, drawdown below 10%, no unexplained execution failure.
3. A watched scalping setup needs 100 closed observations and the same numbers, then a new study, before `trade`.
4. The owner opened real trading before this finished; report the demo and real results to them against these numbers.

## Rollback

Both repos have the branch `backup/2026-12-23-pre-reengineering`. To go back, in each repo:
`git checkout main && git fetch origin backup/2026-12-23-pre-reengineering && git checkout FETCH_HEAD -- aurivex && git commit -m "Roll back" && git push`.
Careful: this also removes the real-money lock, so turn «تنفيذ تلقائي» off in the app first.
The new files (`scalper.py`, `scalprules.py`, `riskengine.py`, `forensics.py`) then stay unused.

## Checks

`python -m pytest -q tests` with a fresh database file (a reused one keeps rows from the last run).
Diagnosis without private data: run the workflow "Robot diagnosis" and read its log.

## Growth plan and high win rate study (2026-12-24)

- `aurivex/growth.py` computes the plan (cent account, then funded, then Binance and meme coins) from closed real trades since 2026-12-23 16:12 UTC. The app shows it on the accounts page (with money), STATUS.md shows it without money. It never trades.
- Lot size: risk % of the last known balance before every order. The balance is now read again right after each broker close, not only once an hour, so the next lot follows wins and losses at once.
- Gold with near targets (60-80% wins), branch `research/ts-strategy`, `research/results/GOLD_HIGHWR.md` and `HIGHWR_CONFIRM.md`: 5,148 configs, 1,593 reached 60% wins in both periods, 4 passed the gate on 2023-2026, and all 4 made about zero or lost on 2012-2022, which they had never seen. The quarter-by-quarter blind test made -0.009R a trade. None may trade. The best one (1h rsi2 pullback, London and New York hours, half at 0.7R, rest 3R) is watched without orders, followed on 5m candles.
- Nasdaq 1h squeeze breakout, target 0.8R: 61.6% wins, +0.069R after spread and financing over 14 years, about 1.7 trades a week, positive in both directions, but not on the S&P 500 or the DAX. Watched first (`data/scalp_setups.json`), traded since 2026-12-24.

## The two hourly setups that trade (owner's decision, 2026-12-24)

- Gold 1h `rsi2_pullback` (stop x0.75, half out at 0.7R, the stop then moves to the entry, the rest aims for 3R) and Nasdaq 1h `squeeze_breakout` (stop x1.0, 0.8R). Same account guards as every order: 1.5% risk (2% cap for the smallest lot), 3 open trades, 3% daily stop, 10% full stop.
- Measured the way the robot trades (`research/gold_half_live.py`: entry 12 minutes late, a look every 5 minutes): Nasdaq 62% wins, +0.06R in both 2012-2022 and since 2023 (x2.5 was as good, but its smallest lot broke the 2% cap). Gold 57% wins, +0.04R since 2023, but 56% wins, -0.02R in 2012-2022: not proven (x1.5 gave +0.07R and -0.04R, and its smallest lot broke the cap). Without the half: 24% wins, +0.11R and +0.01R.
- Candles: `scalper.candles24`. First the broker's own from the MT5 terminal (bridge command BARS, no delay), else the 24-hour futures feed (NQ=F, GC=F), about 10 minutes late and frozen on 2026-12-24 (holiday schedule). An hour is judged only once all of it is known, at most 30 minutes after it closed.
- Levels: `mt5file._shift_to_broker` moves entry, stop and target from the futures price to the broker's price. Every signal of the main engine on a futures feed (gold, silver, oil, gas) uses it too; before this the gold levels went to the broker unmoved.
- `scalper.py` follows these signals itself on 5m candles and closes their records; the broker's own result (with the half, swap and commission) is what the account records. When the smallest lot cannot be halved (this account now), only the stop moves. The broker's gold tokens PAXG and XAUT have the same 100-ounce contract, so they do not help a small account. `python -m aurivex.diag` says whether the smallest lot fits.
- Results per setup: STATUS.md and «سكالبينج» in Telegram. To stop one: `"status": "watch"` in `data/scalp_setups.json`. To stop all real trading: `state/live-trading.txt` = 0.

## Audit of 2026-12-24 (whole robot)
Found and fixed, each with a test (`tests/test_feed_candles.py`, `tests/test_recovery.py`):
- **Unfinished candles were judged.** Yahoo ends each series with a price row after the forming candle; only that row was dropped, so 1h signals
  went out about 15 minutes before their candle closed. `providers.closed_only` keeps a candle only when the feed has traded past its end.
- **No limit on late entries.** `market.lateness` / `LATE`: no new trade when the feed stopped or the robot was down past the next open.
- **Orders lost when a server died** between the order and the save (EURUSD 12-18). `accounts._adopt_strays` finds them by their mark at the broker,
  `place()` takes an already open one over, and a failed or stuck round (12 min limit) is saved.
- An order the EA never read is taken back; half-written replies are not read; an incomplete position list closes nothing; a half closed at
  2R is not taken for closed (EA); prices under 0.1 keep 10 decimals; a trade without a trace frees its place after 30 min; a trade whose signal
  finished 15 min ago is closed; the demo copy's trades no longer take the exposure places of real ones; side strategies' state is always saved.
- **Cloud:** the engine loop recovers from a broken merge and never scans an empty database; a run that stops on an error starts the next one;
  `watchdog.yml` is a second clock next to scan.yml. The user's phone, PC and internet play no part in any of this.
- `diag.yml` prints "parts that failed, by day" (place and kind of error only).

**Does passing the lab predict anything?** (`research/meta-forward` branch, `research/meta_forward.py`; the gate applied at past moments, then the next
unseen stretch): 1,794 trades of pairs that had passed: 32% wins, -0.048R after costs (about 0 before costs). Stricter gates (more trades, lower p,
higher PF) did not help. So the lab's methods (profiles big_rr / high_acc) are not proven to earn. `state/real-scope.txt` = `tested` in
aurivex-engine limits real accounts to the profiles scalp and edge (`config.real_money_takes`); no file = every method.

## Three trades a day (owner's ask of 2026-12-24, real money since that evening)
- Asked: gold or Nasdaq, one trade in the morning, at noon and in the afternoon, stop 35-40 points, target 100-200. `research/daily3_study.py`
  on `research/ts-strategy` (`results/DAILY3_SUMMARY.md`): 7,200 configs, 1-minute prices 2019 to 2026-12, measured spread, chosen on 2019-2022, judged on 2023-2026.
- With the asked stop the chosen plan lost on the unseen years: gold -0.077R, Nasdaq -0.087R a trade (18% and 10% wins). The average rule loses about
  the spread. Stops of 80-120 points: +0.04R for both, with falls of 103R and 51R on the way.
- 21 configs passed both periods; the same test on random prices let 124 through, so these passes prove nothing.
- `aurivex/daily3.py` trades three of them (stop 120, target 450): gold morning burst, Nasdaq at noon with the 1h trend, Nasdaq afternoon buy
  (17:30 Aden). They were picked with both periods in view, so the profit is not proven. Entered 6 minutes late, as the robot does
  (`results/DAILY3_LATE.md`): +0.07R in 2019-2022, +0.05R since 2023, 33% wins, 62% of months in profit, but the worst fall was 58R. At 1.5% a
  trade the account's 10% full stop will therefore be reached at some point even if the plan works.
- The owner ordered real money and "even if three trades are open" in writing (2026-12-24 21:29 Aden). So a signal marked `plan` may use
  `accounts.PLAN_PLACES` = 3 more places and 6% more open risk (11% in all). Unchanged: 1.5% a trade (2% cap for the smallest lot), 3% daily
  stop, 10% full stop, pause after 4 losses, two trades on the same bet, spread check. Other signals still stop at 3 open trades. Only the
  first user's accounts get the plan.
- Two slots share the Nasdaq. The second opens beside the first only if the EA reports a hedging account (`hedging` in the status file).
- Exits as tested: no half at 2R and no trailing (`exits`), noon moves the stop to the entry at +1R, all closed at 20:45 UTC (`close_by`).
- A slot back to paper: `"real": False` in `daily3.PLAN`. Results: STATUS.md and «الخطة اليومية» in Telegram.

## Two hours without saving (2026-12-24 15:25 to 17:19 UTC)
- GitHub's push protection took a piece of the encrypted database for a password ("VolcEngine Access Key ID"; the text is random, no secret was in it).
  That commit stayed in the line, so all 69 later pushes were refused; the engine kept working, but its memory of those two hours ended with
  its server. The next server started from 15:20; stops and targets were at the broker all along.
- `deploy/cloud/save_state.sh` (engine-mt5.yml and scan.yml) now drops the refused commits and sends one new commit with the database encrypted
  again; another refused file is left out. Switches changed meanwhile by others are not put back. Tests: `tests/test_save_state.py`.
