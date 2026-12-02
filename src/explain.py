"""SHAP explanations for a single customer's forecast.

The forecast is a product of two XGBoost models:

    forecast = P(customer buys in the horizon)  x  expected spend if they do buy

A product doesn't decompose into one additive SHAP chart, so each stage is explained
separately and honestly:

    purchase stage  - classifier, SHAP values on the log-odds of buying
    spend stage     - regressor,  SHAP values on log(1 + spend in GBP)

In both, a positive value pushes the customer's score UP relative to the average
customer, and a negative value pushes it DOWN.
"""
import numpy as np
import pandas as pd

from src.features import FEATURE_COLS

PURCHASE_SCALE = "log-odds of buying in the horizon"
SPEND_SCALE = "log(1 + spend in GBP) if they buy"


def build_explainers(models: dict) -> dict:
    """One TreeExplainer per stage per horizon. Built once and reused: creating them is
    the slow part, explaining a single customer afterwards is fast."""
    import shap  # imported here so the API starts quickly and only pays for SHAP when used

    return {
        h: {
            "classifier": shap.TreeExplainer(m["classifier"]),
            "regressor": shap.TreeExplainer(m["regressor"]),
        }
        for h, m in models.items()
    }


def _stage(explainer, X: pd.DataFrame, scale: str, top_n: int) -> dict:
    values = np.asarray(explainer.shap_values(X))[0]
    base = float(np.ravel(explainer.expected_value)[0])
    feature_values = X.iloc[0].to_numpy(dtype=float)

    order = np.argsort(-np.abs(values))
    top, rest = order[:top_n], order[top_n:]
    return {
        "scale": scale,
        "base_value": base,
        "output_value": base + float(values.sum()),
        "drivers": [
            {"feature": FEATURE_COLS[i], "value": float(feature_values[i]), "shap": float(values[i])}
            for i in top
        ],
        "other_shap": float(values[rest].sum()) if len(rest) else 0.0,
    }


def explain_customer(row: pd.DataFrame, models: dict, explainers: dict,
                     horizon: int, top_n: int = 8) -> dict:
    """row: a single-row frame containing FEATURE_COLS."""
    X = row[FEATURE_COLS]
    clf, reg = models[horizon]["classifier"], models[horizon]["regressor"]

    p_buy = float(clf.predict_proba(X)[0, 1])
    spend_if_buy = float(np.expm1(reg.predict(X)[0]))

    return {
        "horizon_days": horizon,
        "probability_of_purchase": p_buy,
        "expected_spend_if_purchase": spend_if_buy,
        "forecast": p_buy * spend_if_buy,
        "purchase_stage": _stage(explainers[horizon]["classifier"], X, PURCHASE_SCALE, top_n),
        "spend_stage": _stage(explainers[horizon]["regressor"], X, SPEND_SCALE, top_n),
    }
