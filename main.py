"""Two-tier long-only scalp bot for the make.fun BTC 1-minute race.

Trades cbBTC/USDC on 1-minute bars, starting from 1,000 USDC of paper money.
One open position at a time; every order fills at the next bar's open, so all
decisions are made on closed bars only. All arithmetic is integer and the bot
reads no clock, no randomness and no environment: two runs on the same bars
produce byte-identical replies.

The strategy has two legs that share the single position slot:

* Rider (big leg): when the close has risen at least 20 bps over the last
  5 bars, buy $250. The leg rides the move and exits at +120 bps, at -80 bps,
  after 90 bars, or when the close pulls back 25 bps from the best close
  seen since entry (trailing exit, only while in profit).
* Filler (small leg): when flat and the close sits at least 16 bps below
  its 10-bar mean while still above its 60-bar mean -- a dip inside an
  uptrend -- buy $100. The leg exits at +30 bps, at -25 bps, or after
  15 bars.

The rider is where the money comes from: on the published dev window it
catches the occasional 100+ bps leg. The filler keeps the bot trading in
quiet stretches (the race window needs at least 20 trades) at small size,
so its round trips cost little when they do not work out.

Costs: every fill pays 4 bps in fees plus 2 bps of modelled slippage and a
constant-product price impact against the bar's open depth, so a round trip
costs roughly 15 bps at $100 and 19 bps at $250. Both legs are sized so
their targets clear that cost with room to spare.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

BPS = 10_000
SYMBOL = "CBBTC"
MIN_NOTIONAL = 100_000_000  # $100, the smallest buy the replay accepts
MAX_SLIPPAGE_BPS = 150

# Rider leg: momentum entry, wide exits.
MOM_N = 5
MOM_BPS = 20
BIG_SIZE = 250_000_000  # $250 in quote units
BIG_TP_BPS = 120
BIG_SL_BPS = 80
BIG_TIME_BARS = 90
BIG_TRAIL_BPS = 25

# Filler leg: dip entry inside an uptrend, tight exits.
SMA_FAST_N = 10
SMA_SLOW_N = 60
DIP_BPS = 16
SMALL_SIZE = 100_000_000  # $100 in quote units
SMALL_TP_BPS = 30
SMALL_SL_BPS = 25
SMALL_TIME_BARS = 15

# --- run state (all plain ints / lists: deterministic, no hashing order) ---
_closes = []        # closes seen so far, oldest first
_sum_fast = 0       # running sum of the last SMA_FAST_N closes
_sum_slow = 0       # running sum of the last SMA_SLOW_N closes
_entry_price = 0    # fill price of the open position, 0 when flat
_entry_tier = ""    # "big" or "small" for the open position
_hold_bars = 0      # bars held (1 on the bar the buy fill arrives)
_best_close = 0     # best close seen since entry (trailing stop reference)
_sell_reasons = {}  # client_id -> exit reason, for the stderr exit log


def _note_bar(close):
    """Fold one closed bar into the price history and the running sums."""
    global _sum_fast, _sum_slow
    _closes.append(close)
    _sum_fast += close
    if len(_closes) > SMA_FAST_N:
        _sum_fast -= _closes[-SMA_FAST_N - 1]
    _sum_slow += close
    if len(_closes) > SMA_SLOW_N:
        _sum_slow -= _closes[-SMA_SLOW_N - 1]


def _apply_fills(fills):
    """Fold this batch's fills into the run state (entry facts, exit log)."""
    global _entry_price, _entry_tier, _hold_bars, _best_close
    for fill in fills:
        if fill.get("symbol") != SYMBOL:
            continue
        if fill.get("status") != "filled":
            continue
        if fill.get("side") == "buy":
            _entry_price = int(fill["price"])
            _entry_tier = "big" if fill["client_id"].startswith("B") else "small"
            _hold_bars = 0
            _best_close = _entry_price
        elif fill.get("side") == "sell":
            reason = _sell_reasons.pop(fill["client_id"], "?")
            sys.stderr.write("exit %s\n" % reason)
            sys.stderr.flush()
            _entry_price = 0
            _entry_tier = ""
            _hold_bars = 0
            _best_close = 0


def _buy_order(seq, tier, cash):
    """A buy of the tier's size (capped by cash), or None if too small."""
    size = BIG_SIZE if tier == "big" else SMALL_SIZE
    notional = cash if cash < size else size
    if notional < MIN_NOTIONAL:
        return None
    prefix = "B" if tier == "big" else "S"
    return {
        "side": "buy",
        "symbol": SYMBOL,
        "notional_quote_units": notional,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
        "client_id": "%s%d" % (prefix, seq),
    }


def on_batch(state, batch):
    """Decide this batch's orders from the closed bar it carries."""
    global _hold_bars, _best_close, _entry_price
    _apply_fills(batch.get("fills", []))
    close = None
    for bar in batch.get("bars", []):
        if bar.get("symbol") == SYMBOL:
            close = int(bar["c"])
    if close is None:
        return []
    _note_bar(close)
    if state.warming_up:
        return []

    holding = state.positions.get(SYMBOL)
    qty = holding.qty if holding is not None else 0
    if qty > 0:
        if _entry_price <= 0:
            # Defensive fallback (a fill always precedes the position in
            # practice): use the current close as the reference price.
            _entry_price = close
            _best_close = close
        _hold_bars += 1
        if close > _best_close:
            _best_close = close
        up = (close - _entry_price) * BPS // _entry_price
        if _entry_tier == "big":
            tp, sl, limit, trail = BIG_TP_BPS, BIG_SL_BPS, BIG_TIME_BARS, BIG_TRAIL_BPS
        else:
            tp, sl, limit, trail = SMALL_TP_BPS, SMALL_SL_BPS, SMALL_TIME_BARS, 0
        reason = None
        if up >= tp:
            reason = "tp"
        elif up <= -sl:
            reason = "sl"
        elif _hold_bars >= limit:
            reason = "time"
        elif trail and up > 0:
            pullback = (_best_close - close) * BPS // _best_close
            if pullback >= trail:
                reason = "trail"
        if reason is None:
            return []
        cid = "x%d" % state.seq
        _sell_reasons[cid] = reason
        return [{
            "side": "sell",
            "symbol": SYMBOL,
            "qty": qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
            "client_id": cid,
        }]

    # Flat: rider first, filler second.
    if len(_closes) >= MOM_N + 1:
        ret5 = (close - _closes[-MOM_N - 1]) * BPS // _closes[-MOM_N - 1]
        if ret5 >= MOM_BPS:
            order = _buy_order(state.seq, "big", state.cash)
            return [order] if order is not None else []
    if len(_closes) >= SMA_SLOW_N:
        mean_fast = _sum_fast // SMA_FAST_N
        mean_slow = _sum_slow // SMA_SLOW_N
        dip = (mean_fast - close) * BPS // mean_fast
        if dip >= DIP_BPS and close >= mean_slow:
            order = _buy_order(state.seq, "small", state.cash)
            return [order] if order is not None else []
    return []


makefun_bars.run(on_batch)
