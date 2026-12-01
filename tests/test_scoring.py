import io

import numpy as np
import pandas as pd
import pytest

from src.scoring import (
    MODELS_DIR, TIER_LABELS, assign_tier, load_models, load_tier_boundaries,
    save_tier_boundaries, score_transactions,
)
from tests.sample_data import SAMPLE_CLEAN_ROWS, SAMPLE_CSV, SAMPLE_CUSTOMERS

MODELS_PRESENT = (MODELS_DIR / "xgb_two_stage_clf_360.json").exists()
needs_models = pytest.mark.skipif(not MODELS_PRESENT, reason="trained models not found in models/")


BOUNDS = {"b25": 10.0, "b50": 20.0, "b75": 30.0}


def test_tier_labels_are_ordered_bronze_to_platinum():
    assert TIER_LABELS == ["Bronze", "Silver", "Gold", "Platinum"]


@pytest.mark.parametrize("value, expected", [
    (5.0, "Bronze"),
    (10.0, "Bronze"),      # boundaries are inclusive on the lower tier
    (10.01, "Silver"),
    (20.0, "Silver"),
    (25.0, "Gold"),
    (35.0, "Platinum"),
])
def test_assign_tier_uses_boundaries(value, expected):
    tier = assign_tier(pd.Series([value]), BOUNDS)
    assert str(tier[0]) == expected


def test_assign_tier_handles_zero_predictions_as_bronze():
    tier = assign_tier(pd.Series([0.0]), BOUNDS)
    assert str(tier[0]) == "Bronze"


def test_save_tier_boundaries_computes_quartiles_of_training_scores(tmp_path):
    retention = tmp_path / "retention_list.csv"
    pd.DataFrame({"pred_clv_360": np.arange(1, 101, dtype=float)}).to_csv(retention, index=False)

    bounds = save_tier_boundaries(models_dir=tmp_path, retention_path=retention)

    assert bounds["b25"] == pytest.approx(25.75)
    assert bounds["b50"] == pytest.approx(50.5)
    assert bounds["b75"] == pytest.approx(75.25)
    assert (tmp_path / "value_tier_boundaries.json").exists()


def test_saved_boundaries_round_trip(tmp_path):
    retention = tmp_path / "retention_list.csv"
    pd.DataFrame({"pred_clv_360": np.arange(1, 101, dtype=float)}).to_csv(retention, index=False)
    saved = save_tier_boundaries(models_dir=tmp_path, retention_path=retention)

    import json
    loaded = json.loads((tmp_path / "value_tier_boundaries.json").read_text())
    assert loaded["b50"] == pytest.approx(saved["b50"])


@needs_models
def test_load_models_returns_all_expected_components():
    models = load_models(MODELS_DIR)
    assert set(models.keys()) == {180, 360}
    for h in (180, 360):
        assert "classifier" in models[h] and "regressor" in models[h]
        assert set(models[h]["quantiles"].keys()) == {10, 50, 90}


@needs_models
def test_saved_boundaries_match_the_training_retention_list():
    """The boundaries used by the API must reproduce the tiers from training exactly."""
    bounds = load_tier_boundaries(MODELS_DIR)
    retention = pd.read_csv(MODELS_DIR.parent / "data" / "processed" / "retention_list.csv")
    recomputed = assign_tier(retention["pred_clv_360"], bounds).astype(str)
    assert (recomputed == retention["value_tier"].astype(str)).all()


@needs_models
def test_score_transactions_end_to_end_on_sample():
    raw = pd.read_csv(io.StringIO(SAMPLE_CSV), dtype={"Invoice": "string", "StockCode": "string"})
    models = load_models(MODELS_DIR)
    bounds = load_tier_boundaries(MODELS_DIR)

    scored, cutoff, n_clean = score_transactions(raw, models, bounds)

    assert n_clean == SAMPLE_CLEAN_ROWS
    assert len(scored) == SAMPLE_CUSTOMERS
    assert cutoff == pd.Timestamp("2010-03-06")  # latest date (Mar 5) plus one day
    assert set(scored["value_tier"].astype(str)).issubset(set(TIER_LABELS))
    assert (scored["pred_clv_360"] >= 0).all()
    # Quantile bands must be ordered: P10 <= P50 <= P90
    assert (scored["pred_clv_360_p10"] <= scored["pred_clv_360_p50"] + 1e-6).all()
    assert (scored["pred_clv_360_p50"] <= scored["pred_clv_360_p90"] + 1e-6).all()


@needs_models
def test_quantile_bands_are_never_negative():
    """Revenue can't be negative. Converting log-scale predictions back used to produce
    values a few pence below zero for most customers."""
    raw = pd.read_csv(io.StringIO(SAMPLE_CSV), dtype={"Invoice": "string", "StockCode": "string"})
    scored, _, _ = score_transactions(raw, load_models(MODELS_DIR), load_tier_boundaries(MODELS_DIR))
    band_cols = [c for c in scored.columns if "_p10" in c or "_p50" in c or "_p90" in c]
    assert len(band_cols) == 6
    assert (scored[band_cols] >= 0).all().all()
