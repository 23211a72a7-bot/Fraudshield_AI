"""Run python -m models.train_model from the project root."""

import hashlib
import json
import sys
from contextlib import closing
from datetime import timedelta
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from threadpoolctl import threadpool_limits

from agents.pattern_agent import MODEL_PATH, features
from history import connect, history, insert
from pipeline import score_batch
from schema import Transaction
from utils.simulator import DATA_PATH, START

CUTOFF = (START + timedelta(days=48)).isoformat()
RECALL_TARGET = 0.89


def estimator(weight):
    return HistGradientBoostingClassifier(
        max_iter=120,
        max_leaf_nodes=6,
        l2_regularization=1,
        class_weight={0: 1, 1: weight},
        random_state=42,
        early_stopping=False,
    )


def validation_folds(timestamps):
    days = (
        pd.to_datetime(timestamps, utc=True) - pd.Timestamp(START)
    ).dt.days.to_numpy()
    if np.any(days >= 48) or np.any(days < 0) or np.any(np.diff(days) < 0):
        raise ValueError("Expected only the first 48 days, in order")
    for first in (24, 32, 40):
        yield (
            np.flatnonzero(days < first),
            np.flatnonzero((days >= first) & (days < first + 8)),
        )


def classification(labels, predictions):
    return {
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "f1": float(f1_score(labels, predictions, zero_division=0)),
    }


def fit_model(matrix, training):
    """Select by pooled forward predictions, then refit using all pre-test events."""
    folds = list(validation_folds(training.timestamp))
    y = training.is_fraud.to_numpy()
    valid = np.concatenate([idx for _, idx in folds])
    candidates = []
    with threadpool_limits(limits=2):
        for weight in (6, 8, 10, 12, 15, 18):
            predictions = []
            for past, future in folds:
                clf = estimator(weight).fit(matrix.iloc[past], y[past])
                predictions.extend(
                    clf.predict_proba(matrix.iloc[future])[:, 1].round(6)
                )
            measures = classification(y[valid], np.asarray(predictions) >= 0.5)
            candidates.append({"weight": weight, **measures})
        eligible = [c for c in candidates if c["recall"] >= RECALL_TARGET]
        if not eligible:
            raise ValueError(
                "No model met the validation recall target. Retaining prior artifact."
            )
        best = max(eligible, key=lambda c: (c["precision"], c["recall"]))
        model = estimator(best["weight"]).fit(matrix, y)
    return model, {
        "selected": best,
        "candidates": candidates,
        "payments": len(valid),
        "recall_target": RECALL_TARGET,
    }


def dataset():
    frame = pd.read_csv(DATA_PATH)
    dates = pd.to_datetime(frame.timestamp, utc=True)
    if not dates.is_monotonic_increasing or frame.transaction_id.duplicated().any():
        raise ValueError("Expected chronological data with unique IDs")
    split = int((dates < pd.Timestamp(CUTOFF)).sum())
    return frame, split


def transactions(frame):
    return frame.drop(columns="is_fraud").to_dict("records")


def warm_history(db, frame, train=False):
    matrix = []
    for row in transactions(frame):
        tx = Transaction.model_validate(row).record()
        if train:
            matrix.append(features(tx, history(db, tx)))
        insert(db, tx)
    return pd.DataFrame(matrix)


def evaluate(labels, reports):
    scores = [r["pattern"]["fraud_probability"] for r in reports]
    actions = [r["response"]["action"] for r in reports]
    detected = [s >= 0.5 for s in scores]
    alerted = [a != "APPROVE" for a in actions]
    result = {
        "test_size": len(labels),
        "frauds": int(labels.sum()),
        "roc_auc": float(roc_auc_score(labels, scores)),
        "average_precision": float(average_precision_score(labels, scores)),
        "model": classification(labels, detected),
        "policy": classification(labels, alerted),
        "model_matrix": confusion_matrix(labels, detected).tolist(),
        "policy_matrix": confusion_matrix(labels, alerted).tolist(),
        "actions": {
            a: [
                sum(x == a and int(y) == k for x, y in zip(actions, labels))
                for k in (0, 1)
            ]
            for a in ("APPROVE", "FLAG", "BLOCK")
        },
    }
    return result


def train():
    frame, split = dataset()
    with closing(connect(":memory:")) as db:
        matrix = warm_history(db, frame.iloc[:split], train=True)
        model, validation = fit_model(matrix, frame.iloc[:split])
        digest = hashlib.sha256(DATA_PATH.read_bytes()).hexdigest()
        bundle = {
            "model": model,
            "version": "hgb-3-" + digest[:8],
            "validation": validation,
            "dataset_hash": digest,
            "cutoff": CUTOFF,
            "train_size": split,
        }
        test = frame.iloc[split:]
        reports = score_batch(db, transactions(test), bundle)
        bundle["metrics"] = evaluate(test.is_fraud, reports)
    joblib.dump(bundle, MODEL_PATH, compress=3)
    print(json.dumps({k: v for k, v in bundle.items() if k != "model"}, indent=2))


if __name__ == "__main__":
    train()
