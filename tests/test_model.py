from contextlib import closing

import numpy as np
import pytest

from agents.pattern_agent import load_model
from history import connect, history, insert
from models.train_model import dataset, validation_folds
from schema import Transaction


def test_forward_folds_exclude_holdout_and_have_no_overlap():
    frame, split = dataset()
    timestamps = frame.timestamp
    folds = list(validation_folds(timestamps.iloc[:split]))
    assert len(folds) == 3
    for train, valid in folds:
        assert timestamps.iloc[train[-1]] < timestamps.iloc[valid[0]]
        assert valid[-1] < split
    valid = np.concatenate([idx for _, idx in folds])
    assert len(np.unique(valid)) == len(valid) == load_model()["validation"]["payments"]
    with pytest.raises(ValueError, match="first 48 days"):
        list(validation_folds(timestamps))


def test_precision_selection_respects_validation_recall_floor():
    validation = load_model()["validation"]
    eligible = [
        v
        for v in validation["candidates"]
        if v["recall"] >= validation["recall_target"]
    ]
    assert validation["selected"] in eligible
    assert validation["selected"]["precision"] == max(v["precision"] for v in eligible)
    assert load_model()["model"].class_weight[1] == validation["selected"]["weight"]


def test_score_improvements_over_original_frozen_holdout():
    metrics = load_model()["metrics"]
    assert metrics["test_size"] == 4853 and metrics["frauds"] == 177
    assert metrics["model"]["precision"] > 150 / 334
    assert metrics["policy"]["precision"] > 150 / 296
    for stage in ("model", "policy"):
        assert metrics[stage]["recall"] > 150 / 177


def test_history_windows_and_device_switch():
    def event(i, day, time, customer, device, city, amount):
        return Transaction.model_validate(
            {
                "transaction_id": f"TEST{i}",
                "customer_id": customer,
                "device_id": device,
                "location": city,
                "amount": amount,
                "transaction_type": "UPI",
                "failed_attempts": 0,
                "new_device": 0,
                "timestamp": f"2026-12-{day:02}T{time}:00Z",
            }
        ).record()

    with closing(connect(":memory:")) as db:
        insert(db, event(1, 1, "10:00", "C1", "D1", "Mumbai", 100))
        insert(db, event(2, 2, "10:00", "C1", "D1", "Mumbai", 200))
        insert(db, event(3, 3, "10:00", "C3", "D2", "Mumbai", 500))
        insert(db, event(4, 4, "09:57", "C2", "D2", "Pune", 50))
        insert(db, event(5, 4, "09:58", "C2", "D2", "Pune", 50))
        insert(db, event(6, 4, "09:59", "C1", "D1", "Mumbai", 600))
        ctx = history(db, event(7, 4, "10:00", "C1", "D2", "Pune", 400))
        assert ctx["median_ratio"] == 2 and ctx["city_share"] == 0
        assert ctx["device_change_5m"] == ctx["city_change_5m"] == 1
        assert ctx["burst_average"] == 500
        assert ctx["other_accounts_5m"] == 1
        assert ctx["other_accounts_30d"] == 2
        assert ctx["accounts"] == ["C1", "C2"]
        later = history(db, event(8, 31, "10:00", "C1", "D2", "Pune", 100))
        assert later["other_accounts_5m"] == 0
        assert (
            later["median_ratio"] == 1
        )  # only two prior payments remain in the window
        assert later["device_change_5m"] == later["city_change_5m"] == 0
