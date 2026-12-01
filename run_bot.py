import argparse
import logging
import time
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest, TakeProfitRequest, StopLossRequest
from alpaca.trading.enums import OrderSide, TimeInForce, OrderClass

import config
from shield import Shield
from strategy import EmaRsiStrategy
from journal import log_trade

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("runner")


def close_position(client: TradingClient, symbol: str, reason: str) -> None:
    try:
        order = client.close_position(symbol)
        logger.info("CLOSED %s | reason=%s | order_id=%s", symbol, reason, order.id)
        log_trade(symbol, "CLOSE", float(order.qty or 0), 0.0, str(order.id), reason)
    except Exception as e:
        logger.error("Failed to close %s: %s", symbol, e)


def run_cycle(client: TradingClient, shield: Shield, strategy: EmaRsiStrategy) -> None:
    clock = client.get_clock()

    # 1. Monitor open positions for fallback stop-loss / take-profit (especially crypto)
    open_positions = client.get_all_positions()
    open_map = {}
    for pos in open_positions:
        open_map[pos.symbol] = pos
        should_exit, reason = shield.check_exit_targets(pos)
        if should_exit:
            close_position(client, pos.symbol, reason)

    # 2. Build active watchlist (crypto 24/7 + stocks if market open)
    watchlist = [(sym, True) for sym in config.CRYPTO_SYMBOLS]
    if clock.is_open:
        watchlist.extend((sym, False) for sym in config.STOCK_SYMBOLS)
    else:
        logger.info("US Stock market closed; scanning crypto only.")

    # 3. Evaluate signals
    for symbol, is_crypto in watchlist:
        res = strategy.evaluate(symbol, is_crypto)
        signal = res["signal"]
        price = res["price"]
        atr = res.get("atr", 0.0)
        reason = res["reason"]
        logger.info("%-8s | %-4s | price=%10.2f | %s", symbol, signal, price, reason)

        norm_symbol = symbol.replace("/", "")
        has_position = symbol in open_map or norm_symbol in open_map

        if signal == "BUY" and not has_position:
            allowed, gate_reason = shield.can_open_trade(symbol)
            if not allowed:
                logger.warning("Shield blocked %s BUY: %s", symbol, gate_reason)
                continue

            qty = shield.calculate_qty(price, is_crypto)
            if qty <= 0:
                logger.warning("Calculated qty=0 for %s, skipping", symbol)
                continue

            if is_crypto:
                order_req = MarketOrderRequest(
                    symbol=symbol,
                    qty=qty,
                    side=OrderSide.BUY,
                    time_in_force=TimeInForce.GTC,
                )
            else:
                sl_dist = atr * config.ATR_SL_MULT if atr > 0 else price * config.STOP_LOSS_PCT
                tp_dist = atr * config.ATR_TP_MULT if atr > 0 else price * config.TAKE_PROFIT_PCT
                sl_price = round(price - sl_dist, 2)
                tp_price = round(price + tp_dist, 2)
                order_req = MarketOrderRequest(
                    symbol=symbol,
                    qty=qty,
                    side=OrderSide.BUY,
                    time_in_force=TimeInForce.DAY,
                    order_class=OrderClass.BRACKET,
                    take_profit=TakeProfitRequest(limit_price=tp_price),
                    stop_loss=StopLossRequest(stop_price=sl_price),
                )

            try:
                order = client.submit_order(order_data=order_req)
                logger.info("BUY SUBMITTED %s qty=%s | id=%s", symbol, qty, order.id)
                log_trade(symbol, "BUY", qty, price, str(order.id), reason)
            except Exception as e:
                logger.error("Order failed for %s: %s", symbol, e)

        elif signal == "SELL" and has_position:
            pos_symbol = symbol if symbol in open_map else norm_symbol
            close_position(client, pos_symbol, reason)


def main():
    parser = argparse.ArgumentParser(description="Standalone Alpaca Paper Trading Bot")
    parser.add_argument("--once", action="store_true", help="Run a single scan cycle and exit")
    args = parser.parse_args()

    client = TradingClient(config.API_KEY, config.API_SECRET, paper=True)
    shield = Shield(client)
    strategy = EmaRsiStrategy(config.API_KEY, config.API_SECRET)

    logger.info("Bot started (paper=True). Crypto=%s Stocks=%s", config.CRYPTO_SYMBOLS, config.STOCK_SYMBOLS)

    if args.once:
        run_cycle(client, shield, strategy)
        return

    while True:
        try:
            run_cycle(client, shield, strategy)
        except Exception as e:
            logger.exception("Cycle error: %s", e)
        time.sleep(config.POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
