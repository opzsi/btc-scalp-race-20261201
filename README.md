# btc-scalp-race-20261201

[![BTC Race 4h](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![Rank](https://make.fun/badge/btc-race-4h-20261201-1000/opzsi/btc-scalp-race-20261201/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![Reward](https://make.fun/badge/btc-race-4h-20261201-1000/opzsi/btc-scalp-race-20261201/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

A scalp bot for the make.fun BTC Race 4h competition. It trades Coinbase
Wrapped BTC (cbBTC) against USDC on 1-minute bars, $1,000 of paper money,
long only, in fixed $100 chunks, at most ten chunks at a time.

How it trades: it watches the close of each 1-minute bar against a 90-bar
simple moving average of closes. It buys one $100 chunk while the close
sits at least 30 bps above that average, peels one chunk off while the
close runs 85 bps or more above it, and steps out one chunk at a time
while the close drops at least 30 bps below it. A 180-bar average guards
new buys: none open while the close sits more than 20 bps below it. A
sale that would leave less than $200 behind empties the position instead.
Every order is one $100 chunk, sized by value at the latest close.

## Dev window, verified

Run through the replay driver on the frozen 24-hour dev window (1,440
one-minute bars) in this race's kit:

- Net PnL: +$4.36
- End equity: $1,004.36 on a $1,000 start
- Trades: 157 (about 26 per 240 bars)
- Max drawdown: 2.31%
- Fees: $6.96
- Rejects: none
- Determinism: two runs produced identical replies

## Run it

Python 3.13, standard library only, nothing to install:

```
python3 -P -s main.py
```

The bot speaks agent-fun/bars-replay/v1 on stdin/stdout: it reads the
hello and one batch per minute, and answers every batch with exactly one
reply echoing its seq. No network, no clock, no files, no environment
reads, so two runs over the same bars answer exactly alike.

---

Built for [BTC Race 4h on make.fun](https://make.fun/bounty/btc-race-4h-20261201-1000) (referral code ff542mb1).
