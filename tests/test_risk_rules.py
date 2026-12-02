from itertools import product

import pytest

from risk_rules import label_risk, score_transaction


def _tx(**overrides):
    """A transaction with no warning signs (scores 0), changed by overrides."""
    tx = {
        "device_risk_score": 0,
        "is_international": 0,
        "amount_usd": 0,
        "velocity_24h": 0,
        "failed_logins_24h": 0,
        "prior_chargebacks": 0,
    }
    tx.update(overrides)
    return tx


# --- Original tests -----------------------------------------------------------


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


# --- Each rule on its own, at and around every threshold ---------------------
# Each case turns on ONE signal and checks the exact points it adds. This
# catches a reversed sign, a changed weight, or a threshold moved by one.


@pytest.mark.parametrize(
    "value, expected",
    [(0, 0), (39, 0), (40, 10), (69, 10), (70, 25), (100, 25)],
)
def test_device_risk_points(value, expected):
    assert score_transaction(_tx(device_risk_score=value)) == expected


@pytest.mark.parametrize("value, expected", [(0, 0), (1, 15)])
def test_international_points(value, expected):
    assert score_transaction(_tx(is_international=value)) == expected


@pytest.mark.parametrize(
    "value, expected",
    [(0, 0), (499.99, 0), (500, 10), (999.99, 10), (1000, 25), (5000, 25)],
)
def test_amount_points(value, expected):
    assert score_transaction(_tx(amount_usd=value)) == expected


@pytest.mark.parametrize(
    "value, expected",
    [(0, 0), (2, 0), (3, 5), (5, 5), (6, 20), (15, 20)],
)
def test_velocity_points(value, expected):
    assert score_transaction(_tx(velocity_24h=value)) == expected


@pytest.mark.parametrize(
    "value, expected",
    [(0, 0), (1, 0), (2, 10), (4, 10), (5, 20), (12, 20)],
)
def test_failed_login_points(value, expected):
    assert score_transaction(_tx(failed_logins_24h=value)) == expected


@pytest.mark.parametrize(
    "value, expected",
    [(0, 0), (1, 5), (2, 20), (5, 20)],
)
def test_prior_chargeback_points(value, expected):
    assert score_transaction(_tx(prior_chargebacks=value)) == expected


# --- Combined signals and score limits ----------------------------------------


def test_signals_add_together():
    tx = _tx(device_risk_score=50, is_international=1, velocity_24h=3)
    assert score_transaction(tx) == 10 + 15 + 5


def test_score_below_cap_is_not_cut_short():
    # 25 + 15 + 25 + 20 + 10 = 95, just under the cap.
    tx = _tx(
        device_risk_score=80,
        is_international=1,
        amount_usd=1500,
        velocity_24h=6,
        failed_logins_24h=2,
    )
    assert score_transaction(tx) == 95


def test_score_is_capped_at_100():
    # Every signal at its worst adds up to 125 points.
    tx = _tx(
        device_risk_score=95,
        is_international=1,
        amount_usd=3000,
        velocity_24h=10,
        failed_logins_24h=8,
        prior_chargebacks=3,
    )
    assert score_transaction(tx) == 100


def test_no_warning_signs_scores_zero():
    assert score_transaction(_tx()) == 0


# Values on both sides of every threshold, used to try every combination.
SIGNAL_LEVELS = {
    "device_risk_score": [0, 40, 70],
    "is_international": [0, 1],
    "amount_usd": [0, 500, 1000],
    "velocity_24h": [0, 3, 6],
    "failed_logins_24h": [0, 2, 5],
    "prior_chargebacks": [0, 1, 2],
}


def _all_combinations():
    names = list(SIGNAL_LEVELS)
    for values in product(*SIGNAL_LEVELS.values()):
        yield dict(zip(names, values))


def test_score_always_between_0_and_100():
    for tx in _all_combinations():
        assert 0 <= score_transaction(tx) <= 100, tx


def test_riskier_signal_never_lowers_score():
    # For every combination, raising any one signal to its next level must
    # never reduce the score. A reversed rule would break this.
    for tx in _all_combinations():
        base = score_transaction(tx)
        for name, levels in SIGNAL_LEVELS.items():
            position = levels.index(tx[name])
            if position + 1 < len(levels):
                riskier = dict(tx, **{name: levels[position + 1]})
                assert score_transaction(riskier) >= base, (tx, name)


# --- Label boundaries ---------------------------------------------------------


@pytest.mark.parametrize(
    "score, expected",
    [(0, "low"), (29, "low"), (30, "medium"), (59, "medium"), (60, "high"), (100, "high")],
)
def test_label_risk_boundaries(score, expected):
    assert label_risk(score) == expected


# --- Realistic patterns -------------------------------------------------------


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
