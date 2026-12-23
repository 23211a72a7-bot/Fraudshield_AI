from math import isfinite


def risk_level(score):
    if type(score) not in (int, float) or not 0 <= score <= 100 or not isfinite(score):
        return None
    return "HIGH" if score >= 75 else "MEDIUM" if score >= 40 else "LOW"


def risk_agent(monitoring, pattern, network):
    ml = pattern["fraud_probability"] * 100
    rules = min(monitoring["alert_count"] * 25, 100)
    device = network["network_risk"]
    score = round(0.65 * ml + 0.15 * rules + 0.20 * device, 2)
    return {
        "agent": "Risk Assessment Agent",
        "ml_score": round(ml, 4),
        "monitoring_score": rules,
        "network_score": device,
        "risk_score": score,
        "risk_level": risk_level(score),
    }
