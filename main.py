"""BTC scalp race bot: slow-regime rider with staged $100 chunks.

Design, in words. The dev window is a quiet, flat pool market: a typical
1-minute move is about 2 bps while a full-size round trip costs about
26 bps, so 1-minute scalping and fast EMA crosses only bleed fees. The
money in the window is in slow drifts that last hours, so this bot rides
a slow regime instead of chasing minutes:

- It tracks the 90-bar simple moving average of closes. It only buys
  while the latest close sits at least 30 bps above that average, and it
  sells while the close sits at least 30 bps below it. The 30 bps band
  each way keeps it from flipping on flat-bar noise: on the 1 Dec dev
  window the narrower 10 bps band churned 320 trades to a $12.87 loss,
  while the 30 bps band ends the same window $5.05 up.
- Once 180 bars of history exist, it adds a slow filter: it only opens
  new buys while the close is no more than 20 bps below the 180-bar
  average, so it does not keep buying into a deep downtrend.
- While the close runs 85 bps or more above the 90-bar average it trims
  one chunk, and it rebuilds that chunk on the next bars while the
  regime is still long. That trim-and-rebuild cycle is what keeps the
  trade count up without ever flipping the regime.
- Every order is one $100 chunk, at most ten chunks, so at most $1,000
  is ever held. Small chunks keep price impact near 1.6 bps a leg
  instead of about 16 bps at full size, which is what makes the
  round trip affordable at all.
- A sell always empties the position when what is left would be worth
  less than $200, so no dust is ever stranded below the $100 minimum
  notional.

All arithmetic is integer, there is no randomness, no clock, no network
and no file access. Two runs on the same data give identical replies.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"
CHUNK = 100_000_000  # 100 USDC, in micro-USDC
MAX_CHUNKS = 10
FAST_N = 90
SLOW_N = 180
ENTRY_BPS = 30
EXIT_BPS = 30
TRIM_BPS = 85
SLOW_GATE_BPS = 20
MAX_SLIP_BPS = 100

closes = []
entries = []  # [fill price, qty] per open chunk, oldest first


def _sma(values, n):
    if len(values) < n:
        return None
    return sum(values[-n:]) // n


def _dev_bps(close, avg):
    # Deviation in bps, truncated toward zero: a -9.5 bps move must not
    # read as -10, or the exit fires a bar early on a rounding artefact.
    diff = (close - avg) * 10_000
    if diff >= 0:
        return diff // avg
    return -((-diff) // avg)


def _chunk_qty(close):
    # Quantity worth CHUNK at the latest close, rounded up so the sell
    # is never below the minimum notional. qty_scale 8, price_scale 5,
    # quote_scale 6: qty = amount * 10^(8+5) / (price * 10^6).
    return CHUNK * 10 ** 13 // (close * 10 ** 6) + 1


def _sell_order(state, qty):
    held = state.positions.get(SYMBOL)
    if held is None or held.qty <= 0:
        return None
    value = state.value(SYMBOL, held.qty)
    if value < 2 * CHUNK:
        sell_qty = held.qty
    else:
        sell_qty = _chunk_qty(state.close(SYMBOL))
        if sell_qty >= held.qty:
            sell_qty = held.qty
    return {
        "side": "sell",
        "symbol": SYMBOL,
        "qty": sell_qty,
        "max_slippage_bps": MAX_SLIP_BPS,
    }


def _apply_fills(batch):
    for fill in batch.get("fills", []):
        if fill.get("status") != "filled":
            continue
        if fill.get("symbol") != SYMBOL:
            continue
        qty = int(fill["qty"])
        price = int(fill["price"])
        if fill["side"] == "buy":
            entries.append([price, qty])
        else:
            left = qty
            while left > 0 and entries:
                take = min(entries[0][1], left)
                entries[0][1] -= take
                left -= take
                if entries[0][1] <= 0:
                    entries.pop(0)


def on_batch(state, batch):
    _apply_fills(batch)
    close = state.close(SYMBOL)
    if close is None:
        return []
    closes.append(close)
    fast = _sma(closes, FAST_N)
    if fast is None:
        return []
    dev_fast = _dev_bps(close, fast)
    held = state.positions.get(SYMBOL)
    qty = held.qty if held is not None else 0
    if qty > 0:
        if dev_fast <= -EXIT_BPS or dev_fast >= TRIM_BPS:
            order = _sell_order(state, qty)
            if order is not None:
                return [order]
    if dev_fast > ENTRY_BPS and len(entries) < MAX_CHUNKS and state.cash >= CHUNK:
        slow = _sma(closes, SLOW_N)
        if slow is None or close >= slow * (10_000 - SLOW_GATE_BPS) // 10_000:
            return [
                {
                    "side": "buy",
                    "symbol": SYMBOL,
                    "notional_quote_units": CHUNK,
                    "max_slippage_bps": MAX_SLIP_BPS,
                }
            ]
    return []


makefun_bars.run(on_batch)
