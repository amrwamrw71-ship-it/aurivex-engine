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

## Real-money lock

`config.live_trading()` is False unless the environment variable `AURIVEX_LIVE_TRADING` is exactly `1`. No workflow sets it.
While locked, every order path to a live account refuses; stops and targets of trades already open stay at the broker, and the
owner can still close them. Signals go to a demo copy of the account (same lots, smallest size and measured spread).
Opening the lock needs the owner's separate, explicit approval. Then: add `AURIVEX_LIVE_TRADING: "1"` to the environment of
the engine step in `engine-mt5.yml`. Remove it to lock again.

## Paper plan

1. At least 4 weeks and 60 closed demo trades.
2. Pass: average above +0.05R after costs, profit factor above 1.15, drawdown below 10%, no unexplained execution failure.
3. A watched scalping setup needs 100 closed observations and the same numbers, then a new study, before `trade`.
4. Only then is the owner asked about real money. If it fails, real trading stays locked.

## Rollback

Both repos have the branch `backup/2026-12-23-pre-reengineering`. To go back, in each repo:
`git checkout main && git fetch origin backup/2026-12-23-pre-reengineering && git checkout FETCH_HEAD -- aurivex && git commit -m "Roll back" && git push`.
Careful: this also removes the real-money lock, so turn «تنفيذ تلقائي» off in the app first.
The new files (`scalper.py`, `scalprules.py`, `riskengine.py`, `forensics.py`) then stay unused.

## Checks

`python -m pytest -q tests` with a fresh database file (a reused one keeps rows from the last run).
Diagnosis without private data: run the workflow "Robot diagnosis" and read its log.
