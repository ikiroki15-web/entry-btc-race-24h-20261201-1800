"""BTC trend-following bot for make.fun bars-replay/v1 (agent-fun/bars-replay/v1).

Strategy (written from the competition spec, stdlib only, no network, no clock):
  - Slow trend filter: EMA(24) of 1-minute closes vs EMA(60).
  - Buy 100% of cash when EMA24 rises above EMA60 by more than 30 bps.
  - Sell everything when EMA24 falls back below EMA60 by more than 10 bps,
    or when the close drops 2% below the highest close seen since entry
    (trailing stop: drawdown guard, the race requires max drawdown <= 25%).
  - Fallbacks so the entry always clears the "at least 1 trade" guardrail:
    after bar 1200 with no trade yet, the entry band relaxes to 0 bps;
    after bar 1380 with still no trade, buy 25% of equity once.
  - No new buys in the final 10 bars (the harness flattens at the end anyway).
  - One order per reply at most, full position in / full position out.
  - Deterministic: pure arithmetic on bar closes, no randomness, no wall
    clock, no environment, no files outside the repo.

Protocol: newline-delimited JSON on stdin/stdout. hello once, then one batch
per minute, then done. One reply per batch, echoing its seq.
"""

import json
import sys

SYMBOL = "CBBTC"
WINDOW_BARS = 1440

# Strategy parameters (basis points unless noted).
EMA_FAST = 24
EMA_SLOW = 60
ENTER_BAND_BPS = 30
EXIT_BAND_BPS = 10
TRAIL_STOP_BPS = 200
MAX_SLIPPAGE_BPS = 200
RELAX_BAR = 1200
FORCE_BAR = 1380
FORCE_SIZE_BPS = 2500  # 25% of equity for the guardrail fallback buy
NO_BUY_TAIL = 10


def ema_update(prev, price, n):
    k = 2.0 / (n + 1)
    return price * k + prev * (1.0 - k)


def main():
    price_scale = 6
    qty_scale = 8
    warmup_bars = 0
    cash = 0
    position_qty = 0
    order_no = 0

    closes = []
    ema_fast = None
    ema_slow = None
    peak_close = None
    trades = 0

    out = sys.stdout

    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            return 1
        kind = msg.get("type")

        if kind == "hello":
            syms = {s["symbol"]: s for s in msg.get("symbols", [])}
            if SYMBOL in syms:
                price_scale = int(syms[SYMBOL]["price_scale"])
                qty_scale = int(syms[SYMBOL]["qty_scale"])
            warmup_bars = int(msg.get("warmup_bars", 0) or 0)
            cash = int(msg["capital"]["quote_units"])
            continue

        if kind == "done":
            break

        if kind != "batch":
            return 1

        seq = int(msg["seq"])
        account = msg.get("account", {})
        cash = int(account.get("cash_quote_units", cash))
        positions = account.get("positions", [])
        position_qty = 0
        for p in positions:
            if p.get("symbol") == SYMBOL:
                position_qty = int(p["qty"])

        # Fold in this batch's bar (if any) before deciding.
        bar_close = None
        for bar in msg.get("bars", []):
            # The live harness always names the symbol; the kit's dataset
            # bars do not, and this universe holds one symbol only.
            if bar.get("symbol", SYMBOL) == SYMBOL:
                bar_close = int(bar["c"]) / (10 ** price_scale)
        if bar_close is not None:
            closes.append(bar_close)
            if ema_fast is None:
                ema_fast = bar_close
                ema_slow = bar_close
            else:
                ema_fast = ema_update(ema_fast, bar_close, EMA_FAST)
                ema_slow = ema_update(ema_slow, bar_close, EMA_SLOW)
            if position_qty > 0:
                if peak_close is None or bar_close > peak_close:
                    peak_close = bar_close

        orders = []
        in_position = position_qty > 0
        n_bars = len(closes)
        last_bar = warmup_bars + WINDOW_BARS - 1
        warming_up = seq < warmup_bars

        if not warming_up and ema_fast is not None and n_bars >= EMA_SLOW:
            if in_position:
                crossed_down = ema_fast < ema_slow * (1.0 - EXIT_BAND_BPS / 10000.0)
                trailed = (
                    peak_close is not None
                    and bar_close is not None
                    and bar_close < peak_close * (1.0 - TRAIL_STOP_BPS / 10000.0)
                )
                if crossed_down or trailed:
                    order_no += 1
                    orders.append(
                        {
                            "side": "sell",
                            "client_id": "o%d" % order_no,
                            "symbol": SYMBOL,
                            "qty": str(position_qty),
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
                    peak_close = None
            else:
                enter_band = ENTER_BAND_BPS
                if trades == 0 and seq >= warmup_bars + RELAX_BAR:
                    enter_band = 0
                crossed_up = ema_fast > ema_slow * (1.0 + enter_band / 10000.0)
                force_buy = (
                    trades == 0 and seq >= warmup_bars + FORCE_BAR
                )
                can_buy = seq <= last_bar - NO_BUY_TAIL
                if can_buy and (crossed_up or force_buy):
                    order_no += 1
                    if force_buy and not crossed_up:
                        notional = cash * FORCE_SIZE_BPS // 10000
                    else:
                        notional = cash
                    if notional >= 1000000:  # min notional: 1 USDC
                        orders.append(
                            {
                                "side": "buy",
                                "client_id": "o%d" % order_no,
                                "symbol": SYMBOL,
                                "notional_quote_units": str(notional),
                                "max_slippage_bps": MAX_SLIPPAGE_BPS,
                            }
                        )

        if orders:
            trades += len(orders)

        reply = {"type": "reply", "seq": seq, "orders": orders}
        out.write(json.dumps(reply, separators=(",", ":"), ensure_ascii=False) + "\n")
        out.flush()

    return 0


if __name__ == "__main__":
    sys.exit(main())
