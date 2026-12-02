#!/usr/bin/env python3
"""cbBTC scalp bot for the make.fun BTC race on 1-minute bars.

The bot watches the close of each 1-minute bar against two plain averages
of past closes and trades in fixed $100 chunks, at most ten chunks at a
time. A chunk is $100 of value: a buy spends $100, a sell hands over
$100 worth of the asset at the latest close. The bot buys a chunk while
the close rides clearly above the fast average, peels one chunk off while
the close runs far above it, and steps out a chunk at a time when the
close drops clearly below it. A slow average acts as a guard: no new
chunk opens while the close sits too far under it. A sale that would
leave less than $200 behind empties the book instead.

Everything is integer math on the raw protocol units. The bot keeps no
clock, opens no files, touches no network, and reads nothing from the
environment, so two runs over the same bars answer exactly alike.

Protocol: agent-fun/bars-replay/v1, newline-delimited JSON on stdin and
stdout. One reply per batch, echoing its seq.
"""

import json
import sys

SYMBOL = "CBBTC"

# Chunks and sizes, in micro-USDC (6 decimals).
CHUNK = 100_000_000         # one $100 chunk per order
MAX_CHUNKS = 10             # at most ten chunks held at once
MIN_LEFTOVER = 200_000_000  # a sale that would leave less behind empties the book

# Averages, in bars of closes.
FAST_BARS = 90
SLOW_BARS = 180

# Triggers, in basis points against the fast average.
GO_LONG_BPS = 30            # close this far above the fast average: buy a chunk
GO_FLAT_BPS = -30           # close this far below it: sell a chunk
PEEL_BPS = 85               # close this far above it: peel one chunk off

# Guard: never open while the close is further than this below the slow average.
SLOW_FLOOR_BPS = -20

# How far the next bar's open may sit from the latest close before the
# replay refuses the order. Typical 1-minute moves here are about 2 bps,
# so 300 bps is generous headroom, not a trading signal.
SLIP_BPS = 300

# Scales from hello: price has 5 decimals, quantity 8, USDC 6.
PRICE_SCALE = 5
QTY_SCALE = 8
QUOTE_SCALE = 6


def worth(qty, price):
    """Micro-USDC value of qty units at price, truncated."""
    return qty * price * 10 ** QUOTE_SCALE // 10 ** (QTY_SCALE + PRICE_SCALE)


def chunk_qty(price):
    """Units of the asset worth one $100 chunk at price, rounded up so the
    sale is never a hair under the $100 minimum notional."""
    return -(-CHUNK * 10 ** (QTY_SCALE + PRICE_SCALE - QUOTE_SCALE) // price)


def gap_bps(price, average):
    """How far price sits from average, in basis points."""
    return (price - average) * 10000 // average


def main():
    closes = []      # closes seen so far, oldest first
    chunks = 0       # $100 chunks currently held, counted from fills
    held = 0         # total qty held, from the account in each batch
    cash = 0         # micro-USDC on hand, from the account in each batch
    counter = 0      # client id counter, so no id is ever reused

    out = sys.stdout
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")

        if kind == "hello":
            cash = int(msg["capital"]["quote_units"])
            continue
        if kind == "done":
            break
        if kind != "batch":
            continue

        seq = msg["seq"]
        account = msg["account"]
        cash = int(account["cash_quote_units"])
        held = 0
        for pos in account["positions"]:
            if pos["symbol"] == SYMBOL:
                held = int(pos["qty"])

        # Fold in the fills this batch reports, so the chunk count tracks
        # what actually filled: a buy adds one chunk, a sale takes one
        # away, and an empty book resets the count.
        for fill in msg["fills"]:
            if fill["status"] != "filled" or fill["symbol"] != SYMBOL:
                continue
            if fill["side"] == "buy":
                chunks += 1
            elif held == 0:
                chunks = 0
            else:
                chunks -= 1

        # Find this batch's bar for our symbol; a minute with no bar
        # means no decision this round.
        bar = None
        for candidate in msg["bars"]:
            if candidate["symbol"] == SYMBOL:
                bar = candidate
                break
        orders = []
        if bar is not None:
            close = int(bar["c"])
            closes.append(close)

            if len(closes) >= FAST_BARS:
                fast = sum(closes[-FAST_BARS:]) // FAST_BARS
                gap = gap_bps(close, fast)

                # One chunk out: $100 worth at the latest close, or the
                # whole book when the tail left behind would be too small
                # to trade on its own.
                def one_chunk_out():
                    qty = chunk_qty(close)
                    if qty >= held or worth(held, close) - CHUNK < MIN_LEFTOVER:
                        return held
                    return qty

                if chunks and gap <= GO_FLAT_BPS:
                    # Regime flipped down: step out one chunk.
                    counter += 1
                    orders.append({
                        "side": "sell",
                        "client_id": "o%d" % counter,
                        "symbol": SYMBOL,
                        "qty": str(one_chunk_out()),
                        "max_slippage_bps": SLIP_BPS,
                    })
                elif chunks and gap >= PEEL_BPS:
                    # Running hot: peel one chunk off the top.
                    counter += 1
                    orders.append({
                        "side": "sell",
                        "client_id": "o%d" % counter,
                        "symbol": SYMBOL,
                        "qty": str(one_chunk_out()),
                        "max_slippage_bps": SLIP_BPS,
                    })
                elif gap >= GO_LONG_BPS and chunks < MAX_CHUNKS and cash >= CHUNK:
                    # Riding above the fast average: add one chunk, as
                    # long as the slow average does not veto the open.
                    slow_ok = True
                    if len(closes) >= SLOW_BARS:
                        slow = sum(closes[-SLOW_BARS:]) // SLOW_BARS
                        slow_ok = gap_bps(close, slow) >= SLOW_FLOOR_BPS
                    if slow_ok:
                        counter += 1
                        orders.append({
                            "side": "buy",
                            "client_id": "o%d" % counter,
                            "symbol": SYMBOL,
                            "notional_quote_units": str(CHUNK),
                            "max_slippage_bps": SLIP_BPS,
                        })

        out.write(json.dumps(
            {"type": "reply", "seq": seq, "orders": orders},
            separators=(",", ":"),
        ) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
