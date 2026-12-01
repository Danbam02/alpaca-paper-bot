import csv
import os
from datetime import datetime, timezone

JOURNAL_FILE = os.path.join(os.path.dirname(__file__), "trades.csv")
FIELDNAMES = ["timestamp_utc", "symbol", "side", "qty", "price", "order_id", "reason"]


def log_trade(symbol: str, side: str, qty: float, price: float, order_id: str, reason: str) -> None:
    file_exists = os.path.exists(JOURNAL_FILE)
    with open(JOURNAL_FILE, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if not file_exists:
            writer.writeheader()
        writer.writerow({
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "price": price,
            "order_id": order_id,
            "reason": reason,
        })
