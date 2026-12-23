"""Event-time features. The same queries are used during training and serving."""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "data/reports/decisions.sqlite3"


def connect(path=DEFAULT_DB):
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=25)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY, ts TEXT NOT NULL, customer TEXT NOT NULL,
            device TEXT NOT NULL, amount REAL NOT NULL, city TEXT NOT NULL,
            report TEXT
        );
        CREATE INDEX IF NOT EXISTS by_device ON events(device, ts);
        CREATE INDEX IF NOT EXISTS by_customer ON events(customer, ts);
        CREATE INDEX IF NOT EXISTS by_time ON events(ts);
    """)
    return db


def insert(db, tx, report=None):
    db.execute(
        "INSERT INTO events VALUES(?,?,?,?,?,?,?)",
        (
            tx["transaction_id"],
            tx["timestamp"],
            tx["customer_id"],
            tx["device_id"],
            tx["amount"],
            tx["location"],
            report,
        ),
    )


def history(db, tx):
    now = datetime.fromisoformat(tx["timestamp"])

    def since(**duration):
        return (now - timedelta(**duration)).isoformat(timespec="microseconds")

    month, day, burst = since(days=30), since(hours=24), since(minutes=5)
    device = db.execute(
        """SELECT customer, max(ts) FROM events
           WHERE device=? AND ts>? AND ts<=? GROUP BY customer""",
        (tx["device_id"], month, tx["timestamp"]),
    ).fetchall()
    others = [stamp for customer, stamp in device if customer != tx["customer_id"]]
    peers = {customer for customer, stamp in device if stamp > day} | {
        tx["customer_id"]
    }
    past = db.execute(
        """SELECT ts, amount, city, device FROM events
           WHERE customer=? AND ts>? AND ts<=?""",
        (tx["customer_id"], month, tx["timestamp"]),
    ).fetchall()
    amounts = [amount for _, amount, _, _ in past]
    recent = [
        (amount, city, device_id)
        for stamp, amount, city, device_id in past
        if stamp > burst
    ]
    visits = sum(city == tx["location"] for _, _, city, _ in past)
    count = len(past)
    return {
        "accounts": sorted(peers),
        "prior_5m": len(recent),
        "amount_ratio": round(tx["amount"] / (sum(amounts) / count), 4)
        if count >= 3
        else 1.0,
        "unusual_city": int(count >= 3 and not visits),
        "median_ratio": tx["amount"] / median(amounts) if count >= 3 else 1.0,
        "city_share": visits / count if count >= 3 else 0.5,
        "other_accounts_30d": len(others),
        "other_accounts_5m": sum(stamp > burst for stamp in others),
        "burst_average": (tx["amount"] + sum(r[0] for r in recent)) / (1 + len(recent)),
        "device_change_5m": int(any(r[2] != tx["device_id"] for r in recent)),
        "city_change_5m": int(any(r[1] != tx["location"] for r in recent)),
    }
