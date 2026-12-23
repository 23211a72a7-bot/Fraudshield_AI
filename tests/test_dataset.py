from contextlib import closing

import pandas as pd

from agents.pattern_agent import load_model
from history import connect
from models.train_model import dataset, evaluate, transactions, warm_history
from pipeline import score_batch
from utils.simulator import generate_transactions


def test_simulation_reproducible_and_overlapping():
    frame, split = dataset()
    pd.testing.assert_frame_equal(frame, generate_transactions())
    assert frame.timestamp.iloc[split - 1] < frame.timestamp.iloc[split]
    fraud = frame.is_fraud == 1
    assert (frame.loc[fraud, "amount"] < 1000).any()
    assert (frame.loc[~fraud, "amount"] > 50000).any()
    assert (frame.loc[fraud, "new_device"] == 0).any()
    assert (frame.loc[~fraud, "failed_attempts"] >= 3).any()
    assert frame.groupby("customer_id").device_id.nunique().median() < 10
    assert not frame.transaction_id.duplicated().any()


def test_reproduce_full_holdout_against_saved_model():
    frame, split = dataset()
    bundle = load_model()
    assert split == bundle["train_size"]
    assert "is_fraud" not in bundle["model"].feature_names_in_
    test = frame.iloc[split:]
    with closing(connect(":memory:")) as db:
        warm_history(db, frame.iloc[:split])
        reports = score_batch(db, transactions(test), bundle)
    assert evaluate(test.is_fraud, reports) == bundle["metrics"]
    assert {r["response"]["action"] for r in reports} == {"APPROVE", "BLOCK", "FLAG"}
    assert sum(r["network"]["network_risk"] == 100 for r in reports) < 0.05 * len(test)
    assert all("is_fraud" not in r["transaction"] for r in reports)
