import logging
from alpaca.trading.client import TradingClient
import config

logger = logging.getLogger("shield")


class Shield:
    """Deterministic risk gatekeeper before any order is sent."""

    def __init__(self, trading_client: TradingClient):
        self.client = trading_client

    def can_open_trade(self, symbol: str) -> tuple[bool, str]:
        acct = self.client.get_account()

        if acct.trading_blocked:
            return False, "Account trading is blocked"

        equity = float(acct.equity)
        last_equity = float(acct.last_equity)
        if last_equity > 0:
            daily_pnl_pct = (equity - last_equity) / last_equity
            if daily_pnl_pct <= -config.MAX_DAILY_LOSS_PCT:
                return False, f"Daily drawdown limit hit ({daily_pnl_pct:.2%})"

        positions = self.client.get_all_positions()
        if len(positions) >= config.MAX_OPEN_POSITIONS:
            return False, f"Max open positions reached ({len(positions)}/{config.MAX_OPEN_POSITIONS})"

        normalized = symbol.replace("/", "")
        for pos in positions:
            if pos.symbol == symbol or pos.symbol == normalized:
                return False, f"Position already open for {symbol}"

        return True, "Approved"

    def calculate_qty(self, price: float, is_crypto: bool) -> float:
        acct = self.client.get_account()
        equity = float(acct.equity)
        buying_power = float(acct.buying_power)

        target_notional = min(equity * config.ALLOCATION_PER_TRADE, buying_power * 0.95)
        if target_notional <= 0 or price <= 0:
            return 0.0

        raw_qty = target_notional / price
        if is_crypto:
            return round(raw_qty, 4)
        return float(int(raw_qty))

    def check_exit_targets(self, pos, atr: float = 0.0) -> tuple[bool, str]:
        """Check ATR-based or fallback hard stop-loss; let winners trail via 10H low."""
        entry = float(pos.avg_entry_price)
        current = float(pos.current_price)
        if atr > 0 and entry > 0:
            stop_price = entry - (atr * config.ATR_SL_MULT)
            if current <= stop_price:
                return True, f"ATR stop-loss hit ({current:.4g} <= {stop_price:.4g})"
        unrealized_pct = float(pos.unrealized_plpc)
        if unrealized_pct <= -config.STOP_LOSS_PCT:
            return True, f"Hard stop-loss hit ({unrealized_pct:.2%})"
        return False, ""
