"""Regression tests for the six-agent payment pipeline."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from pydantic import ValidationError

import pipeline
from agents.response_agent import response_agent
from agents.risk_agent import risk_level
from history import connect
from pipeline import process_batch, process_transaction


def event(i=1, **changes):
    return dict(
        {
            "transaction_id": f"TX{i}",
            "customer_id": f"C{i}",
            "device_id": "D1",
            "amount": 800,
            "transaction_type": "UPI",
            "location": "Mumbai",
            "new_device": 0,
            "failed_attempts": 0,
            "timestamp": "2026-12-22T10:00:00+05:30",
        },
        **changes,
    )


@pytest.mark.parametrize(
    "score,level,action",
    [
        (0, "LOW", "APPROVE"),
        (39.99, "LOW", "APPROVE"),
        (40, "MEDIUM", "FLAG"),
        (74.99, "MEDIUM", "FLAG"),
        (75, "HIGH", "BLOCK"),
        (100, "HIGH", "BLOCK"),
    ],
)
def test_policy_boundaries(score, level, action):
    assert risk_level(score) == level
    assert (
        response_agent({"risk_level": level, "risk_score": score})["action"] == action
    )


@pytest.mark.parametrize(
    "risk",
    [
        {},
        {"risk_score": 99, "risk_level": "UNKNOWN"},
        {"risk_score": 99, "risk_level": "LOW"},
        {"risk_score": -10, "risk_level": "LOW"},
        {"risk_score": float("nan"), "risk_level": "LOW"},
        {"risk_score": True, "risk_level": "LOW"},
        {"risk_score": "5", "risk_level": "LOW"},
        {"risk_score": 101, "risk_level": "HIGH"},
    ],
)
def test_bad_risk_never_approves(risk):
    assert response_agent(risk)["action"] == "FLAG"


@pytest.mark.parametrize(
    "changes",
    [
        {"amount": -1},
        {"amount": 0},
        {"amount": "nan"},
        {"amount": float("inf")},
        {"amount": "4.009"},
        {"amount": True},
        {"new_device": 2},
        {"new_device": True},
        {"failed_attempts": -1},
        {"failed_attempts": 0.3},
        {"location": " "},
        {"customer_id": ""},
        {"device_id": "<bad>"},
        {"transaction_id": "=1+1"},
        {"transaction_type": "wire"},
        {"timestamp": "2026-12-22T09:00:00"},
        {"timestamp": "not-a-date"},
        {"is_fraud": 1},
    ],
)
def test_invalid_inputs_leave_no_history(tmp_path, changes):
    path = tmp_path / "events.db"
    with pytest.raises(ValidationError):
        process_transaction(event(**changes), path)
    with closing(connect(path)) as db:
        assert not db.execute("SELECT 1 FROM events").fetchone()


def test_pipeline_persists_all_six_outputs(tmp_path):
    path = tmp_path / "events.db"
    report = process_transaction(event(), path)
    for name in ("monitoring", "pattern", "network", "risk", "response", "reporting"):
        assert report[name]["agent"]
    assert report["transaction"]["timestamp"] == "2026-12-22T04:30:00.000000+00:00"
    assert report["response"]["action"] == "APPROVE"
    with closing(connect(path)) as db:
        assert (
            json.loads(db.execute("SELECT report FROM events").fetchone()[0]) == report
        )


def test_device_history_reopens_deduplicates_and_expires(tmp_path):
    path = tmp_path / "events.db"
    events = [event(i) for i in range(1, 7)]
    reports = process_batch(events, path)
    assert [r["network"]["network_risk"] for r in reports] == [0, 0, 25, 50, 75, 100]
    assert len(reports[-1]["network"]["alerts"]) == 2
    repeat = process_transaction(event(7, customer_id="C2"), path)
    assert repeat["network"]["connected_accounts"] == 6
    expired = process_transaction(event(8, timestamp="2026-12-23T04:30:00Z"), path)
    assert expired["network"]["accounts"] == ["C8"]


def test_velocity_amount_and_city_are_past_only(tmp_path):
    events = [event(i, customer_id="C1") for i in range(3)]
    events += [
        event(4, customer_id="C1", amount=8000, location="Pune"),
        event(5, customer_id="C1", timestamp="2026-12-22T10:05:00+05:30"),
    ]
    reports = process_batch(events, tmp_path / "events.db")
    assert [r["monitoring"]["prior_5m"] for r in reports] == [0, 1, 2, 3, 0]
    assert reports[3]["monitoring"]["amount_ratio"] == 10
    assert reports[3]["monitoring"]["alert_count"] == 3
    assert reports[0]["monitoring"]["alerts"] == []


def test_out_of_order_and_duplicate_rollback(tmp_path):
    path = tmp_path / "events.db"
    process_transaction(event(), path)
    with pytest.raises(ValueError, match="Duplicate"):
        process_batch([event(2), event(1)], path)
    with pytest.raises(ValueError, match="chronological"):
        process_transaction(event(3, timestamp="2026-12-21T23:00:00Z"), path)
    assert process_transaction(event(2), path)["network"]["connected_accounts"] == 2


def test_parallel_duplicate_commits_once(tmp_path):
    path = tmp_path / "events.db"
    with closing(connect(path)):
        pass

    def submit(_):
        try:
            process_transaction(event(), path)
            return "saved"
        except ValueError as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [
            "Duplicate transaction ID",
            "saved",
        ]


@pytest.mark.parametrize("agent", ["reporting_agent", "pattern_agent"])
def test_failure_rolls_back_history(tmp_path, monkeypatch, agent):
    def fail(*args):
        raise RuntimeError("unavailable")

    path = tmp_path / "events.db"
    monkeypatch.setattr(pipeline, agent, fail)
    with pytest.raises(RuntimeError, match="unavailable"):
        process_transaction(event(), path)
    with closing(connect(path)) as db:
        assert db.execute("SELECT count(*) FROM events").fetchone()[0] == 0
