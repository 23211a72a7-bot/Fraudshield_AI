from agents.risk_agent import risk_level


def response_agent(risk):
    score = risk.get("risk_score")
    expected = risk_level(score)
    if not expected or expected != risk.get("risk_level"):
        action, reason = "FLAG", "Invalid or inconsistent risk. Manual review required."
    elif expected == "HIGH":
        action, reason = "BLOCK", "High risk. Recommend blocking this payment."
    elif expected == "MEDIUM":
        action, reason = "FLAG", "Manual review recommended."
    else:
        action, reason = "APPROVE", "Low risk under the current policy."
    return {
        "agent": "Response Agent",
        "risk_score": score,
        "action": action,
        "reason": reason,
    }
