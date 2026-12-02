import pandas as pd
import pytest

from analyze_fraud import (
    detection_metrics,
    load_inputs,
    score_transactions,
    summarize_results,
)


# --- Reporting calculations on a small hand-built example --------------------
#
#   id  label   amount  fraud?  loss
#   1   low      100    no
#   2   low       50    yes      50   <- missed fraud (false negative)
#   3   medium   500    no            <- good customer reviewed (false positive)
#   4   medium   300    yes     300
#   5   high    1000    yes     900   <- partial loss
#
# Under the default policy (medium + high reviewed): TP=2, FP=1, FN=1, TN=1.


@pytest.fixture
def scored():
    return pd.DataFrame(
        {
            "transaction_id": [1, 2, 3, 4, 5],
            "amount_usd": [100.0, 50.0, 500.0, 300.0, 1000.0],
            "risk_label": ["low", "low", "medium", "medium", "high"],
        }
    )


@pytest.fixture
def chargebacks():
    return pd.DataFrame(
        {
            "transaction_id": [2, 4, 5],
            "loss_amount_usd": [50.0, 300.0, 900.0],
        }
    )


def _row(summary, label):
    return summary.set_index("risk_label").loc[label]


def test_summary_lists_low_medium_high_in_order(scored, chargebacks):
    summary = summarize_results(scored, chargebacks)
    assert list(summary["risk_label"]) == ["low", "medium", "high"]


def test_summary_counts_and_dollars(scored, chargebacks):
    summary = summarize_results(scored, chargebacks)

    low = _row(summary, "low")
    assert low["transactions"] == 2
    assert low["total_amount_usd"] == 150.0
    assert low["avg_amount_usd"] == 75.0
    assert low["chargebacks"] == 1
    assert low["fraud_loss_usd"] == 50.0
    assert low["chargeback_rate"] == 0.5

    medium = _row(summary, "medium")
    assert medium["transactions"] == 2
    assert medium["chargebacks"] == 1
    assert medium["fraud_loss_usd"] == 300.0

    high = _row(summary, "high")
    assert high["transactions"] == 1
    assert high["fraud_loss_usd"] == 900.0
    assert high["chargeback_rate"] == 1.0


def test_summary_share_of_fraud_loss(scored, chargebacks):
    summary = summarize_results(scored, chargebacks)
    assert summary["share_of_fraud_loss"].sum() == pytest.approx(1.0)
    assert _row(summary, "high")["share_of_fraud_loss"] == pytest.approx(900 / 1250)


def test_summary_shows_empty_label_as_zeros(scored, chargebacks):
    # Drop the only high-risk transaction: "high" must still appear, with zeros.
    summary = summarize_results(scored[scored["risk_label"] != "high"], chargebacks)
    high = _row(summary, "high")
    assert list(summary["risk_label"]) == ["low", "medium", "high"]
    assert high["transactions"] == 0
    assert high["fraud_loss_usd"] == 0
    assert high["chargeback_rate"] == 0
    assert not summary.isna().any().any()


def test_summary_with_no_fraud_has_no_errors(scored):
    no_chargebacks = pd.DataFrame({"transaction_id": [], "loss_amount_usd": []})
    summary = summarize_results(scored, no_chargebacks)
    assert summary["fraud_loss_usd"].sum() == 0
    assert summary["share_of_fraud_loss"].sum() == 0
    assert not summary.isna().any().any()


def test_detection_metrics_default_policy(scored, chargebacks):
    m = detection_metrics(scored, chargebacks)
    assert m["transactions_reviewed"] == 3
    assert m["fraud_caught"] == 2
    assert m["false_positives"] == 1
    assert m["false_negatives"] == 1
    assert m["true_negatives"] == 1
    assert m["detection_rate"] == pytest.approx(2 / 3)
    assert m["review_precision"] == pytest.approx(2 / 3)
    assert m["fraud_loss_caught_usd"] == 1200.0
    assert m["fraud_loss_missed_usd"] == 50.0
    assert m["legit_amount_reviewed_usd"] == 500.0


def test_detection_metrics_high_only_policy(scored, chargebacks):
    m = detection_metrics(scored, chargebacks, review_labels=["high"])
    assert m["transactions_reviewed"] == 1
    assert m["fraud_caught"] == 1
    assert m["false_positives"] == 0
    assert m["false_negatives"] == 2
    assert m["detection_rate"] == pytest.approx(1 / 3)
    assert m["review_precision"] == 1.0
    assert m["fraud_loss_missed_usd"] == 350.0


def test_detection_metrics_with_nothing_reviewed_or_no_fraud(scored):
    no_chargebacks = pd.DataFrame({"transaction_id": [], "loss_amount_usd": []})
    m = detection_metrics(scored, no_chargebacks, review_labels=[])
    assert m["detection_rate"] == 0.0
    assert m["review_precision"] == 0.0
    assert m["true_negatives"] == 5


# --- End-to-end on the provided data -----------------------------------------


@pytest.fixture(scope="module")
def real_results():
    accounts, transactions, chargebacks = load_inputs()
    return score_transactions(transactions, accounts), chargebacks


def test_chargeback_file_matches_transaction_flag():
    # Sanity check on the inputs: both sources agree on which transactions were fraud.
    _, transactions, chargebacks = load_inputs()
    flagged = set(transactions.loc[transactions["chargeback_within_60d"] == 1, "transaction_id"])
    assert flagged == set(chargebacks["transaction_id"])


def test_end_to_end_known_transactions(real_results):
    scored, _ = real_results
    by_id = scored.set_index("transaction_id")
    assert by_id.loc[50003, "risk_score"] == 100  # obvious fraud
    assert by_id.loc[50003, "risk_label"] == "high"
    assert by_id.loc[50008, "risk_score"] == 50  # borderline fraud
    assert by_id.loc[50008, "risk_label"] == "medium"
    assert by_id.loc[50001, "risk_score"] == 0  # routine grocery purchase
    assert by_id.loc[50001, "risk_label"] == "low"


def test_end_to_end_every_fraud_is_reviewed(real_results):
    scored, chargebacks = real_results
    fraud = scored[scored["transaction_id"].isin(chargebacks["transaction_id"])]
    assert len(fraud) == 8
    assert set(fraud["risk_label"]) <= {"medium", "high"}


def test_end_to_end_summary(real_results):
    scored, chargebacks = real_results
    summary = summarize_results(scored, chargebacks).set_index("risk_label")
    assert summary["transactions"].to_dict() == {"low": 9, "medium": 4, "high": 7}
    assert summary["chargebacks"].to_dict() == {"low": 0, "medium": 1, "high": 7}
    assert summary.loc["low", "fraud_loss_usd"] == pytest.approx(0.0)
    assert summary.loc["medium", "fraud_loss_usd"] == pytest.approx(620.0)
    assert summary.loc["high", "fraud_loss_usd"] == pytest.approx(4234.98)


def test_end_to_end_detection_metrics(real_results):
    scored, chargebacks = real_results
    m = detection_metrics(scored, chargebacks)
    assert m["fraud_caught"] == 8
    assert m["false_negatives"] == 0
    assert m["false_positives"] == 3
    assert m["detection_rate"] == 1.0
    assert m["review_precision"] == pytest.approx(8 / 11)
    assert m["fraud_loss_caught_usd"] == pytest.approx(4854.98)
    assert m["fraud_loss_missed_usd"] == pytest.approx(0.0)
    assert m["legit_amount_reviewed_usd"] == pytest.approx(5160.0)
