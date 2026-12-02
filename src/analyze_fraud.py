from __future__ import annotations

from pathlib import Path

import pandas as pd

from features import build_model_frame
from risk_rules import label_risk, score_transaction


DATA_DIR = Path(__file__).resolve().parents[1] / "data"

# Risk labels in display order. All three are always shown in the report.
RISK_LABELS = ["low", "medium", "high"]

# Review policy assumption: medium and high go to an analyst, low is auto-approved.
REVIEW_LABELS = ["medium", "high"]


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    accounts = pd.read_csv(DATA_DIR / "accounts.csv")
    transactions = pd.read_csv(DATA_DIR / "transactions.csv")
    chargebacks = pd.read_csv(DATA_DIR / "chargebacks.csv")
    return accounts, transactions, chargebacks


def score_transactions(transactions: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    model_frame = build_model_frame(transactions, accounts)
    model_frame["risk_score"] = model_frame.apply(
        lambda row: score_transaction(row.to_dict()), axis=1
    )
    model_frame["risk_label"] = model_frame["risk_score"].apply(label_risk)
    return model_frame


def add_fraud_outcomes(scored: pd.DataFrame, chargebacks: pd.DataFrame) -> pd.DataFrame:
    """Mark which transactions became chargebacks (confirmed fraud) and attach the loss."""
    losses = chargebacks.groupby("transaction_id", as_index=False)["loss_amount_usd"].sum()
    outcomes = scored.merge(losses, on="transaction_id", how="left")
    outcomes["is_chargeback"] = outcomes["loss_amount_usd"].notna().astype(int)
    outcomes["loss_amount_usd"] = outcomes["loss_amount_usd"].fillna(0.0)
    return outcomes


def summarize_results(scored: pd.DataFrame, chargebacks: pd.DataFrame) -> pd.DataFrame:
    """One row per risk label (low, medium, high), including fraud loss dollars."""
    outcomes = add_fraud_outcomes(scored, chargebacks)

    summary = outcomes.groupby("risk_label").agg(
        transactions=("transaction_id", "count"),
        total_amount_usd=("amount_usd", "sum"),
        avg_amount_usd=("amount_usd", "mean"),
        chargebacks=("is_chargeback", "sum"),
        fraud_loss_usd=("loss_amount_usd", "sum"),
    )

    # Always show every label, even when no transactions landed in it.
    summary = summary.reindex(RISK_LABELS).fillna(0)
    summary.index.name = "risk_label"
    summary["transactions"] = summary["transactions"].astype(int)
    summary["chargebacks"] = summary["chargebacks"].astype(int)

    has_transactions = summary["transactions"] > 0
    summary["chargeback_rate"] = 0.0
    summary.loc[has_transactions, "chargeback_rate"] = (
        summary.loc[has_transactions, "chargebacks"] / summary.loc[has_transactions, "transactions"]
    )

    total_loss = summary["fraud_loss_usd"].sum()
    summary["share_of_fraud_loss"] = summary["fraud_loss_usd"] / total_loss if total_loss > 0 else 0.0

    return summary.reset_index()


def detection_metrics(
    scored: pd.DataFrame, chargebacks: pd.DataFrame, review_labels: list[str] = REVIEW_LABELS
) -> dict:
    """How well the review queue catches confirmed fraud.

    A transaction is "reviewed" if its risk label is in review_labels.
    A transaction is "fraud" if it appears in the chargebacks data.
    """
    outcomes = add_fraud_outcomes(scored, chargebacks)
    reviewed = outcomes["risk_label"].isin(review_labels)
    fraud = outcomes["is_chargeback"] == 1

    true_positives = int((reviewed & fraud).sum())
    false_positives = int((reviewed & ~fraud).sum())
    false_negatives = int((~reviewed & fraud).sum())
    true_negatives = int((~reviewed & ~fraud).sum())

    total_fraud = true_positives + false_negatives
    total_reviewed = true_positives + false_positives

    return {
        "transactions_reviewed": total_reviewed,
        "fraud_caught": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "true_negatives": true_negatives,
        "detection_rate": true_positives / total_fraud if total_fraud else 0.0,
        "review_precision": true_positives / total_reviewed if total_reviewed else 0.0,
        "fraud_loss_caught_usd": float(outcomes.loc[reviewed & fraud, "loss_amount_usd"].sum()),
        "fraud_loss_missed_usd": float(outcomes.loc[~reviewed & fraud, "loss_amount_usd"].sum()),
        "legit_amount_reviewed_usd": float(outcomes.loc[reviewed & ~fraud, "amount_usd"].sum()),
    }


def main() -> None:
    accounts, transactions, chargebacks = load_inputs()
    scored = score_transactions(transactions, accounts)

    print("\nTop 10 scored transactions\n")
    print(
        scored[
            [
                "transaction_id",
                "account_id",
                "amount_usd",
                "device_risk_score",
                "is_international",
                "velocity_24h",
                "prior_chargebacks",
                "risk_score",
                "risk_label",
            ]
        ]
        .sort_values(["risk_score", "amount_usd"], ascending=[False, False])
        .head(10)
        .to_string(index=False)
    )

    print("\nRisk summary by label\n")
    summary = summarize_results(scored, chargebacks).round(
        {"total_amount_usd": 2, "avg_amount_usd": 2, "fraud_loss_usd": 2, "chargeback_rate": 3, "share_of_fraud_loss": 3}
    )
    print(summary.to_string(index=False))

    metrics = detection_metrics(scored, chargebacks)
    print(f"\nReview performance (assumes {' and '.join(REVIEW_LABELS)} are reviewed, low is auto-approved)\n")
    rows = [
        ("Transactions sent to review", f"{metrics['transactions_reviewed']}"),
        ("Fraud caught (true positives)", f"{metrics['fraud_caught']}"),
        ("Fraud missed (false negatives)", f"{metrics['false_negatives']}"),
        ("Good transactions reviewed (false positives)", f"{metrics['false_positives']}"),
        ("Detection rate (share of fraud caught)", f"{metrics['detection_rate']:.1%}"),
        ("Review precision (share of reviews that were fraud)", f"{metrics['review_precision']:.1%}"),
        ("Fraud loss caught", f"${metrics['fraud_loss_caught_usd']:,.2f}"),
        ("Fraud loss missed", f"${metrics['fraud_loss_missed_usd']:,.2f}"),
        ("Legitimate purchase dollars sent to review", f"${metrics['legit_amount_reviewed_usd']:,.2f}"),
    ]
    for label, value in rows:
        print(f"  {label:<54}{value:>12}")

if __name__ == "__main__":
    main()
