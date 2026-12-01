import pandas as pd
import config
from strategy import EmaRsiStrategy, compute_rsi, compute_atr, compute_adx


def backtest_symbol(strategy: EmaRsiStrategy, symbol: str, is_crypto: bool, days: int = 180, fee_pct: float = 0.001) -> dict:
    df_15m = strategy.fetch_bars(symbol, is_crypto, strategy.tf_15m, days=days)
    df_1h = strategy.fetch_bars(symbol, is_crypto, strategy.tf_1h, days=days + 15)

    if df_15m.empty or len(df_15m) < 60 or df_1h.empty or len(df_1h) < 50:
        return {"symbol": symbol, "trades": 0, "win_rate": 0.0, "profit_factor": 0.0, "net_pct": 0.0}

    close = df_15m["close"]
    ema_fast = close.ewm(span=config.EMA_FAST, adjust=False).mean()
    ema_slow = close.ewm(span=config.EMA_SLOW, adjust=False).mean()
    rsi = compute_rsi(close, config.RSI_PERIOD)
    atr = compute_atr(df_15m, 14)
    adx = compute_adx(df_15m, 14)

    ema_1h_50 = df_1h["close"].ewm(span=50, adjust=False).mean()
    htf_series = (df_1h["close"] > ema_1h_50).reindex(df_15m.index, method="ffill").fillna(False)

    in_pos = False
    entry_price = 0.0
    sl_price = 0.0
    tp_price = 0.0
    returns = []

    for i in range(50, len(df_15m)):
        price = float(close.iloc[i])
        high = float(df_15m["high"].iloc[i])
        low = float(df_15m["low"].iloc[i])

        if in_pos:
            if low <= sl_price:
                ret = (sl_price - entry_price) / entry_price - 2 * fee_pct
                returns.append(ret)
                in_pos = False
                continue
            if high >= tp_price:
                ret = (tp_price - entry_price) / entry_price - 2 * fee_pct
                returns.append(ret)
                in_pos = False
                continue

            bear_cross = float(ema_fast.iloc[i - 1]) >= float(ema_slow.iloc[i - 1]) and float(ema_fast.iloc[i]) < float(ema_slow.iloc[i])
            if bear_cross or float(rsi.iloc[i]) > config.RSI_OVERBOUGHT + 5:
                ret = (price - entry_price) / entry_price - 2 * fee_pct
                returns.append(ret)
                in_pos = False
                continue
        else:
            bull_cross = float(ema_fast.iloc[i - 1]) <= float(ema_slow.iloc[i - 1]) and float(ema_fast.iloc[i]) > float(ema_slow.iloc[i])
            if bull_cross and float(rsi.iloc[i]) < config.RSI_OVERBOUGHT and float(adx.iloc[i]) >= config.ADX_MIN and bool(htf_series.iloc[i]):
                curr_atr = float(atr.iloc[i])
                if curr_atr <= 0:
                    continue
                in_pos = True
                entry_price = price
                sl_price = price - curr_atr * config.ATR_SL_MULT
                tp_price = price + curr_atr * config.ATR_TP_MULT

    if not returns:
        return {"symbol": symbol, "trades": 0, "win_rate": 0.0, "profit_factor": 0.0, "net_pct": 0.0}

    wins = [r for r in returns if r > 0]
    losses = [abs(r) for r in returns if r <= 0]
    win_rate = len(wins) / len(returns) * 100
    gross_win = sum(wins)
    gross_loss = sum(losses)
    pf = (gross_win / gross_loss) if gross_loss > 0 else float("inf")
    net_pct = sum(returns) * 100

    return {
        "symbol": symbol,
        "trades": len(returns),
        "win_rate": round(win_rate, 1),
        "profit_factor": round(pf, 2),
        "net_pct": round(net_pct, 2),
    }


def main():
    strategy = EmaRsiStrategy(config.API_KEY, config.API_SECRET)
    watchlist = [(s, True) for s in config.CRYPTO_SYMBOLS] + [(s, False) for s in config.STOCK_SYMBOLS]

    print(f"{'Symbol':<10} | {'Trades':>6} | {'Win%':>6} | {'PF':>6} | {'Net%':>8}")
    print("-" * 48)
    for symbol, is_crypto in watchlist:
        res = backtest_symbol(strategy, symbol, is_crypto, days=180)
        print(f"{res['symbol']:<10} | {res['trades']:>6} | {res['win_rate']:>5.1f}% | {res['profit_factor']:>6.2f} | {res['net_pct']:>+7.2f}%")


if __name__ == "__main__":
    main()
