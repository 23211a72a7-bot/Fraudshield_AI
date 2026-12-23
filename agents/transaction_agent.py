def transaction_agent(transaction, context):
    alerts = []
    if transaction["amount"] > 50000:
        alerts.append("Amount above ₹50,000")
    if transaction["new_device"]:
        alerts.append("Unfamiliar device")
    if transaction["failed_attempts"] >= 3:
        alerts.append("Three or more authentication failures")
    if context["prior_5m"] >= 2:
        alerts.append("Third or later payment in five minutes")
    if context["amount_ratio"] > 5:
        alerts.append("Above five times the 30-day mean")
    if context["unusual_city"]:
        alerts.append("New city in the last 30 days")
    return {
        "agent": "Transaction Monitoring Agent",
        "transaction_id": transaction["transaction_id"],
        "alerts": alerts,
        "alert_count": len(alerts),
        "prior_5m": context["prior_5m"],
        "amount_ratio": context["amount_ratio"],
    }
