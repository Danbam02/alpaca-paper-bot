import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("APCA_API_KEY_ID")
API_SECRET = os.getenv("APCA_API_SECRET_KEY")

if not API_KEY or not API_SECRET:
    raise RuntimeError("Missing APCA_API_KEY_ID or APCA_API_SECRET_KEY in .env")

# Watchlist: Crypto runs 24/7; Stocks/ETFs run during US market hours
CRYPTO_SYMBOLS = ["BTC/USD", "ETH/USD", "SOL/USD"]
STOCK_SYMBOLS = [
    "SPY",   # S&P 500 Index ETF
    "QQQ",   # Nasdaq 100 Index ETF
    "IWM",   # Russell 2000 Small Cap ETF
    "AAPL",  # Apple Stock
    "TLT",   # 20+ Year US Treasury Bonds ETF
    "GLD",   # Gold ETF
    "USO",   # Oil ETF
    "UUP",   # US Dollar Index ETF (Forex proxy)
    "FXE",   # Euro ETF (Forex proxy)
]

# Strategy parameters (EMA Crossover + RSI Filter)
EMA_FAST = 9
EMA_SLOW = 21
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70.0
RSI_OVERSOLD = 30.0

# Shield (Risk Management)
MAX_DAILY_LOSS_PCT = 0.03       # Halt new trades if account drops 3% from last_equity
MAX_OPEN_POSITIONS = 4          # Max concurrent positions
ALLOCATION_PER_TRADE = 0.05     # 5% of equity per position
STOP_LOSS_PCT = 0.02            # 2% stop-loss
TAKE_PROFIT_PCT = 0.04          # 4% take-profit

# Loop interval in seconds
POLL_INTERVAL_SECONDS = 60
