# NimbusPay Fraud Detection Assignment

NimbusPay is a digital payments company. Fraud losses increased during the last quarter, and the fraud operations team believes some of the Python code used to score and summarize risk is flawed.

## Quick start

```bash
pip install -r requirements.txt
python src/analyze_fraud.py
pytest
```

## How transactions are scored

`src/risk_rules.py` gives each transaction a risk score from 0 to 100 by adding points for each warning sign:

| Signal | Points |
|---|---|
| Device risk score 70+ / 40–69 | +25 / +10 |
| International transaction | +15 |
| Amount $1,000+ / $500–$999.99 | +25 / +10 |
| 6+ / 3–5 transactions in the last 24 hours | +20 / +5 |
| 5+ / 2–4 failed logins in the last 24 hours | +20 / +10 |
| 2+ / 1 prior chargebacks on the account | +20 / +5 |

The total is capped at 100. The score then becomes a risk label:

| Score | Label |
|---|---|
| 60–100 | high |
| 30–59 | medium |
| 0–29 | low |

## Review policy (assumed)

| Label | What happens |
|---|---|
| high | Hold the transaction and review it first |
| medium | Send to an analyst for review |
| low | Approve automatically |

The report's performance numbers assume **medium and high are reviewed** and low is approved automatically. If the team only has capacity to review high-risk transactions, change `REVIEW_LABELS` in `src/analyze_fraud.py`.

## What the report shows

A transaction counts as **fraud** if it appears in `data/chargebacks.csv`.

| Metric | Meaning |
|---|---|
| Fraud loss (USD) by label | Chargeback dollars that landed in each risk label |
| Detection rate | Share of fraud transactions that were sent to review |
| Review precision | Share of reviewed transactions that turned out to be fraud |
| False positives | Legitimate transactions sent to review (customer friction, analyst time) |
| False negatives | Fraud transactions approved automatically (direct losses) |
| Fraud loss caught / missed | Chargeback dollars in reviewed vs. auto-approved transactions |
| Legitimate purchase dollars sent to review | Value of good purchases delayed by review |

Low, medium and high always appear in the summary, even when a label has no transactions, so an empty "high" group is easy to spot.
