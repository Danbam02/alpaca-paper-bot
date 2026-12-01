import logging
import os
from fastapi import FastAPI, HTTPException, Request
from dotenv import load_dotenv
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("alpaca-tv-bot")

WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
API_KEY = os.getenv("APCA_API_KEY_ID")
API_SECRET = os.getenv("APCA_API_SECRET_KEY")

if not API_KEY or not API_SECRET or not WEBHOOK_SECRET:
    raise RuntimeError("Missing APCA_API_KEY_ID, APCA_API_SECRET_KEY, or WEBHOOK_SECRET in .env")

trading_client = TradingClient(API_KEY, API_SECRET, paper=True)

app = FastAPI(title="TradingView -> Alpaca Paper Bot")


@app.get("/health")
async def health():
    return {"status": "ok", "paper": True}


@app.get("/account")
async def account_status():
    acct = trading_client.get_account()
    return {
        "status": acct.status,
        "cash": acct.cash,
        "buying_power": acct.buying_power,
        "equity": acct.equity,
    }


@app.post("/webhook")
async def tv_webhook(request: Request):
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if data.get("secret") != WEBHOOK_SECRET:
        logger.warning("Unauthorized webhook attempt")
        raise HTTPException(status_code=401, detail="Unauthorized")

    symbol = str(data.get("symbol", "")).strip().upper()
    side_str = str(data.get("side", "")).strip().lower()
    qty = data.get("qty", 1)

    if not symbol or side_str not in ("buy", "sell"):
        raise HTTPException(status_code=400, detail="Missing/invalid 'symbol' or 'side' (buy/sell)")

    try:
        qty = float(qty)
        if qty <= 0:
            raise ValueError
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="'qty' must be a positive number")

    side = OrderSide.BUY if side_str == "buy" else OrderSide.SELL

    order_req = MarketOrderRequest(
        symbol=symbol,
        qty=qty,
        side=side,
        time_in_force=TimeInForce.DAY,
    )

    try:
        order = trading_client.submit_order(order_data=order_req)
        logger.info("Order submitted: %s %s %s (id=%s)", side_str.upper(), qty, symbol, order.id)
        return {
            "status": "submitted",
            "order_id": str(order.id),
            "symbol": symbol,
            "side": side_str,
            "qty": qty,
        }
    except Exception as e:
        logger.error("Alpaca order failed: %s", e)
        raise HTTPException(status_code=500, detail=str(e))
