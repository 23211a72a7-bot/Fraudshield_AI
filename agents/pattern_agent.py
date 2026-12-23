from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from threadpoolctl import threadpool_limits

MODEL_PATH = Path(__file__).resolve().parents[1] / "models/fraud_model.pkl"


def features(tx, context):
    return {
        "amount": tx["amount"],
        "new_device": tx["new_device"],
        "failed_attempts": tx["failed_attempts"],
        "amount_ratio": context["amount_ratio"],
        "prior_5m": context["prior_5m"],
        "unusual_city": context["unusual_city"],
        "median_ratio": context["median_ratio"],
        "city_share": context["city_share"],
        "other_accounts_30d": context["other_accounts_30d"],
        "other_accounts_5m": context["other_accounts_5m"],
        "burst_average": context["burst_average"],
        "device_change_5m": context["device_change_5m"],
        "city_change_5m": context["city_change_5m"],
        **{
            kind: int(tx["transaction_type"] == kind)
            for kind in ("UPI", "ATM", "CARD", "TRANSFER")
        },
    }


@lru_cache(maxsize=1)
def load_model():
    # Only load the local artifact built by models.train_model.
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(
            "Missing model. Run python -m models.train_model first."
        )
    return joblib.load(MODEL_PATH)


def pattern_agent(batch, bundle):
    matrix = pd.DataFrame([features(tx, ctx) for tx, ctx in batch])
    # Avoid OpenMP startup costs dominating single-payment inference.
    with threadpool_limits(limits=2, user_api="openmp"):
        scores = bundle["model"].predict_proba(matrix)[:, 1].round(6)
    return [
        {
            "agent": "Pattern Detection Agent",
            "model_version": bundle["version"],
            "fraud_probability": round(float(score), 6),
            "prediction": "Suspicious" if score >= 0.5 else "Normal",
        }
        for score in scores
    ]
