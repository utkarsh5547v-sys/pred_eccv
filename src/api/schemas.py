from typing import Dict, List, Optional

from pydantic import BaseModel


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


class CustomerForecast(BaseModel):
    horizon_days: int
    forecast: float
    p10: float
    p50: float
    p90: float


class CustomerDetail(BaseModel):
    customer_id: int
    value_tier: str
    at_risk_high_value: bool
    frequency: int
    monetary: float
    recency_days: int
    forecasts: List[CustomerForecast]
    features: Dict[str, float]


class Driver(BaseModel):
    feature: str
    value: float
    shap: float


class StageExplanation(BaseModel):
    scale: str
    base_value: float
    output_value: float
    drivers: List[Driver]
    other_shap: float


class Explanation(BaseModel):
    customer_id: int
    horizon_days: int
    probability_of_purchase: float
    expected_spend_if_purchase: float
    forecast: float
    purchase_stage: StageExplanation
    spend_stage: StageExplanation
