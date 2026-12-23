import json
from datetime import UTC, datetime


def reporting_agent(db, tx, monitoring, pattern, network, risk, response):
    report = {
        "transaction": tx,
        "monitoring": monitoring,
        "pattern": pattern,
        "network": network,
        "risk": risk,
        "response": response,
        "reporting": {
            "agent": "Reporting Agent",
            "transaction_id": tx["transaction_id"],
            "processed_at": datetime.now(UTC).isoformat(),
            "policy": "demo-1",
            "status": "Recorded",
        },
    }
    cursor = db.execute(
        "UPDATE events SET report=? WHERE id=? AND report IS NULL",
        (json.dumps(report, allow_nan=False), tx["transaction_id"]),
    )
    if cursor.rowcount != 1:
        raise RuntimeError("Could not attach the audit record")
    return report
