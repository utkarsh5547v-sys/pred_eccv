"""Customer-level feature engineering for the CLV pipeline.

This is the SAME logic notebook 02 uses, extracted here so the FastAPI service (and
notebook 06) can import it instead of re-implementing it. Keeping one copy matters:
if the app's feature logic ever drifts from what the models were trained on, every
prediction the app makes is silently wrong.
"""
import numpy as np
import pandas as pd

DEFAULT_ROLLING_WINDOWS = [30, 60, 90, 180]

FEATURE_COLS = [
    "frequency", "monetary", "avg_order_value", "avg_qty_per_order",
    "avg_distinct_products_per_order", "recency_days", "tenure_days",
    "mean_gap_days", "std_gap_days", "gap_anomaly",
    "rev_last_30d", "rev_last_60d", "rev_last_90d", "rev_last_180d",
    "is_single_purchase",
]


def build_customer_features(hist: pd.DataFrame, cutoff: pd.Timestamp,
                             rolling_windows=None) -> pd.DataFrame:
    """hist: cleaned transactions strictly before `cutoff`. One row per customer out."""
    rolling_windows = rolling_windows or DEFAULT_ROLLING_WINDOWS

    orders = (
        hist.groupby(["customer_id", "invoice"])
            .agg(order_revenue=("revenue", "sum"),
                 order_qty=("quantity", "sum"),
                 n_distinct_products=("stock_code", "nunique"),
                 order_date=("invoice_timestamp", "min"))
            .reset_index()
    )

    cust = orders.groupby("customer_id").agg(
        frequency=("invoice", "nunique"),
        monetary=("order_revenue", "sum"),
        avg_order_value=("order_revenue", "mean"),
        avg_qty_per_order=("order_qty", "mean"),
        avg_distinct_products_per_order=("n_distinct_products", "mean"),
        first_purchase=("order_date", "min"),
        last_purchase=("order_date", "max"),
    ).reset_index()

    cust["recency_days"] = (cutoff - cust["last_purchase"]).dt.days
    cust["tenure_days"] = (cutoff - cust["first_purchase"]).dt.days

    orders_sorted = orders.sort_values(["customer_id", "order_date"])
    orders_sorted["gap_days"] = (
        orders_sorted.groupby("customer_id")["order_date"].diff().dt.days
    )
    gap_stats = (
        orders_sorted.groupby("customer_id")["gap_days"]
        .agg(mean_gap_days="mean", std_gap_days="std", n_gaps="count")
        .reset_index()
    )
    cust = cust.merge(gap_stats, on="customer_id", how="left")

    def flag_anomaly(row):
        if pd.isna(row["mean_gap_days"]):
            return np.nan
        if row["n_gaps"] >= 2 and not pd.isna(row["std_gap_days"]):
            threshold = row["mean_gap_days"] + 1.5 * row["std_gap_days"]
        else:
            threshold = 2 * row["mean_gap_days"]
        return int(row["recency_days"] > threshold)

    cust["gap_anomaly"] = cust.apply(flag_anomaly, axis=1)

    for w in rolling_windows:
        window_start = cutoff - pd.Timedelta(days=w)
        rev_w = (
            hist[hist["invoice_timestamp"] >= window_start]
            .groupby("customer_id")["revenue"].sum()
            .rename(f"rev_last_{w}d")
        )
        cust = cust.merge(rev_w, on="customer_id", how="left")
        cust[f"rev_last_{w}d"] = cust[f"rev_last_{w}d"].fillna(0.0)

    cust["cutoff_date"] = cutoff
    return cust.drop(columns=["first_purchase", "last_purchase", "n_gaps"])


def build_targets(df: pd.DataFrame, cutoff: pd.Timestamp, customer_ids, horizons: dict) -> pd.DataFrame:
    """Revenue strictly after `cutoff`, within each horizon. 0 if no purchase.
    `horizons`: e.g. {"clv_180": 180, "clv_360": 360}."""
    targets = pd.DataFrame({"customer_id": customer_ids})
    for name, h in horizons.items():
        window = df[
            (df["invoice_timestamp"] > cutoff)
            & (df["invoice_timestamp"] <= cutoff + pd.Timedelta(days=h))
        ]
        rev = window.groupby("customer_id")["revenue"].sum().rename(name)
        targets = targets.merge(rev, on="customer_id", how="left")
        targets[name] = targets[name].fillna(0.0)
    return targets


def prepare_feature_matrix(cust_df: pd.DataFrame) -> pd.DataFrame:
    """The is_single_purchase flag + null-fill every notebook from 04 onward applies
    before handing features to a model. Centralized here so the app applies it identically."""
    out = cust_df.copy()
    out["is_single_purchase"] = (out["frequency"] == 1).astype(int)
    gap_cols = ["mean_gap_days", "std_gap_days", "gap_anomaly"]
    out[gap_cols] = out[gap_cols].fillna(0)
    return out
