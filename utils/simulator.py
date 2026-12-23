"""Deterministic, fictional INR payments. All event times include an offset."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from random import Random

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data/raw/transactions.csv"
CITIES = ("Hyderabad", "Bangalore", "Mumbai", "Delhi", "Chennai", "Pune")
CHANNELS = ("UPI", "ATM", "CARD", "TRANSFER")
IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 10, 24, tzinfo=IST)


def generate_transactions(n=24000, seed=42, *, profile_seed=42):
    """A primary device is enrolled before the simulation. Some families share one."""
    if n < 1:
        raise ValueError("n must be positive")
    rng = Random(profile_seed)
    profiles = {}
    for i in range(1, 501):
        primary = i - 1 if i % 10 == 0 else i
        profiles[i] = (
            rng.choice(CITIES),
            rng.lognormvariate(7.6, 0.78),
            f"D{primary:04}",
            rng.sample(range(1, 151), 5),
        )

    if seed != profile_seed:
        rng = Random(seed)
    rows = []
    while len(rows) < n:
        day = rng.randrange(60)
        hour = rng.randrange(24) if rng.random() < 0.22 else rng.randrange(7, 23)
        when = START + timedelta(days=day, hours=hour, seconds=rng.randrange(3600))
        customer = rng.randint(1, 500)
        mode = rng.choices(
            ("routine", "checkout", "takeover", "testing", "ring"), (956, 28, 9, 4, 3)
        )[0]
        fraud = mode in ("takeover", "testing", "ring")
        size = {"checkout": 3, "testing": 4, "ring": 6}.get(mode, 1)
        shared = f"D{rng.randrange(1700, 1750):04}"
        for j in range(min(size, n - len(rows))):
            if mode == "ring":
                customer = rng.randint(1, 500)
            city, typical, primary, merchants = profiles[customer]
            channel = rng.choices(CHANNELS, (46, 10, 28, 16))[0]
            amount = rng.lognormvariate(0, 1.05) * typical
            if channel == "TRANSFER":
                amount *= 3
            if mode == "testing":
                amount = rng.lognormvariate(4.3, 1.15)
            elif mode == "takeover":
                amount *= rng.choice((1, 4, 8, 14))
            elif mode == "ring":
                amount *= rng.uniform(0.4, 5)
            elif rng.random() < 0.03:
                amount *= 12

            device = primary
            if mode == "ring":
                device = shared
            elif rng.random() < (0.59 if fraud else 0.055):
                device = f"D{rng.randint(501, 1699):04}"
            elif rng.random() < 0.09:
                device = f"D{customer + 2000:04}"  # enrolled secondary
            unfamiliar = device not in (primary, f"D{customer + 2000:04}")
            travel = rng.random() < (0.52 if fraud else 0.09)
            merchant = (
                rng.choice(merchants) if rng.random() < 0.64 else rng.randint(1, 150)
            )
            failures = rng.choices(
                range(7),
                (31, 16, 15, 16, 11, 7, 4) if fraud else (851, 103, 27, 12, 4, 2, 1),
            )[0]
            rows.append(
                {
                    "customer_id": f"C{customer:04}",
                    "amount": round(min(500000, max(1, amount)), 2),
                    "transaction_type": channel,
                    "location": rng.choice(CITIES) if travel else city,
                    "device_id": device,
                    "merchant_id": f"M{merchant:03}",
                    "timestamp": when + timedelta(seconds=j * 25),
                    "new_device": int(unfamiliar),
                    "failed_attempts": failures,
                    "is_fraud": int(fraud),
                }
            )
    rows.sort(key=lambda row: row["timestamp"])
    for i, row in enumerate(rows, 1):
        row["transaction_id"] = f"TX{i:06}"
        row["timestamp"] = row["timestamp"].isoformat()
    frame = pd.DataFrame(rows)
    return frame[["transaction_id", *frame.columns[:-1]]]


if __name__ == "__main__":
    frame = generate_transactions()
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(DATA_PATH, index=False, lineterminator="\n")
    print(
        f"Saved {len(frame):,} events, including {frame.is_fraud.sum()} frauds, to {DATA_PATH}"
    )
