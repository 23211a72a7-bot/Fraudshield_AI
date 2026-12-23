def network_agent(transaction, context):
    accounts = context["accounts"]
    count = len(accounts)
    alerts = []
    if count >= 3:
        alerts.append(f"{count} accounts on this device within 24 hours")
    if count >= 5:
        alerts.append("Possible coordinated activity")
    return {
        "agent": "Network Intelligence Agent",
        "device_id": transaction["device_id"],
        "connected_accounts": count,
        "accounts": accounts,
        "window_hours": 24,
        "network_risk": min(100, max(0, count - 2) * 25),
        "alerts": alerts,
    }
