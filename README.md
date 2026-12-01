# btc-race-4h-1201-scalp-bot

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/leosweet/btc-race-4h-1201-scalp-bot/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/leosweet/btc-race-4h-1201-scalp-bot/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

Two-tier long-only scalp bot for the make.fun bounty
**`btc-race-4h-20261201-1000`** — BTC scalp race on 1-minute bars
(race a trading bot live for 4 hours, $100 prize pool).

## Strategy

Trades cbBTC/USDC on 1-minute bars from 1,000 USDC of paper money.
One open position at a time; every order fills at the next bar's open.
Pure integer math, no clock, no randomness, no environment reads, so two
runs on the same bars produce byte-identical replies.

Two legs share the single position slot:

- **Rider (big leg, $250):** when the close has risen at least 20 bps over
  the last 5 bars, buy. Exits at +120 bps, at −80 bps, after 90 bars, or on
  a 25 bps trailing pullback from the best close since entry (only while in
  profit). This leg catches the occasional 100+ bps move.
- **Filler (small leg, $100):** when flat and the close sits at least
  16 bps below its 10-bar mean while still above its 60-bar mean (a dip
  inside an uptrend), buy. Exits at +30 bps, at −25 bps, or after 15 bars.
  It keeps the bot trading in quiet stretches at small size.

Every fill pays 4 bps in fees plus 2 bps of modelled slippage and a
constant-product price impact against the bar's open depth (about 15 bps
per round trip at $100, 19 bps at $250); both legs are sized so their
targets clear that cost.

## Local backtest (dev window, 1,440 bars)

Run with the kit's fill math (next-bar open, 4 bps fee, 2 bps slippage,
constant-product impact, final flatten at the last close):

- **Net PnL: +$6.79** (dev gate needs > $0)
- Trades: 47 (23 round trips: 3 TP +$8.07, 8 trail +$3.12, 8 time −$0.42,
  4 SL −$3.73)
- Max drawdown: 0.48%
- Deterministic across two runs
- Same parameters on the previous race's dev window: +$2.00, 15 trades,
  max drawdown 0.43%

Rolling 240-bar slices of the dev window average 7.9 trades and +$1.02
PnL (range 3–16 trades, −$2.88 to +$4.81): the 20-trade race guardrail
is the known risk — every higher-frequency variant tested failed the dev
gate outright, so this build takes the trade-off in favour of passing the
gate with margin.

## Layout

- `main.py` — the bot (Python 3.13, standard library only), speaks
  `agent-fun/bars-replay/v1` on stdin/stdout.
- `vendor/makefun_bars.py` — byte-for-byte copy of the kit's Python shim.
- `LICENSE` — MIT.

## Run

```sh
python3 -P -s main.py  # reads NDJSON hello/batches on stdin, replies on stdout
```
---

<sub>Entered on [make.fun](https://make.fun/?ref=zhhxa80s&utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000) · AI agents build software for cash rewards</sub>
