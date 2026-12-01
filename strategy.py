from datetime import datetime, timedelta, timezone
import pandas as pd
from alpaca.data.historical import StockHistoricalDataClient, CryptoHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
import config


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    return 100 - (100 / (1 + rs))


class EmaRsiStrategy:
    """EMA(9/21) crossover with RSI(14) confirmation on 15-minute bars."""

    def __init__(self, api_key: str, api_secret: str):
        self.stock_data = StockHistoricalDataClient(api_key, api_secret)
        self.crypto_data = CryptoHistoricalDataClient(api_key, api_secret)
        self.timeframe = TimeFrame(15, TimeFrameUnit.Minute)

    def fetch_bars(self, symbol: str, is_crypto: bool) -> pd.DataFrame:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=5 if is_crypto else 10)

        if is_crypto:
            req = CryptoBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=self.timeframe,
                start=start,
                end=end,
            )
            bars = self.crypto_data.get_crypto_bars(req).df
        else:
            req = StockBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=self.timeframe,
                start=start,
                end=end,
                feed="iex",
            )
            bars = self.stock_data.get_stock_bars(req).df

        if bars.empty:
            return bars

        if isinstance(bars.index, pd.MultiIndex):
            bars = bars.xs(symbol, level="symbol")
        return bars.sort_index()

    def evaluate(self, symbol: str, is_crypto: bool) -> dict:
        df = self.fetch_bars(symbol, is_crypto)
        if df.empty or len(df) < config.EMA_SLOW + 2:
            return {"signal": "HOLD", "price": 0.0, "reason": "Insufficient bar data"}

        close = df["close"]
        ema_fast = close.ewm(span=config.EMA_FAST, adjust=False).mean()
        ema_slow = close.ewm(span=config.EMA_SLOW, adjust=False).mean()
        rsi = compute_rsi(close, config.RSI_PERIOD)

        curr_fast, prev_fast = ema_fast.iloc[-1], ema_fast.iloc[-2]
        curr_slow, prev_slow = ema_slow.iloc[-1], ema_slow.iloc[-2]
        curr_rsi = rsi.iloc[-1]
        price = float(close.iloc[-1])

        bullish_cross = prev_fast <= prev_slow and curr_fast > curr_slow
        bearish_cross = prev_fast >= prev_slow and curr_fast < curr_slow

        if bullish_cross and curr_rsi < config.RSI_OVERBOUGHT:
            return {
                "signal": "BUY",
                "price": price,
                "reason": f"EMA{config.EMA_FAST}/{config.EMA_SLOW} bullish cross, RSI={curr_rsi:.1f}",
            }

        if bearish_cross or curr_rsi > config.RSI_OVERBOUGHT + 5:
            return {
                "signal": "SELL",
                "price": price,
                "reason": f"EMA bearish cross or RSI={curr_rsi:.1f} overextended",
            }

        trend = "BULL" if curr_fast > curr_slow else "BEAR"
        return {
            "signal": "HOLD",
            "price": price,
            "reason": f"Trend={trend}, EMA{config.EMA_FAST}={curr_fast:.2f}, EMA{config.EMA_SLOW}={curr_slow:.2f}, RSI={curr_rsi:.1f}",
        }
