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


def compute_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift(1)).abs()
    low_close = (df["low"] - df["close"].shift(1)).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    up_move = df["high"].diff()
    down_move = -df["low"].diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)

    atr = compute_atr(df, period).replace(0, float("nan"))
    plus_di = 100 * (plus_dm.ewm(alpha=1 / period, min_periods=period, adjust=False).mean() / atr)
    minus_di = 100 * (minus_dm.ewm(alpha=1 / period, min_periods=period, adjust=False).mean() / atr)

    dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, float("nan")))
    return dx.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


class EmaRsiStrategy:
    """15m EMA(9/21) + RSI(14) + ADX(14) > 22 + 1H EMA(50) trend filter + ATR stops."""

    def __init__(self, api_key: str, api_secret: str):
        self.stock_data = StockHistoricalDataClient(api_key, api_secret)
        self.crypto_data = CryptoHistoricalDataClient(api_key, api_secret)
        self.tf_15m = TimeFrame(15, TimeFrameUnit.Minute)
        self.tf_1h = TimeFrame(1, TimeFrameUnit.Hour)

    def fetch_bars(self, symbol: str, is_crypto: bool, timeframe: TimeFrame, days: int) -> pd.DataFrame:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=days)

        if is_crypto:
            req = CryptoBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=timeframe,
                start=start,
                end=end,
            )
            bars = self.crypto_data.get_crypto_bars(req).df
        else:
            req = StockBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=timeframe,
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

    def evaluate_from_dfs(self, df_15m: pd.DataFrame, df_1h: pd.DataFrame) -> dict:
        if df_15m.empty or len(df_15m) < 35 or df_1h.empty or len(df_1h) < 50:
            return {"signal": "HOLD", "price": 0.0, "atr": 0.0, "reason": "Insufficient bar data"}

        close = df_15m["close"]
        ema_fast = close.ewm(span=config.EMA_FAST, adjust=False).mean()
        ema_slow = close.ewm(span=config.EMA_SLOW, adjust=False).mean()
        rsi = compute_rsi(close, config.RSI_PERIOD)
        atr = compute_atr(df_15m, 14)
        adx = compute_adx(df_15m, 14)

        ema_1h_50 = df_1h["close"].ewm(span=50, adjust=False).mean()
        htf_bullish = float(df_1h["close"].iloc[-1]) > float(ema_1h_50.iloc[-1])

        curr_fast, prev_fast = float(ema_fast.iloc[-1]), float(ema_fast.iloc[-2])
        curr_slow, prev_slow = float(ema_slow.iloc[-1]), float(ema_slow.iloc[-2])
        curr_rsi = float(rsi.iloc[-1])
        curr_atr = float(atr.iloc[-1])
        curr_adx = float(adx.iloc[-1])
        price = float(close.iloc[-1])

        bullish_cross = prev_fast <= prev_slow and curr_fast > curr_slow
        bearish_cross = prev_fast >= prev_slow and curr_fast < curr_slow

        if bullish_cross and curr_rsi < config.RSI_OVERBOUGHT and curr_adx >= config.ADX_MIN and htf_bullish:
            return {
                "signal": "BUY",
                "price": price,
                "atr": curr_atr,
                "reason": f"EMA cross + 1H bullish, ADX={curr_adx:.1f}, RSI={curr_rsi:.1f}",
            }

        if bearish_cross or curr_rsi > config.RSI_OVERBOUGHT + 5:
            return {
                "signal": "SELL",
                "price": price,
                "atr": curr_atr,
                "reason": f"EMA bearish cross or RSI={curr_rsi:.1f} overextended",
            }

        trend = "BULL" if curr_fast > curr_slow else "BEAR"
        htf = "1H_UP" if htf_bullish else "1H_DN"
        return {
            "signal": "HOLD",
            "price": price,
            "atr": curr_atr,
            "reason": f"{trend}/{htf} ADX={curr_adx:.1f} RSI={curr_rsi:.1f}",
        }

    def evaluate(self, symbol: str, is_crypto: bool) -> dict:
        df_15m = self.fetch_bars(symbol, is_crypto, self.tf_15m, days=5 if is_crypto else 10)
        df_1h = self.fetch_bars(symbol, is_crypto, self.tf_1h, days=15 if is_crypto else 30)
        return self.evaluate_from_dfs(df_15m, df_1h)
