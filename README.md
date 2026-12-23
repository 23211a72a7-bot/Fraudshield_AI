# FraudShield AI

An offline fraud monitoring demo for fictional INR payments. It recommends an action and stores an audit record. It has no connection to a payment system.

## Start the dashboard

The trained model and synthetic CSV are included. For a fresh clone, create the Python 3.12 environment using the setup instructions below. Then start the dashboard from the project folder in Windows PowerShell.

```powershell
.\venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501). The first start builds a local SQLite demo from the data and can take several seconds. Press Ctrl+C in the server terminal to stop it. To use a different port, run `.\venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8502`.

For a fresh install, use Python 3.12 and run the following before starting the server.

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Explore the demo

- **Overview** shows calendar days in India Standard Time. The 24-hour view uses a rolling window. Change the activity chart or check **Flagged only** to find payments that need review.
- **Transactions** supports search by ID, customer, device or city, channel and action filters, pagination and CSV export of the filtered rows. Select a row to see all six agents' results.
- **Device network** shows the largest rolling 24-hour account count observed for each shared device during the selected period. Inspect a payment to see the accounts known at that moment.
- **Model results** uses the fixed held-out period. New simulations cannot change these metrics.
- **Analyze payment** appends a fictional payment one second after the latest event. Try ₹85,000 with an unfamiliar device and four failed attempts. The input device status represents enrollment information supplied by the caller.
- **Replay** processes up to 1,000 additional payments one at a time or every three seconds, using the same customers and a new sequence of events. It pauses when the page is hidden. Use one tab or reload to see writes from other tabs.

## How scoring works

`pipeline.process_transaction` validates a payment, looks up past activity, runs monitoring, model inference, device analysis, scoring and response, and records the results. The single-payment and batch paths use the same implementation. Direct agent function signatures have changed. Use the pipeline as the public entry point.

```python
from pipeline import process_transaction

result = process_transaction({
    "transaction_id": "EXAMPLE001", "customer_id": "C0042",
    "device_id": "D0042", "amount": "1250.00", "location": "Mumbai",
    "transaction_type": "UPI", "new_device": 0, "failed_attempts": 0,
    "timestamp": "2026-12-23T11:30:00+05:30",
})
print(result["response"])
```

Use a unique ID for each payment and send payments in chronological order. Ties follow arrival order. Amounts must be positive with at most two decimal places. Timestamps must include a time zone. For CSV replay remove the label column before calling `process_batch`. Duplicate IDs, invalid input and scoring or reporting failures roll back the whole batch.

- The gradient boosting model uses amount, device enrollment, failed attempts, channel, five-minute activity and spending relative to the customer's 30-day mean and median. It also checks recent changes of city or device, typical city frequency and device sharing over five minutes and 30 days. Only earlier observations contribute to history.
- Each monitoring rule adds 25 points up to 100. Network risk adds 25 points per distinct customer beyond two on the device within 24 hours, capped at 100. These windows exclude their lower boundary.
- Policy score = 65% model score + 15% rules + 20% device risk. Scores from 40 trigger review and scores from 75 suggest blocking. Inconsistent or unknown risk levels go to review. These weights and thresholds are illustrative, and model scores are uncalibrated.
- SQLite stores normalized UTC event times, processing times, model and policy identifiers and the evidence for each decision. The dashboard uses `data/reports/demo.sqlite3`. Standalone calls use `data/reports/decisions.sqlite3`. Rolling windows limit scoring history, not disk retention. The demo stores unencrypted local records. Use fictional data only and keep the server on loopback.

## Reproduce the evaluation

Stop the server and archive the demo database before replacing the model or restarting the replay from scratch. The server checks model and CSV consistency at startup.

```powershell
if (Test-Path data/reports/demo.sqlite3) {
    Rename-Item -LiteralPath data/reports/demo.sqlite3 -NewName ("demo-" + (Get-Date -Format yyyyMMdd-HHmmss) + ".sqlite3")
}
.\venv\Scripts\python.exe -m utils.simulator
.\venv\Scripts\python.exe -m models.train_model
.\venv\Scripts\python.exe -m pytest -q
```

Only load trusted local joblib artifacts. The simulator and training commands replace the CSV and model respectively. Generation is deterministic with the default seed. Simulated account takeovers, coordinated device use and low-value bursts overlap with travel, high-value purchases, household devices and legitimate rapid payments.

Of 24,000 synthetic payments, the first 48 days (19,147 payments) train the classifier. Within that period, expanding training windows of 24, 32 and 40 days each predict the following eight days. Training selects the fraud class weight giving the best pooled precision at a minimum of 89% validation recall. This target is a demo choice. Training stops before replacing the model if no candidate meets it. The selected weight was 10. The final model refits on the full 48 days. Earlier events populate feature history for the last 12 days (4,853 payments). Labels are excluded from the scoring inputs.

| Held-out result | Precision | Recall | False positives | Missed frauds |
|---|---:|---:|---:|---:|
| Previous random forest | 44.91% | 84.75% | 184 | 27 |
| Gradient boosting | 66.12% | 90.40% | 82 | 17 |
| Previous policy results | 50.68% | 84.75% | 146 | 27 |
| Updated policy results | 72.22% | 88.14% | 60 | 21 |

The model threshold stayed at 0.5. The policy formula and decision thresholds are unchanged. The updated policy flagged 87 frauds and 59 legitimate payments and recommended blocking 69 frauds and one legitimate payment. Both flags and blocks count as detections.

Results on simulated events do not establish performance on real payments. Before operational use, validate on representative independently labelled data, calibrate on a separate validation window and review false-block costs, authentication, data retention and access controls.
