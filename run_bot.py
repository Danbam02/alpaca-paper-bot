import argparse
import logging
import time
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

import config
from shield import Shield
from strategy import DonchianBreakoutStrategy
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


def run_cycle(client: TradingClient, shield: Shield, strategy: DonchianBreakoutStrategy) -> None:
    clock = client.get_clock()

    open_positions = client.get_all_positions()
    open_map = {pos.symbol: pos for pos in open_positions}

    watchlist = [(sym, True) for sym in config.CRYPTO_SYMBOLS]
    if clock.is_open:
        watchlist.extend((sym, False) for sym in config.STOCK_SYMBOLS)
    else:
        logger.info("US Stock market closed; scanning crypto only.")

    for symbol, is_crypto in watchlist:
        res = strategy.evaluate(symbol, is_crypto)
        signal = res["signal"]
        price = res["price"]
        atr = res.get("atr", 0.0)
        reason = res["reason"]
        logger.info("%-8s | %-4s | price=%10.4g | %s", symbol, signal, price, reason)

        norm_symbol = symbol.replace("/", "")
        pos_key = symbol if symbol in open_map else (norm_symbol if norm_symbol in open_map else None)

        if pos_key:
            should_stop, stop_reason = shield.check_exit_targets(open_map[pos_key], atr=atr)
            if should_stop:
                close_position(client, pos_key, stop_reason)
                continue
            if signal == "SELL":
                close_position(client, pos_key, reason)
                continue

        if signal == "BUY" and not pos_key:
            allowed, gate_reason = shield.can_open_trade(symbol)
            if not allowed:
                logger.warning("Shield blocked %s BUY: %s", symbol, gate_reason)
                continue

            qty = shield.calculate_qty(price, is_crypto)
            if qty <= 0:
                logger.warning("Calculated qty=0 for %s, skipping", symbol)
                continue

            tif = TimeInForce.GTC if is_crypto else TimeInForce.DAY
            order_req = MarketOrderRequest(
                symbol=symbol,
                qty=qty,
                side=OrderSide.BUY,
                time_in_force=tif,
            )
            try:
                order = client.submit_order(order_data=order_req)
                logger.info("BUY SUBMITTED %s qty=%s | id=%s", symbol, qty, order.id)
                log_trade(symbol, "BUY", qty, price, str(order.id), reason)
            except Exception as e:
                logger.error("Order failed for %s: %s", symbol, e)


def main():
    parser = argparse.ArgumentParser(description="Standalone Alpaca Paper Trading Bot")
    parser.add_argument("--once", action="store_true", help="Run a single scan cycle and exit")
    args = parser.parse_args()

    client = TradingClient(config.API_KEY, config.API_SECRET, paper=True)
    shield = Shield(client)
    strategy = DonchianBreakoutStrategy(config.API_KEY, config.API_SECRET)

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
