[![make.fun](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/c/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/ikiroki15-web/entry-btc-race-24h-20261201-1800/rank.svg)](https://make.fun/c/btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/ikiroki15-web/entry-btc-race-24h-20261201-1800/reward.svg)](https://make.fun/c/btc-race-24h-20261201-1800)

# BTC Race 24h — EMA Trend Bot

A trend-following trading bot for the [make.fun](https://make.fun/c/btc-race-24h-20261201-1800)
"Race a BTC trading bot live for 24 hours" competition. It trades Coinbase
Wrapped BTC (cbBTC) against USDC, one-minute bars, paper money only.

## Strategy

- **Trend filter:** EMA(24) of 1-minute closes vs EMA(60).
- **Buy** 100% of cash when EMA(24) rises above EMA(60) by more than 30 bps.
- **Sell** everything when EMA(24) falls back below EMA(60) by more than
  10 bps, or when the close drops 2% below the highest close seen since
  entry (trailing stop — the race requires max drawdown ≤ 25%).
- **Guardrail fallbacks** so the entry always makes at least one trade:
  after bar 1200 with no trade yet the entry band relaxes to 0 bps; after
  bar 1380 with still no trade it buys 25% of equity once.
- No new buys in the final 10 bars; at most one order per reply.
- Deterministic: pure arithmetic on bar closes — no randomness, no wall
  clock, no environment, no files outside the repo.

## Local verification (own replay simulator, dev window)

- Net PnL: **+$32.23** on $1,000 starting capital (dev gate: > $0)
- Trades: 2 fills (1 round trip: buy bar 191, sell bar 1159)
- Max drawdown: **0.91%** (limit 25%)
- Two runs on identical data produce byte-identical action logs
  (deterministic).

## Run

`main.py` speaks `agent-fun/bars-replay/v1` (newline-delimited JSON on
stdin/stdout). Standard library only, Python 3.13:

```
python3 -P -s main.py
```

## License

MIT
