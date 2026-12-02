"""Budget what-if tests.

Worked example used throughout: five customers forecast at 100, 50, 30, 10 and 10
(mean 40), a 6.0 budget at 2.0 per contact -> 3 customers contacted, spend 6.0, 10% uplift.

  uniform: 3 customers x mean 40          = 120 forecast revenue -> 12 extra, net  6.0
  top-N:   100 + 50 + 30                  = 180 forecast revenue -> 18 extra, net 12.0
"""
import pandas as pd
import pytest

from src.app.whatif import TOP_N, UNIFORM, compare_strategies

FORECASTS = pd.Series([100.0, 50.0, 30.0, 10.0, 10.0])


def _row(df, strategy):
    return df[df["strategy"] == strategy].iloc[0]


def test_contacts_are_limited_by_budget_over_cost():
    df = compare_strategies(FORECASTS, budget=6.0, cost_per_contact=2.0, uplift_rate=0.10)
    assert (df["customers_contacted"] == 3).all()
    assert (df["spend"] == 6.0).all()


def test_uniform_strategy_uses_the_average_forecast():
    row = _row(compare_strategies(FORECASTS, 6.0, 2.0, 0.10), UNIFORM)
    assert row["forecast_revenue_of_contacted"] == pytest.approx(120.0)
    assert row["expected_extra_revenue"] == pytest.approx(12.0)
    assert row["net_gain"] == pytest.approx(6.0)


def test_top_n_strategy_picks_the_highest_forecasts():
    row = _row(compare_strategies(FORECASTS, 6.0, 2.0, 0.10), TOP_N)
    assert row["forecast_revenue_of_contacted"] == pytest.approx(180.0)
    assert row["expected_extra_revenue"] == pytest.approx(18.0)
    assert row["net_gain"] == pytest.approx(12.0)


def test_roi_is_net_gain_over_spend():
    df = compare_strategies(FORECASTS, 6.0, 2.0, 0.10)
    assert _row(df, TOP_N)["roi"] == pytest.approx(12.0 / 6.0)
    assert _row(df, UNIFORM)["roi"] == pytest.approx(6.0 / 6.0)


def test_break_even_uplift_is_spend_over_forecast_revenue():
    df = compare_strategies(FORECASTS, 6.0, 2.0, 0.10)
    assert _row(df, TOP_N)["break_even_uplift"] == pytest.approx(6.0 / 180.0)
    assert _row(df, UNIFORM)["break_even_uplift"] == pytest.approx(6.0 / 120.0)


def test_at_break_even_uplift_net_gain_is_zero():
    first = _row(compare_strategies(FORECASTS, 6.0, 2.0, 0.10), TOP_N)
    at_break_even = compare_strategies(FORECASTS, 6.0, 2.0, first["break_even_uplift"])
    assert _row(at_break_even, TOP_N)["net_gain"] == pytest.approx(0.0, abs=1e-9)


def test_top_n_never_earns_less_than_uniform():
    df = compare_strategies(FORECASTS, 4.0, 2.0, 0.05)
    assert _row(df, TOP_N)["net_gain"] >= _row(df, UNIFORM)["net_gain"]


def test_budget_covering_everyone_makes_both_strategies_identical():
    df = compare_strategies(FORECASTS, budget=1000.0, cost_per_contact=2.0, uplift_rate=0.10)
    assert (df["customers_contacted"] == len(FORECASTS)).all()
    assert _row(df, TOP_N)["net_gain"] == pytest.approx(_row(df, UNIFORM)["net_gain"])


def test_budget_too_small_for_one_contact_gives_zero_spend_and_no_roi():
    df = compare_strategies(FORECASTS, budget=1.0, cost_per_contact=2.0, uplift_rate=0.10)
    assert (df["customers_contacted"] == 0).all()
    assert (df["spend"] == 0).all()
    assert df["roi"].isna().all()


def test_missing_forecasts_are_ignored():
    with_gap = pd.Series([100.0, None, 50.0])
    df = compare_strategies(with_gap, budget=100.0, cost_per_contact=1.0, uplift_rate=0.1)
    assert (df["customers_contacted"] == 2).all()


@pytest.mark.parametrize("kwargs", [
    {"budget": 10, "cost_per_contact": 0, "uplift_rate": 0.1},
    {"budget": 10, "cost_per_contact": -1, "uplift_rate": 0.1},
    {"budget": -5, "cost_per_contact": 1, "uplift_rate": 0.1},
    {"budget": 10, "cost_per_contact": 1, "uplift_rate": 1.5},
    {"budget": 10, "cost_per_contact": 1, "uplift_rate": -0.1},
])
def test_invalid_inputs_raise(kwargs):
    with pytest.raises(ValueError):
        compare_strategies(FORECASTS, **kwargs)
