"""Evaluation metrics shared across the baseline, ML, and export notebooks."""
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def mae(actual, predicted):
    return mean_absolute_error(actual, predicted)


def rmse(actual, predicted):
    return mean_squared_error(actual, predicted) ** 0.5


def r2(actual, predicted):
    return r2_score(actual, predicted)


def _gini(actual, predicted):
    data = np.c_[actual, predicted, np.arange(len(actual))]
    data = data[np.lexsort((data[:, 2], -data[:, 1]))]
    total = data[:, 0].sum()
    if total == 0:
        return np.nan
    cum = data[:, 0].cumsum().sum() / total
    cum -= (len(actual) + 1) / 2.0
    return cum / len(actual)


def normalized_gini(actual, predicted):
    g_model, g_perfect = _gini(actual, predicted), _gini(actual, actual)
    return np.nan if (g_perfect == 0 or np.isnan(g_perfect)) else g_model / g_perfect


def top_k_capture(actual, predicted, k=0.2):
    order = np.argsort(-predicted)
    actual_sorted = np.asarray(actual)[order]
    n_top = max(1, int(len(actual_sorted) * k))
    total = actual_sorted.sum()
    return actual_sorted[:n_top].sum() / total if total != 0 else np.nan


def decile_lift(actual, predicted, n_bins=10):
    order = np.argsort(-predicted)
    actual_sorted = np.asarray(actual)[order]
    deciles = pd.qcut(np.arange(len(actual_sorted)), n_bins, labels=False)
    overall_mean = actual_sorted.mean()
    out = pd.DataFrame({"decile": deciles, "actual": actual_sorted}).groupby("decile")["actual"].mean()
    return (out / overall_mean).rename("lift") if overall_mean != 0 else out.rename("lift")


def evaluate(preds_df: pd.DataFrame, group_cols=("cutoff_date", "horizon", "model")) -> pd.DataFrame:
    """preds_df needs `actual` and `predicted` columns plus the group_cols."""
    rows = []
    for key, g in preds_df.groupby(list(group_cols)):
        row = dict(zip(group_cols, key if isinstance(key, tuple) else (key,)))
        row.update({
            "mae": mae(g["actual"], g["predicted"]),
            "rmse": rmse(g["actual"], g["predicted"]),
            "r2": r2(g["actual"], g["predicted"]),
            "normalized_gini": normalized_gini(g["actual"].values, g["predicted"].values),
            "top20_capture": top_k_capture(g["actual"].values, g["predicted"].values, 0.2),
        })
        rows.append(row)
    return pd.DataFrame(rows).sort_values(list(group_cols))
