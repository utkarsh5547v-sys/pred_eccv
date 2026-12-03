from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    models_loaded: bool


class ModelInfo(BaseModel):
    trained_at: str
    final_cutoff: str
    n_customers_trained_on: int
    horizons: Dict[str, int]
    feature_cols: List[str]
    tier_boundaries: Dict[str, float]


class TopCustomer(BaseModel):
    customer_id: int
    value_tier: str
    pred_clv_360: float
    pred_clv_360_p10: float
    pred_clv_360_p90: float
    at_risk_high_value: bool


class JobSummary(BaseModel):
    job_id: str
    created_at: str
    scoring_cutoff: str
    n_transactions_cleaned: int
    n_customers: int
    tier_counts: Dict[str, int]
    at_risk_high_value_count: int
    total_predicted_clv_360: float
    top_customers: List[TopCustomer]
    retention_list_url: str
    warnings: Optional[List[str]] = None


class CustomerPrediction(BaseModel):
    customer_id: int
    value_tier: str
    at_risk_high_value: bool
    pred_clv_180: float
    pred_clv_180_p10: float
    pred_clv_180_p50: float
    pred_clv_180_p90: float
    pred_clv_360: float
    pred_clv_360_p10: float
    pred_clv_360_p50: float
    pred_clv_360_p90: float


class PortfolioDatasetResponse(BaseModel):
    source: str
    scoring_cutoff: str
    n_customers: int
    tier_counts: Dict[str, int]
    at_risk_high_value_count: int
    total_predicted_clv_360: float
    total_predicted_clv_180: float
    at_risk_clv_360: float
    customers: List[CustomerPrediction]


class SimulateRequest(BaseModel):
    frequency: int = Field(ge=1)
    monetary: float = Field(ge=0.0)
    avg_order_value: float = Field(ge=0.0)
    avg_qty_per_order: float = Field(ge=0.0)
    avg_distinct_products_per_order: float = Field(ge=0.0)
    recency_days: float = Field(ge=0.0)
    tenure_days: float = Field(ge=0.0)
    mean_gap_days: float = Field(ge=0.0)
    std_gap_days: float = Field(ge=0.0)
    gap_anomaly: int = Field(ge=0, le=1)
    rev_last_30d: float = Field(ge=0.0)
    rev_last_60d: float = Field(ge=0.0)
    rev_last_90d: float = Field(ge=0.0)
    rev_last_180d: float = Field(ge=0.0)
    is_single_purchase: int = Field(ge=0, le=1)


class BenchmarksResponse(BaseModel):
    validation_metrics: List[Dict[str, Any]]
    backtest_ml: List[Dict[str, Any]]
    backtest_baselines: List[Dict[str, Any]]
