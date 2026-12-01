"""Load the trained models and score customers.

Mirrors notebook 06 exactly: two-stage point estimates, P10/P50/P90 quantile bands,
fixed quartile value tiers, and the at-risk high-value flag.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBClassifier, XGBRegressor

from src.cleaning import clean_transactions
from src.features import FEATURE_COLS, build_customer_features, prepare_feature_matrix

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = PROJECT_ROOT / "models"
RETENTION_LIST_PATH = PROJECT_ROOT / "data" / "processed" / "retention_list.csv"

HORIZONS = [180, 360]
QUANTILES = [10, 50, 90]
TIER_LABELS = ["Bronze", "Silver", "Gold", "Platinum"]


def _load_xgb(path: Path, cls):
    """Load XGBoost's native JSON format. Unlike pickled .joblib files, this doesn't depend
    on the XGBoost version or Python version that saved the model."""
    model = cls()
    model.load_model(path)
    return model


def load_models(models_dir: Path = MODELS_DIR) -> dict:
    """Returns {horizon: {"classifier", "regressor", "quantiles": {10, 50, 90}}}."""
    models = {}
    for h in HORIZONS:
        models[h] = {
            "classifier": _load_xgb(models_dir / f"xgb_two_stage_clf_{h}.json", XGBClassifier),
            "regressor": _load_xgb(models_dir / f"xgb_two_stage_reg_{h}.json", XGBRegressor),
            "quantiles": {
                q: _load_xgb(models_dir / f"xgb_quantile_{q}_{h}.json", XGBRegressor)
                for q in QUANTILES
            },
        }
    return models


def save_tier_boundaries(models_dir: Path = MODELS_DIR,
                         retention_path: Path = RETENTION_LIST_PATH) -> dict:
    """One-off: derive the quartile cutoffs from the training-time retention list and save
    them. Run once after training; every upload then uses these same fixed boundaries."""
    scored = pd.read_csv(retention_path)
    b25, b50, b75 = (float(np.quantile(scored["pred_clv_360"], q)) for q in (0.25, 0.5, 0.75))
    boundaries = {"b25": b25, "b50": b50, "b75": b75,
                  "source": str(retention_path.name),
                  "n_customers": int(len(scored))}
    with open(models_dir / "value_tier_boundaries.json", "w") as f:
        json.dump(boundaries, f, indent=2)
    return boundaries


def load_tier_boundaries(models_dir: Path = MODELS_DIR) -> dict:
    with open(models_dir / "value_tier_boundaries.json") as f:
        return json.load(f)


def assign_tier(predicted: pd.Series, boundaries: dict) -> pd.Categorical:
    bins = [-np.inf, boundaries["b25"], boundaries["b50"], boundaries["b75"], np.inf]
    return pd.cut(predicted, bins=bins, labels=TIER_LABELS, right=True)


def score_features(fold: pd.DataFrame, models: dict, boundaries: dict) -> pd.DataFrame:
    """fold: output of build_customer_features + prepare_feature_matrix."""
    X = fold[FEATURE_COLS]
    out = fold[["customer_id", "frequency", "monetary", "recency_days", "gap_anomaly"]].copy()

    for h in HORIZONS:
        m = models[h]
        out[f"pred_clv_{h}"] = m["classifier"].predict_proba(X)[:, 1] * np.expm1(m["regressor"].predict(X))
        for q in QUANTILES:
            # Converting back from log scale can land a few pence below zero. Revenue cannot
            # be negative, so floor the bands at 0.
            out[f"pred_clv_{h}_p{q}"] = np.clip(np.expm1(m["quantiles"][q].predict(X)), 0, None)

    out["value_tier"] = assign_tier(out["pred_clv_360"], boundaries)
    out["at_risk_high_value"] = (
        out["value_tier"].isin(["Gold", "Platinum"]) & (out["gap_anomaly"] == 1)
    )
    return out


def prepare_upload(raw: pd.DataFrame):
    """Clean an uploaded transaction table and build the customer feature matrix.

    The cutoff is the latest transaction date plus one day, so every transaction in the
    upload counts as history, matching how training used a cutoff just after its data.
    Returns (feature_matrix, cutoff, cleaned_row_count).
    """
    txns = clean_transactions(raw)
    cutoff = txns["invoice_timestamp"].max().normalize() + pd.Timedelta(days=1)
    feats = build_customer_features(txns, cutoff)
    return prepare_feature_matrix(feats), cutoff, len(txns)


def score_transactions(raw: pd.DataFrame, models: dict, boundaries: dict):
    """Clean, featurize, and score an uploaded transaction table.
    Returns (scored_df, cutoff, cleaned_row_count)."""
    fold, cutoff, n_clean = prepare_upload(raw)
    return score_features(fold, models, boundaries), cutoff, n_clean
