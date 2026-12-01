import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("APCA_API_KEY_ID")
API_SECRET = os.getenv("APCA_API_SECRET_KEY")

if not API_KEY or not API_SECRET:
    raise RuntimeError("Missing APCA_API_KEY_ID or APCA_API_SECRET_KEY in .env")

# Watchlist: Filtered by 6-month backtest (dropped negative-expectancy symbols)
CRYPTO_SYMBOLS = ["BTC/USD", "ETH/USD"]
STOCK_SYMBOLS = [
    "USO",   # Oil ETF (PF 1.48 in 6-month backtest)
]

# Strategy parameters (EMA Crossover + RSI + ADX + 1H EMA50)
EMA_FAST = 9
EMA_SLOW = 21
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70.0
RSI_OVERSOLD = 30.0
ADX_MIN = 22.0
ATR_SL_MULT = 1.5
ATR_TP_MULT = 3.0

# Shield (Risk Management)
MAX_DAILY_LOSS_PCT = 0.03       # Halt new trades if account drops 3% from last_equity
MAX_OPEN_POSITIONS = 4          # Max concurrent positions
ALLOCATION_PER_TRADE = 0.05     # 5% of equity per position
STOP_LOSS_PCT = 0.02            # 2% stop-loss
TAKE_PROFIT_PCT = 0.04          # 4% take-profit

# Loop interval in seconds
POLL_INTERVAL_SECONDS = 60
