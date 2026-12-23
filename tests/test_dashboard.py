from fastapi.testclient import TestClient

from app import create_app

LOCAL = "http://127.0.0.1"
HEADER = {"X-FraudShield": "demo"}
PAYMENT = {
    "customer_id": "C0042",
    "amount": "85000.00",
    "location": "Mumbai",
    "transaction_type": "UPI",
    "device_id": "D0042",
    "new_device": 1,
    "failed_attempts": 4,
}


def test_dashboard_replay_analysis_and_restart(tmp_path):
    path = tmp_path / "demo.sqlite3"
    with TestClient(create_app(path), base_url=LOCAL) as client:
        assert "FraudShield" in client.get("/").text
        for asset in ("app.js", "style.css"):
            assert client.get("/assets/" + asset).status_code == 200
        state = client.get("/api/activity").json()
        assert len(state["rows"]) == state["metrics"]["test_size"]
        assert client.get("/api/reports/TX000001").status_code == 404
        assert client.post("/api/replay").status_code == 403
        assert client.post("/api/analyze", headers=HEADER, json={}).status_code == 422
        assert (
            client.post(
                "/api/analyze", headers=HEADER, json=dict(PAYMENT, amount=0)
            ).status_code
            == 422
        )
        result = client.post("/api/analyze", headers=HEADER, json=PAYMENT).json()
        assert result["report"]["response"]["action"] == "BLOCK"
        tx_id = result["row"][0]
        assert client.get("/api/reports/" + tx_id).json() == result["report"]
        replay = client.post("/api/replay", headers=HEADER).json()
        assert replay["remaining"] == state["remaining"] - 1
        assert replay["row"][1] > result["row"][1]
    with TestClient(create_app(path), base_url=LOCAL) as client:
        updated = client.get("/api/activity").json()
        assert updated["metrics"] == state["metrics"]
        assert updated["remaining"] == replay["remaining"]
        assert len(updated["rows"]) == len(state["rows"]) + 2
        assert updated["rows"][0] == replay["row"]
