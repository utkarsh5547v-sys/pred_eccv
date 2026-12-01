"""Feature and target tests. Expected values are worked out by hand below.

Customer 1 orders (all before cutoff 2010-03-01):
  Jan 1   order A: 2 products, qty 10, revenue 100
  Jan 11  order B: 1 product,  qty 5,  revenue 50
  Feb 1   order C: 1 product,  qty 3,  revenue 30
Customer 2: single order Feb 15, qty 2, revenue 20.

Gaps for customer 1: Jan1->Jan11 = 10 days, Jan11->Feb1 = 21 days.
  mean = 15.5, sample std = sqrt(60.5) = 7.778
  anomaly threshold = 15.5 + 1.5 * 7.778 = 27.17
  recency at cutoff = Mar 1 - Feb 1 = 28 days  -> 28 > 27.17, so gap_anomaly = 1
"""
import numpy as np
import pandas as pd
import pytest

from src.features import (
    FEATURE_COLS, build_customer_features, build_targets, prepare_feature_matrix,
)

CUTOFF = pd.Timestamp("2010-03-01")


@pytest.fixture
def history():
    return pd.DataFrame({
        "invoice":           ["A", "A", "B", "C", "D"],
        "stock_code":        ["s1", "s2", "s1", "s3", "s4"],
        "quantity":          [6, 4, 5, 3, 2],
        "revenue":           [60.0, 40.0, 50.0, 30.0, 20.0],
        "customer_id":       [1, 1, 1, 1, 2],
        "invoice_timestamp": pd.to_datetime([
            "2010-01-01", "2010-01-01", "2010-01-11", "2010-02-01", "2010-02-15"]),
    })


@pytest.fixture
def features(history):
    return build_customer_features(history, CUTOFF).set_index("customer_id")


def test_frequency_and_monetary_for_repeat_customer(features):
    c1 = features.loc[1]
    assert c1["frequency"] == 3
    assert c1["monetary"] == pytest.approx(180.0)
    assert c1["avg_order_value"] == pytest.approx(60.0)


def test_basket_features(features):
    c1 = features.loc[1]
    assert c1["avg_qty_per_order"] == pytest.approx(6.0)               # (10 + 5 + 3) / 3
    assert c1["avg_distinct_products_per_order"] == pytest.approx(4 / 3)  # (2 + 1 + 1) / 3


def test_recency_and_tenure(features):
    c1 = features.loc[1]
    assert c1["recency_days"] == 28   # Feb 1 to Mar 1
    assert c1["tenure_days"] == 59    # Jan 1 to Mar 1


def test_gap_statistics(features):
    c1 = features.loc[1]
    assert c1["mean_gap_days"] == pytest.approx(15.5)
    assert c1["std_gap_days"] == pytest.approx(np.sqrt(60.5), rel=1e-6)


def test_gap_anomaly_flags_customer_quieter_than_their_own_rhythm(features):
    assert features.loc[1, "gap_anomaly"] == 1


def test_single_purchase_customer_has_no_gap_history(features):
    c2 = features.loc[2]
    assert c2["frequency"] == 1
    assert np.isnan(c2["mean_gap_days"])
    assert np.isnan(c2["std_gap_days"])
    assert np.isnan(c2["gap_anomaly"])


def test_rolling_window_only_counts_recent_revenue(features):
    # 30-day window starts Jan 30, so only the Feb 1 order (30) counts for customer 1
    assert features.loc[1, "rev_last_30d"] == pytest.approx(30.0)
    assert features.loc[2, "rev_last_30d"] == pytest.approx(20.0)


def test_prepare_feature_matrix_flags_and_fills_single_purchase_customers(features):
    prepared = prepare_feature_matrix(features.reset_index())
    prepared = prepared.set_index("customer_id")
    assert prepared.loc[2, "is_single_purchase"] == 1
    assert prepared.loc[1, "is_single_purchase"] == 0
    # Nulls for single-purchase customers are filled with 0, and the flag keeps the info
    assert prepared.loc[2, "mean_gap_days"] == 0
    assert prepared.loc[2, "gap_anomaly"] == 0
    assert prepared[FEATURE_COLS].isna().sum().sum() == 0


def test_feature_cols_match_what_the_models_were_trained_on(features):
    prepared = prepare_feature_matrix(features.reset_index())
    missing = [c for c in FEATURE_COLS if c not in prepared.columns]
    assert missing == []


def test_targets_exclude_the_cutoff_instant_and_respect_horizons():
    """Revenue is counted strictly after the cutoff and up to cutoff + horizon.
    Expected for customer 1: 10 in the 180-day window; 10 + 5 = 15 in the 360-day window."""
    txns = pd.DataFrame({
        "customer_id":       [1, 1, 1, 1],
        "revenue":           [999.0, 10.0, 5.0, 77.0],
        "invoice_timestamp": pd.to_datetime([
            "2010-03-01",        # exactly the cutoff: excluded
            "2010-03-02",        # inside 180 days
            "2010-09-01",        # after 180 days, inside 360
            "2011-06-01",        # after 360 days: excluded
        ]),
    })
    horizons = {"clv_180": 180, "clv_360": 360}
    targets = build_targets(txns, CUTOFF, pd.Series([1, 2]), horizons).set_index("customer_id")

    assert targets.loc[1, "clv_180"] == pytest.approx(10.0)
    assert targets.loc[1, "clv_360"] == pytest.approx(15.0)


def test_customer_with_no_future_purchases_gets_zero_target():
    txns = pd.DataFrame({
        "customer_id": [1],
        "revenue": [10.0],
        "invoice_timestamp": pd.to_datetime(["2010-03-02"]),
    })
    targets = build_targets(txns, CUTOFF, pd.Series([99]), {"clv_180": 180, "clv_360": 360})
    assert targets.loc[0, "clv_180"] == 0.0
    assert targets.loc[0, "clv_360"] == 0.0
