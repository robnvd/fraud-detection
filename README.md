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

## Known limitations and future improvements

**Data limitations.** The sample has only 20 transactions, 12 accounts and 8 chargebacks. A single transaction moves the detection rate by 12.5 points. A transaction counts as legitimate if it has no chargeback, but some fraud is never disputed, so the false-positive count may be overstated. Some account fields disagree with each other (for example, `account_age_days` vs. `signup_date`). Those fields are not used in scoring.

**Threshold optimization (future, not implemented).** The current points and cutoffs (high 60+, medium 30+) were kept as they are so the rule fixes could be measured on their own. On this sample, the three legitimate transactions sent to review score 30–35. Two are large VIP travel bookings and one is on an account with prior chargebacks. A medium cutoff of 40 would avoid reviewing them and still catch all 8 fraud cases here. **Do not change the cutoffs based on this sample alone.** Any threshold or weight change should:

1. Be tested on a larger dataset with enough fraud cases to measure the trade-off reliably (for example, several months of transactions).
2. Compare detection rate, review precision, fraud loss missed, and analyst workload at each candidate cutoff.
3. Be approved by fraud operations and business owners, who decide how much missed fraud is acceptable in exchange for fewer customer reviews.
4. Be made as its own change, with tests updated to the new values.
