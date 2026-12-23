"""Use process_transaction for a single payment or process_batch for a replay."""

from contextlib import closing

from agents.network_agent import network_agent
from agents.pattern_agent import load_model, pattern_agent
from agents.reporting_agent import reporting_agent
from agents.response_agent import response_agent
from agents.risk_agent import risk_agent
from agents.transaction_agent import transaction_agent
from history import DEFAULT_DB, connect, history, insert
from schema import Transaction


def score_batch(db, rows, bundle):
    """Caller owns the write transaction. Capture context before each event is added."""
    latest = db.execute("SELECT max(ts) FROM events").fetchone()[0]
    batch = []
    for row in rows:
        tx = Transaction.model_validate(row).record()
        if db.execute(
            "SELECT 1 FROM events WHERE id=?", (tx["transaction_id"],)
        ).fetchone():
            raise ValueError("Duplicate transaction ID")
        if latest and tx["timestamp"] < latest:
            raise ValueError("Events must be in chronological order")
        batch.append((tx, history(db, tx)))
        insert(db, tx)
        latest = tx["timestamp"]
    if not batch:
        return []
    predictions = pattern_agent(batch, bundle)
    reports = []
    for (tx, ctx), pattern in zip(batch, predictions, strict=True):
        monitoring = transaction_agent(tx, ctx)
        network = network_agent(tx, ctx)
        risk = risk_agent(monitoring, pattern, network)
        response = response_agent(risk)
        reports.append(
            reporting_agent(db, tx, monitoring, pattern, network, risk, response)
        )
    return reports


def process_batch(rows, db_path=DEFAULT_DB):
    with closing(connect(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return score_batch(db, rows, load_model())


def process_transaction(transaction, db_path=DEFAULT_DB):
    return process_batch([transaction], db_path)[0]
