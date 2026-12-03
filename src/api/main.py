"""CLV Retention Engine API.

Run from the project root:
    uvicorn src.api.main:app --reload

Endpoints:
    GET  /health                          liveness + whether models loaded
    GET  /model-info                      training metadata and tier boundaries
    POST /jobs                            upload a transaction CSV, get a scored job
    GET  /jobs/{job_id}                   summary of a scored job
    GET  /jobs/{job_id}/retention-list    download the full scored customer list (CSV)
    GET  /dashboard                       React web frontend
"""
import io
import json
import math
import mimetypes
import os
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import xgboost as xgb
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from src.cleaning import clean_transactions
from src.features import FEATURE_COLS, build_customer_features, prepare_feature_matrix
from src.scoring import (
    MODELS_DIR, RETENTION_LIST_PATH, load_models, load_tier_boundaries,
    score_features,
)
from src.api.schemas import (
    BatchPredictResponse, BenchmarksResponse, BudgetWhatIfRequest,
    BudgetWhatIfResponse, CustomerExplanationResponse, CustomerPrediction,
    HealthResponse, JobSummary, ModelInfo, PortfolioDatasetResponse,
    ShapDriver, SimulateRequest, StrategyOutcome, TopCustomer,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
JOBS_DIR = PROCESSED_DIR / "uploads"
STATIC_DIR = Path(__file__).resolve().parent / "static"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
SAMPLE_CSV_PATH = PROJECT_ROOT / "data" / "sample_transactions.csv"
JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")
MAX_UPLOAD_BYTES = int(os.getenv("CLV_MAX_UPLOAD_BYTES", 150 * 1024 * 1024))

FEATURE_LABELS = {
    "frequency": "Order Frequency",
    "monetary": "Historical Monetary Spend",
    "avg_order_value": "Average Order Value",
    "avg_qty_per_order": "Avg Quantity per Order",
    "avg_distinct_products_per_order": "Avg Distinct SKUs / Order",
    "recency_days": "Recency (Days Since Order)",
    "tenure_days": "Customer Tenure (Days)",
    "mean_gap_days": "Mean Inter-Purchase Gap",
    "std_gap_days": "Gap Std Deviation",
    "gap_anomaly": "Gap Anomaly Flag",
    "rev_last_30d": "Revenue Last 30d",
    "rev_last_60d": "Revenue Last 60d",
    "rev_last_90d": "Revenue Last 90d",
    "rev_last_180d": "Revenue Last 180d",
    "is_single_purchase": "Single-Purchase Customer",
}

EXPORT_COLS = [
    "customer_id", "value_tier", "at_risk_high_value",
    "pred_clv_180", "pred_clv_180_p10", "pred_clv_180_p50", "pred_clv_180_p90",
    "pred_clv_360", "pred_clv_360_p10", "pred_clv_360_p50", "pred_clv_360_p90",
]

# Read Invoice / StockCode as text so codes like 85048 and 79323P stay intact.
READ_DTYPES = {
    "Invoice": "string",
    "StockCode": "string",
    "Description": "string",
    "Country": "string",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load models once at startup, not on every request."""
    app.state.models = load_models(MODELS_DIR)
    app.state.boundaries = load_tier_boundaries(MODELS_DIR)
    with open(MODELS_DIR / "model_metadata.json") as f:
        app.state.metadata = json.load(f)
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(
    title="CLV Retention Engine API",
    version="1.0.0",
    description="Upload a transaction history CSV and get predicted customer lifetime "
                "value, value tiers, and an at-risk high-value list.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _job_dir(job_id: str) -> Path:
    # Validate before touching the filesystem, so a crafted ID can't escape JOBS_DIR.
    if not JOB_ID_PATTERN.match(job_id):
        raise HTTPException(status_code=400, detail="Invalid job_id format.")
    path = JOBS_DIR / job_id
    if not path.is_dir():
        raise HTTPException(status_code=404, detail=f"No job with id {job_id}.")
    return path


def _rows_to_customer_predictions(df: pd.DataFrame) -> list[CustomerPrediction]:
    return [
        CustomerPrediction(
            customer_id=int(r.customer_id),
            value_tier=str(r.value_tier),
            at_risk_high_value=bool(r.at_risk_high_value),
            pred_clv_180=float(r.pred_clv_180),
            pred_clv_180_p10=float(r.pred_clv_180_p10),
            pred_clv_180_p50=float(r.pred_clv_180_p50),
            pred_clv_180_p90=float(r.pred_clv_180_p90),
            pred_clv_360=float(r.pred_clv_360),
            pred_clv_360_p10=float(r.pred_clv_360_p10),
            pred_clv_360_p50=float(r.pred_clv_360_p50),
            pred_clv_360_p90=float(r.pred_clv_360_p90),
        )
        for r in df.itertuples()
    ]


def _build_portfolio_response(df: pd.DataFrame, source: str, scoring_cutoff: str) -> PortfolioDatasetResponse:
    df_sorted = df.sort_values("pred_clv_360", ascending=False)
    at_risk_mask = df_sorted["at_risk_high_value"].astype(bool)
    return PortfolioDatasetResponse(
        source=source,
        scoring_cutoff=scoring_cutoff,
        n_customers=int(len(df_sorted)),
        tier_counts={str(t): int(c) for t, c in df_sorted["value_tier"].value_counts().items()},
        at_risk_high_value_count=int(at_risk_mask.sum()),
        total_predicted_clv_360=float(df_sorted["pred_clv_360"].sum()),
        total_predicted_clv_180=float(df_sorted["pred_clv_180"].sum()),
        at_risk_clv_360=float(df_sorted.loc[at_risk_mask, "pred_clv_360"].sum()),
        customers=_rows_to_customer_predictions(df_sorted),
    )


def _shap_drivers_from_model(model, X: pd.DataFrame) -> tuple[float, list[ShapDriver]]:
    dm = xgb.DMatrix(X[FEATURE_COLS])
    contribs = model.get_booster().predict(dm, pred_contribs=True)[0]
    row_vals = X[FEATURE_COLS].iloc[0]
    base_value = float(contribs[-1])
    drivers = []
    for idx, feat in enumerate(FEATURE_COLS):
        sv = float(contribs[idx])
        direction: Literal["positive", "negative", "neutral"] = (
            "positive" if sv > 1e-6 else ("negative" if sv < -1e-6 else "neutral")
        )
        drivers.append(
            ShapDriver(
                feature=feat,
                label=FEATURE_LABELS.get(feat, feat),
                value=float(row_vals[feat]),
                shap_value=sv,
                direction=direction,
            )
        )
    drivers.sort(key=lambda d: abs(d.shap_value), reverse=True)
    return base_value, drivers


def _explain_feature_row(
    row_df: pd.DataFrame, customer_id: int, horizon: int, models: dict
) -> CustomerExplanationResponse:
    if horizon not in models:
        raise HTTPException(status_code=422, detail=f"Unsupported horizon: {horizon}. Use 180 or 360.")
    X = row_df[FEATURE_COLS]
    m = models[horizon]
    prob = float(m["classifier"].predict_proba(X)[0, 1])
    cond_spend = float(np.expm1(m["regressor"].predict(X)[0]))
    pred_clv = max(0.0, prob * cond_spend)

    prop_base, prop_drivers = _shap_drivers_from_model(m["classifier"], X)
    spend_base, spend_drivers = _shap_drivers_from_model(m["regressor"], X)
    return CustomerExplanationResponse(
        customer_id=customer_id,
        horizon=horizon,
        purchase_probability=prob,
        expected_conditional_spend=max(0.0, cond_spend),
        pred_clv=pred_clv,
        propensity_base_value=prop_base,
        spend_base_value=spend_base,
        propensity_drivers=prop_drivers,
        spend_drivers=spend_drivers,
    )


def _load_dataset_df(source: str) -> pd.DataFrame:
    if source == "baseline":
        if not RETENTION_LIST_PATH.exists():
            raise HTTPException(status_code=404, detail="Baseline retention list not found.")
        return pd.read_csv(RETENTION_LIST_PATH)
    if source.startswith("job:"):
        job_id = source.removeprefix("job:")
        csv_path = _job_dir(job_id) / "retention_list.csv"
        if not csv_path.exists():
            raise HTTPException(status_code=404, detail="Retention list not found for job.")
        return pd.read_csv(csv_path)
    raise HTTPException(status_code=400, detail="Invalid dataset source. Expected 'baseline' or 'job:<id>'.")


def _build_strategy_outcome(
    strategy: str,
    label: str,
    description: str,
    n_targeted: int,
    targeted_clv: float,
    cost_per_customer: float,
    uplift_rate: float,
    total_portfolio_clv: float,
    uniform_inc_rev: float,
) -> StrategyOutcome:
    total_spend = float(n_targeted * cost_per_customer)
    inc_rev = float(targeted_clv * uplift_rate)
    net_profit = inc_rev - total_spend
    roi_pct = (net_profit / total_spend * 100.0) if total_spend > 0 else 0.0
    capture_pct = (targeted_clv / total_portfolio_clv * 100.0) if total_portfolio_clv > 0 else 0.0
    lift = (inc_rev / uniform_inc_rev) if uniform_inc_rev > 0 else 0.0
    return StrategyOutcome(
        strategy=strategy,
        label=label,
        description=description,
        customers_targeted=int(n_targeted),
        total_spend=total_spend,
        targeted_baseline_clv=float(targeted_clv),
        expected_incremental_revenue=inc_rev,
        net_profit=net_profit,
        roi_pct=roi_pct,
        portfolio_capture_pct=capture_pct,
        incremental_lift_vs_uniform=lift,
    )


def _score_and_persist_upload(contents: bytes, app: FastAPI) -> tuple[JobSummary, pd.DataFrame]:
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    try:
        raw = pd.read_csv(io.BytesIO(contents), dtype=READ_DTYPES)
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as e:
        raise HTTPException(status_code=400, detail=f"Could not read CSV: {e}")

    try:
        txns = clean_transactions(raw)
        cutoff = txns["invoice_timestamp"].max().normalize() + pd.Timedelta(days=1)
        feats = build_customer_features(txns, cutoff)
        fold = prepare_feature_matrix(feats)
        scored = score_features(fold, app.state.models, app.state.boundaries)
        n_clean = len(txns)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    warnings = []
    dropped_share = 1 - n_clean / len(raw)
    if dropped_share > 0.5:
        warnings.append(f"{dropped_share:.0%} of rows were dropped during cleaning "
                        f"(cancellations, missing Customer IDs, or invalid quantities/prices).")
    span_days = (pd.to_datetime(raw["InvoiceDate"]).max()
                 - pd.to_datetime(raw["InvoiceDate"]).min()).days
    if span_days < 180:
        warnings.append(f"Upload covers only {span_days} days of history. The models were "
                        f"trained on about a year, so predictions will be less reliable.")

    job_id = uuid.uuid4().hex
    job_path = JOBS_DIR / job_id
    job_path.mkdir(parents=True)
    scored[EXPORT_COLS].to_csv(job_path / "retention_list.csv", index=False)
    fold[["customer_id"] + FEATURE_COLS].to_csv(job_path / "features.csv", index=False)

    top = scored.sort_values("pred_clv_360", ascending=False).head(10)
    summary = JobSummary(
        job_id=job_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        scoring_cutoff=str(cutoff.date()),
        n_transactions_cleaned=int(n_clean),
        n_customers=int(len(scored)),
        tier_counts={t: int(c) for t, c in scored["value_tier"].value_counts().items()},
        at_risk_high_value_count=int(scored["at_risk_high_value"].sum()),
        total_predicted_clv_360=float(scored["pred_clv_360"].sum()),
        top_customers=[
            TopCustomer(
                customer_id=int(r.customer_id),
                value_tier=str(r.value_tier),
                pred_clv_360=float(r.pred_clv_360),
                pred_clv_360_p10=float(r.pred_clv_360_p10),
                pred_clv_360_p90=float(r.pred_clv_360_p90),
                at_risk_high_value=bool(r.at_risk_high_value),
            )
            for r in top.itertuples()
        ],
        retention_list_url=f"/jobs/{job_id}/retention-list",
        warnings=warnings or None,
    )
    with open(job_path / "summary.json", "w") as f:
        f.write(summary.model_dump_json(indent=2))
    return summary, scored


@app.get("/", include_in_schema=False)
def root():
    """Visiting the bare server address takes you to the interactive API docs."""
    return RedirectResponse(url="/docs")


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    """Web dashboard for the CLV Retention Engine."""
    dist_index = FRONTEND_DIST / "index.html"
    if dist_index.exists():
        return FileResponse(dist_index, media_type="text/html")
    html_file = STATIC_DIR / "index.html"
    if html_file.exists():
        return FileResponse(html_file, media_type="text/html")
    raise HTTPException(status_code=404, detail="Dashboard UI not found.")


@app.get("/dashboard/{asset_path:path}", include_in_schema=False)
def dashboard_assets(asset_path: str):
    """Serve built frontend static assets and SPA routes under /dashboard."""
    if not FRONTEND_DIST.exists():
        raise HTTPException(status_code=404, detail="Frontend bundle not built.")
    dist_root = FRONTEND_DIST.resolve()
    target = (dist_root / asset_path).resolve()
    if not target.is_relative_to(dist_root):
        raise HTTPException(status_code=400, detail="Invalid asset path.")
    if target.is_file():
        media_type, _ = mimetypes.guess_type(str(target))
        return FileResponse(target, media_type=media_type)
    # SPA client-side route fallback
    if "." not in Path(asset_path).name and (dist_root / "index.html").is_file():
        return FileResponse(dist_root / "index.html", media_type="text/html")
    raise HTTPException(status_code=404, detail="Asset not found.")


@app.get("/api/sample-csv", include_in_schema=False)
def get_sample_csv():
    """Returns sample transactions CSV for quick frontend testing."""
    if not SAMPLE_CSV_PATH.exists():
        raise HTTPException(status_code=404, detail="Sample CSV not found.")
    return FileResponse(SAMPLE_CSV_PATH, media_type="text/csv", filename="sample_transactions.csv")


@app.get("/health", response_model=HealthResponse)
def health():
    loaded = hasattr(app.state, "models") and bool(app.state.models)
    return HealthResponse(status="ok" if loaded else "degraded", models_loaded=loaded)


@app.get("/model-info", response_model=ModelInfo)
def model_info():
    meta = app.state.metadata
    return ModelInfo(
        trained_at=meta["trained_at"],
        final_cutoff=meta["final_cutoff"],
        n_customers_trained_on=meta["n_customers_trained_on"],
        horizons=meta["horizons"],
        feature_cols=meta["feature_cols"],
        tier_boundaries={k: app.state.boundaries[k] for k in ("b25", "b50", "b75")},
    )


@app.get("/api/portfolio", response_model=PortfolioDatasetResponse)
def get_baseline_portfolio():
    """Return the pre-computed baseline retention portfolio."""
    if not RETENTION_LIST_PATH.exists():
        raise HTTPException(status_code=404, detail="Baseline retention list not found.")
    df = pd.read_csv(RETENTION_LIST_PATH)
    cutoff = app.state.metadata.get("final_cutoff", "2010-12-09")
    return _build_portfolio_response(df, source="baseline", scoring_cutoff=cutoff)


@app.get("/api/jobs", response_model=list[JobSummary])
def list_jobs():
    """List past scored upload jobs, newest first."""
    if not JOBS_DIR.exists():
        return []
    summaries = []
    for summary_file in JOBS_DIR.glob("*/summary.json"):
        try:
            with open(summary_file) as f:
                summaries.append(JobSummary(**json.load(f)))
        except (OSError, ValueError):
            continue
    summaries.sort(key=lambda j: j.created_at, reverse=True)
    return summaries


@app.get("/api/jobs/{job_id}/customers", response_model=PortfolioDatasetResponse)
def get_job_customers(job_id: str):
    """Return full scored customer predictions for a job as JSON."""
    job_path = _job_dir(job_id)
    csv_path = job_path / "retention_list.csv"
    summary_path = job_path / "summary.json"
    if not csv_path.exists():
        raise HTTPException(status_code=404, detail="Retention list not found for job.")
    df = pd.read_csv(csv_path)
    cutoff = ""
    if summary_path.exists():
        with open(summary_path) as f:
            cutoff = json.load(f).get("scoring_cutoff", "")
    return _build_portfolio_response(df, source=f"job:{job_id}", scoring_cutoff=cutoff)


@app.post("/api/simulate", response_model=CustomerPrediction)
def simulate_customer(req: SimulateRequest):
    """Score a hypothetical customer feature vector in real time."""
    row = req.model_dump()
    row["customer_id"] = 99999
    fold = pd.DataFrame([row])
    scored = score_features(fold, app.state.models, app.state.boundaries).iloc[0]
    return CustomerPrediction(
        customer_id=int(scored["customer_id"]),
        value_tier=str(scored["value_tier"]),
        at_risk_high_value=bool(scored["at_risk_high_value"]),
        pred_clv_180=float(scored["pred_clv_180"]),
        pred_clv_180_p10=float(scored["pred_clv_180_p10"]),
        pred_clv_180_p50=float(scored["pred_clv_180_p50"]),
        pred_clv_180_p90=float(scored["pred_clv_180_p90"]),
        pred_clv_360=float(scored["pred_clv_360"]),
        pred_clv_360_p10=float(scored["pred_clv_360_p10"]),
        pred_clv_360_p50=float(scored["pred_clv_360_p50"]),
        pred_clv_360_p90=float(scored["pred_clv_360_p90"]),
    )


@app.get("/api/benchmarks", response_model=BenchmarksResponse)
def get_benchmarks():
    """Return validation and historical backtest model benchmarks."""
    validation_metrics = app.state.metadata.get("validation_metrics", [])
    ml_path = PROCESSED_DIR / "eval_models.csv"
    base_path = PROCESSED_DIR / "eval_baselines.csv"
    backtest_ml = pd.read_csv(ml_path).to_dict(orient="records") if ml_path.exists() else []
    backtest_baselines = pd.read_csv(base_path).to_dict(orient="records") if base_path.exists() else []
    return BenchmarksResponse(
        validation_metrics=validation_metrics,
        backtest_ml=backtest_ml,
        backtest_baselines=backtest_baselines,
    )


@app.get("/api/jobs/{job_id}/customers/{customer_id}/explain", response_model=CustomerExplanationResponse)
def explain_job_customer(job_id: str, customer_id: int, horizon: int = Query(360)):
    """Return TreeSHAP feature drivers for one customer in a scored upload job."""
    job_path = _job_dir(job_id)
    features_path = job_path / "features.csv"
    if not features_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Feature matrix not stored for this job. Re-upload the CSV to enable SHAP explanations.",
        )
    feats = pd.read_csv(features_path)
    match = feats[feats["customer_id"] == customer_id]
    if match.empty:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} not found in job {job_id}.")
    return _explain_feature_row(match.iloc[[0]], customer_id, horizon, app.state.models)


@app.post("/api/simulate/explain", response_model=CustomerExplanationResponse)
def explain_simulated_customer(req: SimulateRequest, horizon: int = Query(360)):
    """Return real-time TreeSHAP feature drivers for a hypothetical customer vector."""
    row = req.model_dump()
    row["customer_id"] = 99999
    fold = pd.DataFrame([row])
    return _explain_feature_row(fold, 99999, horizon, app.state.models)


@app.post("/api/budget-whatif", response_model=BudgetWhatIfResponse)
def budget_whatif(req: BudgetWhatIfRequest):
    """Compare uniform vs Top-N CLV vs At-Risk High-Value retention targeting ROI."""
    df = _load_dataset_df(req.source)
    clv_col = f"pred_clv_{req.horizon}"
    total_customers = int(len(df))
    total_portfolio_clv = float(df[clv_col].sum())
    max_affordable = min(total_customers, math.floor(req.budget / req.cost_per_customer))

    # 1. Uniform / random targeting across entire customer base
    mean_clv = (total_portfolio_clv / total_customers) if total_customers > 0 else 0.0
    uniform_clv = max_affordable * mean_clv
    uniform_inc_rev = uniform_clv * req.uplift_rate

    # 2. Top-N ranked by predicted CLV
    top_df = df.sort_values(clv_col, ascending=False).head(max_affordable)
    top_clv = float(top_df[clv_col].sum())

    # 3. At-Risk High-Value priority (Gold & Platinum gap-anomaly customers first)
    at_risk_df = df[df["at_risk_high_value"].astype(bool)].sort_values(clv_col, ascending=False)
    at_risk_total = int(len(at_risk_df))
    at_risk_targeted_df = at_risk_df.head(max_affordable)
    at_risk_clv = float(at_risk_targeted_df[clv_col].sum())

    strategies = [
        _build_strategy_outcome(
            strategy="top_n_clv",
            label="Top-N Predicted CLV",
            description="Target highest predicted-CLV accounts first up to budget capacity.",
            n_targeted=len(top_df),
            targeted_clv=top_clv,
            cost_per_customer=req.cost_per_customer,
            uplift_rate=req.uplift_rate,
            total_portfolio_clv=total_portfolio_clv,
            uniform_inc_rev=uniform_inc_rev,
        ),
        _build_strategy_outcome(
            strategy="at_risk_priority",
            label="At-Risk High-Value Only",
            description="Focus retention offers exclusively on Gold & Platinum gap-anomaly accounts.",
            n_targeted=len(at_risk_targeted_df),
            targeted_clv=at_risk_clv,
            cost_per_customer=req.cost_per_customer,
            uplift_rate=req.uplift_rate,
            total_portfolio_clv=total_portfolio_clv,
            uniform_inc_rev=uniform_inc_rev,
        ),
        _build_strategy_outcome(
            strategy="uniform",
            label="Uniform / Untargeted",
            description="Blanket campaign reaching customers at the portfolio average CLV.",
            n_targeted=max_affordable,
            targeted_clv=uniform_clv,
            cost_per_customer=req.cost_per_customer,
            uplift_rate=req.uplift_rate,
            total_portfolio_clv=total_portfolio_clv,
            uniform_inc_rev=uniform_inc_rev,
        ),
    ]

    return BudgetWhatIfResponse(
        source=req.source,
        horizon=req.horizon,
        total_customers=total_customers,
        total_portfolio_clv=total_portfolio_clv,
        at_risk_customers=at_risk_total,
        max_customers_affordable=max_affordable,
        budget=req.budget,
        cost_per_customer=req.cost_per_customer,
        uplift_rate=req.uplift_rate,
        strategies=strategies,
    )


@app.post("/predict", response_model=CustomerPrediction)
def predict_single(req: SimulateRequest):
    """Score one customer feature vector (Synopsis API spec route)."""
    return simulate_customer(req)


@app.post("/predict/batch", response_model=BatchPredictResponse, status_code=201)
async def predict_batch(file: UploadFile = File(...), horizon: int = Query(360)):
    """Score a transaction CSV and return summary + scored customers (Synopsis API spec route)."""
    if horizon not in (180, 360):
        raise HTTPException(status_code=422, detail="horizon must be 180 or 360.")
    contents = await file.read()
    summary, scored = _score_and_persist_upload(contents, app)
    df_sorted = scored.sort_values(f"pred_clv_{horizon}", ascending=False)
    return BatchPredictResponse(
        summary=summary,
        horizon=horizon,
        customers=_rows_to_customer_predictions(df_sorted),
    )


@app.post("/jobs", response_model=JobSummary, status_code=201)
async def create_job(file: UploadFile = File(...)):
    contents = await file.read()
    summary, _ = _score_and_persist_upload(contents, app)
    return summary


@app.get("/jobs/{job_id}", response_model=JobSummary)
def get_job(job_id: str):
    job_path = _job_dir(job_id)
    with open(job_path / "summary.json") as f:
        return JobSummary(**json.load(f))


@app.get("/jobs/{job_id}/retention-list")
def download_retention_list(job_id: str):
    job_path = _job_dir(job_id)
    return FileResponse(
        job_path / "retention_list.csv",
        media_type="text/csv",
        filename=f"retention_list_{job_id[:8]}.csv",
    )
