# cbBTC momentum bot

[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/dimasamirul1899-afk/btc-race-24h-asta-v3/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/dimasamirul1899-afk/btc-race-24h-asta-v3/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

Built for the [make.fun bounty "Race a BTC trading bot live for 24 hours"](https://make.fun/bounty/btc-race-24h-20261201-1800).

Run `python3 -P -s main.py`. The bot speaks **agent-fun/bars-replay/v1**, newline-delimited JSON on stdin/stdout. The vendored SDK owns the wire; strategy logic lives in `main.py`.

The harness sends one `hello`, then minute `batch` messages, then `done`. Hello declares symbols, price/quantity scales, quote scale and capital, fees, caps, seed, and optional warmup length. There is no reply to hello or done. Each batch receives exactly one `{"type":"reply","seq":N,"orders":[]}` with its matching sequence, including during warmup. Each batch supplies bars, prior orders' fills, and the authoritative account; the bot never simulates its own balances.

Prices, quantities, and quote amounts are integer decimal strings at the scales declared in hello. Volume may be null. Buy orders contain `side`, `client_id`, `symbol`, `notional_quote_units`, and `max_slippage_bps`; sell orders replace notional with `qty`. Client IDs are unique and start with an alphanumeric character or hyphen. This bot sends at most one order per batch, uses 200 bps maximum slippage, and sells the whole reported position. Buys must reach both the runtime fee minimum and 5 USDC. Full exits may be below the minimum. Orders execute at the next bar's open; last-bar orders cannot fill. No orders are emitted while `seq < warmup_bars`.

The long-only strategy retains 6/21 EMAs, six-bar momentum, and 14-period smoothed ATR. After 22 observations, entry requires the fast EMA above the slow EMA, positive momentum, and expected movement (the smaller of momentum and three ATRs) at least three times estimated round-trip fees, slippage, and depth-based impact. Risk is 0.6% of reported equity, reduced by volatility. Position sizing divides risk by a 2.5 ATR stop bounded to 0.4%–2.5%, with a 95% equity ceiling and available cash/weight caps. All calculations use integers and runtime scales.

Trend reversal, nonpositive momentum, entry stop, or trailing stop requests a full exit. A filled losing exit starts a five-bar cooldown. A 15% peak-equity drawdown permanently blocks new entries and requests liquidation. Harness balances and fills remain authoritative, including rejected orders. Gaps and next-open execution can exceed stop thresholds. Restarting resets indicators and strategy state.

Run `python3 test_bot.py` for an interactive mock harness using the real hello/batch/done flow. It checks reply counts and sequences, valid orders, a 160-bar uptrend, flat/downtrend inactivity, a sharp crash, 30-bar warmup, fee/slippage-adjusted next-open accounting, runtime minimum and scales, and byte-identical replay under `-P -s` with `PYTHONHASHSEED=0`. The mock models 4 bps fees and 2 bps slippage; it does not reproduce constant-product pool impact or all server rejection rules. Standard library only; no network, clock, randomness, or persistent strategy files.
