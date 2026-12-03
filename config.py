import os
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("APCA_API_KEY_ID")
API_SECRET = os.getenv("APCA_API_SECRET_KEY")

if not API_KEY or not API_SECRET:
    raise RuntimeError("Missing APCA_API_KEY_ID or APCA_API_SECRET_KEY in .env")

# Watchlist: Top 6 winners from 6-month 1H Donchian(20) Breakout backtest
CRYPTO_SYMBOLS = ["XRP/USD", "LINK/USD", "BTC/USD", "SOL/USD"]
STOCK_SYMBOLS = ["USO", "AMD"]

# Strategy parameters (1H Donchian Breakout + ADX)
DONCHIAN_ENTRY = 20
DONCHIAN_EXIT = 10
ADX_MIN = 20.0
ATR_SL_MULT = 2.0

# High-Risk / High-Reward Paper Sizing (Shield)
MAX_DAILY_LOSS_PCT = 0.08       # Halt new buys if equity drops 8% in a day
MAX_OPEN_POSITIONS = 5          # Max concurrent positions
ALLOCATION_PER_TRADE = 0.15     # 15% of equity per position (~$15k)
STOP_LOSS_PCT = 0.04            # Fallback 4% hard stop if ATR unavailable

# Loop interval in seconds (local mode)
POLL_INTERVAL_SECONDS = 60
