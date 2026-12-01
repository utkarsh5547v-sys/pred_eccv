import numpy as np
import pandas as pd
import pytest

from src.evaluation import (
    decile_lift, evaluate, mae, normalized_gini, r2, rmse, top_k_capture,
)


def test_point_error_metrics_on_known_values():
    actual = [1.0, 2.0, 3.0]
    predicted = [1.0, 2.0, 5.0]
    assert mae(actual, predicted) == pytest.approx(2 / 3)
    assert rmse(actual, predicted) == pytest.approx(np.sqrt(4 / 3))
    assert r2(actual, actual) == pytest.approx(1.0)


def test_perfect_ranking_has_normalized_gini_of_one():
    actual = np.array([5.0, 1.0, 0.0, 20.0, 3.0])
    assert normalized_gini(actual, actual) == pytest.approx(1.0)


def test_reversed_ranking_scores_worse_than_perfect():
    actual = np.array([1.0, 2.0, 3.0, 4.0, 10.0])
    reversed_pred = -actual
    assert normalized_gini(actual, reversed_pred) < 0.5


def test_gini_is_nan_when_all_actuals_are_zero():
    zeros = np.zeros(5)
    assert np.isnan(normalized_gini(zeros, np.arange(5.0)))


def test_top_k_capture_counts_the_highest_predicted_customers():
    actual = np.array([100.0, 1.0, 1.0, 1.0, 1.0])
    predicted = np.array([9.0, 8.0, 7.0, 6.0, 5.0])
    # top 20% of 5 customers is 1 customer, the one predicted highest (actual 100)
    assert top_k_capture(actual, predicted, k=0.2) == pytest.approx(100 / 104)


def test_top_k_capture_is_nan_for_zero_total():
    assert np.isnan(top_k_capture(np.zeros(4), np.arange(4.0), k=0.5))


def test_decile_lift_has_ten_bins_and_declines_for_a_good_model():
    actual = np.arange(1, 101, dtype=float)
    lift = decile_lift(actual, actual)
    assert len(lift) == 10
    assert lift.iloc[0] > 1.0           # top decile beats the overall average
    assert lift.iloc[0] > lift.iloc[-1]


def test_evaluate_returns_one_row_per_group():
    rows = []
    for cutoff in ["2010-06-01", "2010-09-01"]:
        for model in ["a", "b"]:
            for i in range(20):
                rows.append({"cutoff_date": pd.Timestamp(cutoff), "horizon": 360,
                             "model": model, "actual": float(i), "predicted": float(i)})
    result = evaluate(pd.DataFrame(rows))
    assert len(result) == 4
    assert set(["mae", "rmse", "r2", "normalized_gini", "top20_capture"]).issubset(result.columns)
