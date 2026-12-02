from risk_rules import label_risk, score_transaction


def test_label_risk_thresholds():
    assert label_risk(10) == "low"
    assert label_risk(35) == "medium"
    assert label_risk(75) == "high"


def test_large_amount_adds_risk():
    tx = {
        "device_risk_score": 10,
        "is_international": 0,
        "amount_usd": 1200,
        "velocity_24h": 1,
        "failed_logins_24h": 0,
        "prior_chargebacks": 0,
    }
    assert score_transaction(tx) >= 25


# --- Direction tests for each risk signal -----------------------------------
# Each test changes ONE signal on an otherwise low-risk transaction and checks
# that the riskier value raises the score by the expected weight. The baseline
# has a large amount (+25) so a wrongly negative weight is not hidden by the
# 0 floor.


def _baseline_tx(**overrides):
    tx = {
        "device_risk_score": 10,
        "is_international": 0,
        "amount_usd": 1200,
        "velocity_24h": 1,
        "failed_logins_24h": 0,
        "prior_chargebacks": 0,
    }
    tx.update(overrides)
    return tx


BASELINE_SCORE = 25


def test_baseline_score():
    assert score_transaction(_baseline_tx()) == BASELINE_SCORE


def test_high_device_risk_adds_risk():
    assert score_transaction(_baseline_tx(device_risk_score=81)) == BASELINE_SCORE + 25


def test_high_device_risk_scores_above_medium_device_risk():
    high = score_transaction(_baseline_tx(device_risk_score=81))
    medium = score_transaction(_baseline_tx(device_risk_score=50))
    assert high > medium


def test_international_adds_risk():
    assert score_transaction(_baseline_tx(is_international=1)) == BASELINE_SCORE + 15


def test_high_velocity_adds_risk():
    assert score_transaction(_baseline_tx(velocity_24h=6)) == BASELINE_SCORE + 20


def test_high_velocity_scores_above_medium_velocity():
    high = score_transaction(_baseline_tx(velocity_24h=8))
    medium = score_transaction(_baseline_tx(velocity_24h=4))
    assert high > medium


def test_one_prior_chargeback_adds_risk():
    assert score_transaction(_baseline_tx(prior_chargebacks=1)) == BASELINE_SCORE + 5


def test_multiple_prior_chargebacks_add_risk():
    assert score_transaction(_baseline_tx(prior_chargebacks=2)) == BASELINE_SCORE + 20


# --- Label boundaries --------------------------------------------------------


def test_label_risk_exact_boundaries():
    assert label_risk(29) == "low"
    assert label_risk(30) == "medium"
    assert label_risk(59) == "medium"
    assert label_risk(60) == "high"


# --- End-to-end patterns -----------------------------------------------------


def test_known_fraud_pattern_is_high_risk():
    # Mirrors transaction 50003: gift cards from abroad on a risky device,
    # many recent transactions and failed logins. It became a $1,250 chargeback.
    tx = {
        "device_risk_score": 81,
        "is_international": 1,
        "amount_usd": 1250,
        "velocity_24h": 6,
        "failed_logins_24h": 5,
        "prior_chargebacks": 0,
    }
    assert label_risk(score_transaction(tx)) == "high"


def test_routine_domestic_purchase_is_low_risk():
    # Mirrors transaction 50001: a small grocery purchase on a trusted device.
    tx = {
        "device_risk_score": 8,
        "is_international": 0,
        "amount_usd": 45.2,
        "velocity_24h": 1,
        "failed_logins_24h": 0,
        "prior_chargebacks": 0,
    }
    assert label_risk(score_transaction(tx)) == "low"
