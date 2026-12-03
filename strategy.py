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


class DonchianBreakoutStrategy:
    """1H Donchian(20) Breakout + ADX(14) >= 20, trailing 10H low exit."""

    def __init__(self, api_key: str, api_secret: str):
        self.stock_data = StockHistoricalDataClient(api_key, api_secret)
        self.crypto_data = CryptoHistoricalDataClient(api_key, api_secret)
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

    def evaluate(self, symbol: str, is_crypto: bool) -> dict:
        df = self.fetch_bars(symbol, is_crypto, self.tf_1h, days=10 if is_crypto else 20)
        if df.empty or len(df) < config.DONCHIAN_ENTRY + 5:
            return {"signal": "HOLD", "price": 0.0, "atr": 0.0, "reason": "Insufficient 1H bars"}

        close = df["close"]
        high_n = df["high"].rolling(config.DONCHIAN_ENTRY).max().shift(1)
        low_m = df["low"].rolling(config.DONCHIAN_EXIT).min().shift(1)
        adx = compute_adx(df, 14)
        atr = compute_atr(df, 14)

        price = float(close.iloc[-1])
        curr_high_n = float(high_n.iloc[-1])
        curr_low_m = float(low_m.iloc[-1])
        curr_adx = float(adx.iloc[-1])
        curr_atr = float(atr.iloc[-1])

        if price > curr_high_n and curr_adx >= config.ADX_MIN:
            return {
                "signal": "BUY",
                "price": price,
                "atr": curr_atr,
                "reason": f"1H Breakout > {curr_high_n:.4g} (ADX={curr_adx:.1f})",
            }

        if price < curr_low_m:
            return {
                "signal": "SELL",
                "price": price,
                "atr": curr_atr,
                "reason": f"1H Trailing Low < {curr_low_m:.4g}",
            }

        return {
            "signal": "HOLD",
            "price": price,
            "atr": curr_atr,
            "reason": f"Range [{curr_low_m:.4g} - {curr_high_n:.4g}] ADX={curr_adx:.1f}",
        }
