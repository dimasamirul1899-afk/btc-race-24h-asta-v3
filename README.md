# cbBTC momentum bot

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/dimasamirul1899-afk/btc-race-24h-asta-v3/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/dimasamirul1899-afk/btc-race-24h-asta-v3/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Built for the [make.fun bounty "Race a BTC trading bot live for 24 hours"](https://make.fun/bounty/btc-race-24h-20261201-1800).

Run `python3 main.py`; send one JSON bar per stdin line. Each line produces exactly one JSON response: `{"orders":[{"side":"buy","amount":100.0}]}` or `{"orders":[]}`. Amounts are USD notional. Close accepts `close`, `c`, or `price`; open accepts `open` or `o` and defaults to close. High and low default to the open/close range. Volume and timestamp are optional and ignored. A bare JSON number is also accepted. Invalid lines emit a hold and a diagnostic on stderr.

The bot starts with $1000 paper cash and uses 6/21-period EMAs, six-bar momentum and a 14-period smoothed true range. After 22 bars, entry requires the short EMA above the long EMA, positive momentum, and the smaller of momentum and three ATRs reaching 36 bps (three times the specified approximate 12 bps round trip). This also prevents range volatility alone from triggering trades on a flat market.

Risk per entry is 0.6% of equity, reduced as volatility rises. Size is risk budget divided by stop distance, capped at 95% of equity and fee-adjusted available cash. Stops use 2.5 ATR, bounded between 0.4% and 2.5%. Trend reversal, nonpositive momentum, trailing stop or entry stop triggers an exit. Losing exits start a five-bar cooldown. A drawdown exceeding 15% from peak marked equity permanently disables entries and requests liquidation.

Orders are reconciled internally at the next received open. Accounting assumes 4 bps fee, 2 bps slippage and **1 bp estimated pool impact per side**; actual impact is unspecified by the competition and can differ. Exit USD amounts use the signal close; next-open gaps can leave a residual, which subsequent exit signals sell. Orders cannot guarantee a loss cap: gaps, execution costs and next-open latency can exceed a stop or drawdown threshold. The final bar's pending order needs another bar to fill. Restarting resets state.

Run `python3 test_bot.py` for independent subprocess execution on uptrend, downtrend, flat and crash windows, plus input aliases. It prints orders and checks deterministic output, positive equity, funded buys and unleveraged positions. Uses only Python standard library, no network, clock, randomness or persistent files. All trading logic was authored in this repository.
