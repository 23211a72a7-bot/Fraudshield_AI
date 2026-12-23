<p align="center">
  <img src="dashboard/shield.svg" width="58" alt="">
</p>

<h1 align="center">FraudShield AI</h1>

<p align="center">
  Explore how spending patterns, authentication failures and shared devices change a payment’s fraud risk.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#dashboard">Dashboard</a> ·
  <a href="#python-example">Python example</a> ·
  <a href="#scoring-pipeline">Scoring pipeline</a> ·
  <a href="#evaluation">Evaluation</a>
</p>

FraudShield AI is a local fraud monitoring application for synthetic INR payments across UPI, cards, ATMs and bank transfers. It combines a gradient boosting classifier with transaction rules and device history. Each recommendation comes with an audit record that shows the scores, triggered rules and linked accounts.

**What changes when four customers use the same device one minute apart?** In the [example below](#python-example), the first ₹1,250 payment scores 12.83 and the fourth scores 78.01. The amount stays the same. The history changes.

> [!NOTE]
> All 24,000 payments in the included dataset are fictional. The app recommends approval, review or blocking. It cannot transfer money or stop a real payment.

## Quick start

You need **Git** and **Python 3.12**. The repository includes the [synthetic dataset](data/raw/transactions.csv) and [trained model](models/fraud_model.pkl), so you can start the dashboard without retraining.

### Windows PowerShell

```powershell
git clone https://github.com/23211a72a7-bot/Fraudshield_AI.git
cd Fraudshield_AI
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe app.py
```

<details>
<summary>macOS and Linux</summary>

```bash
git clone https://github.com/23211a72a7-bot/Fraudshield_AI.git
cd Fraudshield_AI
python3.12 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

</details>

Open **[http://127.0.0.1:8501](http://127.0.0.1:8501)**. On first launch, the server builds a SQLite database and scores the 4,853 payments in the test period. Subsequent launches reuse that database. Press **Ctrl+C** in the terminal to stop the server.

## Dashboard

| View | What to try |
| --- | --- |
| **Overview** | Switch between transaction volume, flagged payments and blocked payments. Turn on **Flagged only** to find cases for review. |
| **Transactions** | Search by transaction, customer, device or city. Filter by channel and decision, inspect an audit record or export the filtered rows as CSV. |
| **Device network** | Select a shared device to see the accounts connected at its busiest 24-hour window. Open the payment that recorded that peak. |
| **Model results** | Compare the classifier’s precision and recall with the decisions made by the full pipeline. |

Use **Analyze payment** to score a fictional payment, or **Start replay** to process up to 1,000 additional events at three-second intervals. Replay pauses when the tab is hidden. These events update the dashboard history while the evaluation results stay fixed.

## Python example

Run this example from the project root using the virtual environment. It uses an in-memory database, so you can repeat it without changing dashboard history.

```python
from pipeline import process_batch

payments = [
    {
        "transaction_id": f"TX-{i}",
        "customer_id": f"C{i}",
        "device_id": "D-SHARED",
        "amount": "1250.00",
        "transaction_type": "UPI",
        "location": "Mumbai",
        "new_device": 1,
        "failed_attempts": 0,
        "timestamp": f"2026-12-23T11:3{i}:00+05:30",
    }
    for i in range(1, 5)
]

for report in process_batch(payments, db_path=":memory:"):
    print(
        report["transaction"]["transaction_id"],
        report["network"]["connected_accounts"],
        report["risk"]["risk_score"],
        report["response"]["action"],
    )
```

The bundled model produces the following results. Each row shows the payment ID, distinct accounts on the device, risk score and recommendation.

```text
TX-1 1 12.83 APPROVE
TX-2 2 66.37 FLAG
TX-3 3 72.52 FLAG
TX-4 4 78.01 BLOCK
```

The second payment is already flagged by the classifier, which considers recent device sharing. The separate network rule starts adding points at the third distinct account.

For one payment, call `process_transaction(payment)`. Both [pipeline entry points](pipeline.py) require unique transaction IDs, positive amounts with at most two decimal places and ISO 8601 timestamps with a time zone. Submit events in chronological order. Ties follow arrival order. When replaying the CSV, remove the `is_fraud` label before scoring. A validation, scoring or reporting failure rolls back the entire batch.

## Scoring pipeline

The [FastAPI dashboard](app.py) and Python interface use the same six agents. The pipeline validates each payment and captures its [history](history.py) before inserting the current event. Later payments in a batch cannot change earlier predictions.

```mermaid
flowchart LR
    A[Validated payment] --> B[Prior activity]
    B --> C[Monitoring rules]
    B --> D[Pattern detection]
    B --> E[Device network]
    C --> F[Risk assessment]
    D --> F
    E --> F
    F --> G[Response]
    G --> H[Audit report]
```

| Signal | Weight | How the score is calculated |
| --- | ---: | --- |
| [Pattern detection](agents/pattern_agent.py) | 65% | Gradient boosting uses payment details, five-minute activity, device sharing and spending relative to the customer’s 30-day mean and median. The model output is scaled to 0–100. |
| [Monitoring rules](agents/transaction_agent.py) | 15% | Each triggered rule adds 25 points, capped at 100. Examples include three failed authentication attempts or spending more than five times the customer’s recent mean. |
| [Device network](agents/network_agent.py) | 20% | Each distinct customer beyond the first two on the same device within 24 hours adds 25 points, capped at 100. |

The [risk agent](agents/risk_agent.py) rounds the weighted score to two decimals. The [response agent](agents/response_agent.py) recommends **APPROVE** below 40, **FLAG** from 40 to 74.99 and **BLOCK** from 75. Invalid or inconsistent risk levels go to manual review.

The [reporting agent](agents/reporting_agent.py) saves the payment, evidence, recommendation, model version, policy identifier and processing time. The dashboard displays payment times in India Standard Time and stores timestamps in UTC.

## Evaluation

The classifier and the full policy answer different questions. The classifier marks a payment suspicious at a model score of 0.5 or higher. The policy counts both flags and block recommendations as detections.

**Held-out results** cover 4,853 payments, including 177 simulated frauds, from 11–22 December 2026.

| Decision method | Precision | Recall | F1 | False alerts | Missed frauds |
| --- | ---: | ---: | ---: | ---: | ---: |
| Gradient boosting | 66.12% | 90.40% | 76.37% | 82 | 17 |
| Full policy | 72.22% | 88.14% | 79.39% | 60 | 21 |

The policy produced **22 fewer false alerts** than the classifier alone and missed **four more frauds**. Of its 70 block recommendations, 69 involved simulated fraud and one involved a legitimate payment.

<details>
<summary>Training, validation and baseline comparison</summary>

The [simulator](utils/simulator.py) generates 60 days of activity. Account takeovers, coordinated device use and small payment bursts overlap with legitimate travel, shared household devices and high-value purchases.

1. The [training script](models/train_model.py) reserves the final 12 days for testing. The first 48 days contain 19,147 payments.
2. Expanding training windows of 24, 32 and 40 days each predict the next eight days. The script selects the fraud class weight with the highest pooled precision among candidates reaching 89% validation recall.
3. The selected weight is 10. The classifier refits on all 48 training days. Earlier events supply historical features during evaluation. Fraud labels never enter the scoring inputs.

| Version | Model precision | Model recall | Policy precision | Policy recall |
| --- | ---: | ---: | ---: | ---: |
| Previous random forest | 44.91% | 84.75% | 50.68% | 84.75% |
| Current gradient boosting | 66.12% | 90.40% | 72.22% | 88.14% |

The current classifier achieved **0.982 ROC AUC** and **91.28% average precision**. The validation recall target applies to model selection only. It does not guarantee the same recall on new data.

</details>

## Development

Run the test suite from the repository root. It covers input validation, time windows, duplicate submissions, transaction rollback, model evaluation and dashboard persistence.

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

<details>
<summary>Regenerate the data and retrain the model</summary>

Stop the server first. The following PowerShell commands archive the current dashboard database, replace the synthetic CSV and retrain the model. The default seed makes the simulation reproducible.

```powershell
if (Test-Path -LiteralPath data/reports/demo.sqlite3) {
    $archive = "demo-" + (Get-Date -Format yyyyMMdd-HHmmss) + ".sqlite3"
    Rename-Item -LiteralPath data/reports/demo.sqlite3 -NewName $archive
}
.\venv\Scripts\python.exe -m utils.simulator
.\venv\Scripts\python.exe -m models.train_model
.\venv\Scripts\python.exe -m pytest -q
```

The next launch rebuilds dashboard history. To reset replay without retraining, run only the archive step.

</details>

### Troubleshooting

| Symptom | Resolution |
| --- | --- |
| Port 8501 is busy | Run `.\venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8502` and open [port 8502](http://127.0.0.1:8502). |
| Dataset and model do not match | Use the CSV and model from the same commit, or retrain after changing the dataset. |
| Dashboard database belongs to an older model | Stop the server and follow the archive step above. The original reports remain in the renamed file. |
| A Python payment is missing from the dashboard | Standalone calls default to `data/reports/decisions.sqlite3`. The dashboard uses a separate `data/reports/demo.sqlite3` database. |

## Scope and limitations

Use fictional data only. Local SQLite records are unencrypted and remain on disk after scoring windows expire. Keep the server on loopback and load only trusted model files. The scores are uncalibrated, and these synthetic results do not establish performance on real payments.
