import io

import numpy as np
import pandas as pd
import pytest

from src.explain import build_explainers, explain_customer
from src.features import FEATURE_COLS
from src.scoring import MODELS_DIR, load_models, prepare_upload
from tests.sample_data import SAMPLE_CSV

MODELS_PRESENT = (MODELS_DIR / "xgb_two_stage_clf_360.json").exists()
pytestmark = pytest.mark.skipif(not MODELS_PRESENT, reason="trained models not found in models/")


@pytest.fixture(scope="module")
def models():
    return load_models(MODELS_DIR)


@pytest.fixture(scope="module")
def explainers(models):
    return build_explainers(models)


@pytest.fixture(scope="module")
def customer_row():
    raw = pd.read_csv(io.StringIO(SAMPLE_CSV), dtype={"Invoice": "string", "StockCode": "string"})
    fold, _, _ = prepare_upload(raw)
    return fold[fold["customer_id"] == 17850].reset_index(drop=True)


def _sigmoid(x):
    return 1 / (1 + np.exp(-x))


@pytest.mark.parametrize("horizon", [180, 360])
def test_purchase_stage_explanation_adds_up_to_the_model_probability(models, explainers, customer_row, horizon):
    result = explain_customer(customer_row, models, explainers, horizon)
    stage = result["purchase_stage"]
    total = stage["base_value"] + sum(d["shap"] for d in stage["drivers"]) + stage["other_shap"]
    assert total == pytest.approx(stage["output_value"], abs=1e-4)
    # The classifier's output is on the log-odds scale, so the sigmoid must give its probability
    assert _sigmoid(stage["output_value"]) == pytest.approx(result["probability_of_purchase"], abs=1e-4)


@pytest.mark.parametrize("horizon", [180, 360])
def test_spend_stage_explanation_adds_up_to_the_model_spend(models, explainers, customer_row, horizon):
    result = explain_customer(customer_row, models, explainers, horizon)
    stage = result["spend_stage"]
    total = stage["base_value"] + sum(d["shap"] for d in stage["drivers"]) + stage["other_shap"]
    assert total == pytest.approx(stage["output_value"], abs=1e-4)
    # The regressor predicts log(1 + spend), so expm1 must give the expected spend
    assert np.expm1(stage["output_value"]) == pytest.approx(result["expected_spend_if_purchase"], rel=1e-3)


def test_forecast_is_probability_times_expected_spend(models, explainers, customer_row):
    r = explain_customer(customer_row, models, explainers, 360)
    assert r["forecast"] == pytest.approx(r["probability_of_purchase"] * r["expected_spend_if_purchase"])


def test_forecast_matches_the_scoring_pipeline(models, explainers, customer_row):
    """The explanation must describe the same number the retention list reports."""
    from src.scoring import load_tier_boundaries, score_features
    scored = score_features(customer_row, models, load_tier_boundaries(MODELS_DIR))
    r = explain_customer(customer_row, models, explainers, 360)
    assert r["forecast"] == pytest.approx(float(scored["pred_clv_360"].iloc[0]), rel=1e-4)


def test_drivers_are_ranked_by_absolute_impact_and_use_real_feature_names(models, explainers, customer_row):
    drivers = explain_customer(customer_row, models, explainers, 360, top_n=8)["purchase_stage"]["drivers"]
    assert len(drivers) == 8
    impacts = [abs(d["shap"]) for d in drivers]
    assert impacts == sorted(impacts, reverse=True)
    assert all(d["feature"] in FEATURE_COLS for d in drivers)


def test_asking_for_more_drivers_than_features_returns_all_with_no_remainder(models, explainers, customer_row):
    stage = explain_customer(customer_row, models, explainers, 360, top_n=50)["spend_stage"]
    assert len(stage["drivers"]) == len(FEATURE_COLS)
    assert stage["other_shap"] == 0.0
