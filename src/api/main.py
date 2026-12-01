"""CLV Retention Engine API.

Run from the project root:
    uvicorn src.api.main:app --reload

Endpoints:
    GET  /health                          liveness + whether models loaded
    GET  /model-info                      training metadata and tier boundaries
    POST /jobs                            upload a transaction CSV, get a scored job
    GET  /jobs/{job_id}                   summary of a scored job
    GET  /jobs/{job_id}/retention-list    download the full scored customer list (CSV)
    GET  /jobs/{job_id}/customers/{id}    one customer: tier, forecasts with P10/P50/P90, features
    GET  /jobs/{job_id}/customers/{id}/explanation   SHAP drivers of that customer's forecast
"""
import io
import json
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse

from src.explain import build_explainers, explain_customer
from src.features import FEATURE_COLS
from src.scoring import (
    MODELS_DIR, load_models, load_tier_boundaries, prepare_upload, score_features,
)
from src.api.schemas import (
    CustomerDetail, CustomerForecast, Explanation, HealthResponse, JobSummary,
    ModelInfo, TopCustomer,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
JOBS_DIR = PROJECT_ROOT / "data" / "processed" / "uploads"
JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")

EXPORT_COLS = [
    "customer_id", "value_tier", "at_risk_high_value",
    "pred_clv_180", "pred_clv_180_p10", "pred_clv_180_p50", "pred_clv_180_p90",
    "pred_clv_360", "pred_clv_360_p10", "pred_clv_360_p50", "pred_clv_360_p90",
    "frequency", "monetary", "recency_days",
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


def _job_dir(job_id: str) -> Path:
    # Validate before touching the filesystem, so a crafted ID can't escape JOBS_DIR.
    if not JOB_ID_PATTERN.match(job_id):
        raise HTTPException(status_code=400, detail="Invalid job_id format.")
    path = JOBS_DIR / job_id
    if not path.is_dir():
        raise HTTPException(status_code=404, detail=f"No job with id {job_id}.")
    return path


@app.get("/", include_in_schema=False)
def root():
    """Visiting the bare server address takes you to the interactive API docs."""
    return RedirectResponse(url="/docs")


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


@app.post("/jobs", response_model=JobSummary, status_code=201)
async def create_job(file: UploadFile = File(...)):
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        raw = pd.read_csv(io.BytesIO(contents), dtype=READ_DTYPES)
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as e:
        raise HTTPException(status_code=400, detail=f"Could not read CSV: {e}")

    try:
        fold, cutoff, n_clean = prepare_upload(raw)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    # Warnings the caller should see, but which don't block scoring.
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

    scored = score_features(fold, app.state.models, app.state.boundaries)

    # The models were trained on roughly a year of history. Cumulative features (order count,
    # total spend, days since first or last order) grow with history length, so a much longer
    # upload pushes them past anything the trees saw in training.
    meta = app.state.metadata
    training_days = (pd.Timestamp(meta["final_cutoff"]) - pd.Timestamp(meta["data_min"])).days
    if span_days > training_days * 1.25:
        warnings.append(f"Upload covers {span_days} days of history, but the models were trained "
                        f"on about {training_days} days. Features such as total spend, order count "
                        f"and days since last order can go beyond anything the models saw, so "
                        f"forecasts for long-standing customers are less reliable. Consider "
                        f"uploading only the most recent 12 months.")

    job_id = uuid.uuid4().hex
    job_path = JOBS_DIR / job_id
    job_path.mkdir(parents=True)
    scored[EXPORT_COLS].to_csv(job_path / "retention_list.csv", index=False, lineterminator="\n")
    # Kept so single-customer detail and SHAP explanations can be computed later on request.
    fold[["customer_id"] + FEATURE_COLS].to_csv(job_path / "features.csv", index=False, lineterminator="\n")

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


def _load_job_frames(job_id: str):
    """Returns (features_df, retention_df) for a job, or raises a clear HTTP error."""
    job_path = _job_dir(job_id)
    features_path = job_path / "features.csv"
    if not features_path.exists():
        raise HTTPException(
            status_code=404,
            detail="This job has no saved features (it was created before customer detail "
                   "was supported). Upload the file again to create a new job.",
        )
    return pd.read_csv(features_path), pd.read_csv(job_path / "retention_list.csv")


def _customer_rows(job_id: str, customer_id: int):
    features, retention = _load_job_frames(job_id)
    f_row = features[features["customer_id"] == customer_id]
    r_row = retention[retention["customer_id"] == customer_id]
    if f_row.empty or r_row.empty:
        raise HTTPException(status_code=404, detail=f"Customer {customer_id} is not in job {job_id}.")
    return f_row.reset_index(drop=True), r_row.iloc[0]


@app.get("/jobs/{job_id}/customers/{customer_id}", response_model=CustomerDetail)
def get_customer(job_id: str, customer_id: int):
    f_row, r = _customer_rows(job_id, customer_id)
    f = f_row.iloc[0]
    return CustomerDetail(
        customer_id=customer_id,
        value_tier=str(r["value_tier"]),
        at_risk_high_value=bool(r["at_risk_high_value"]),
        frequency=int(f["frequency"]),
        monetary=float(f["monetary"]),
        recency_days=int(f["recency_days"]),
        forecasts=[
            CustomerForecast(
                horizon_days=h,
                forecast=float(r[f"pred_clv_{h}"]),
                p10=float(r[f"pred_clv_{h}_p10"]),
                p50=float(r[f"pred_clv_{h}_p50"]),
                p90=float(r[f"pred_clv_{h}_p90"]),
            )
            for h in (180, 360)
        ],
        features={c: float(f[c]) for c in FEATURE_COLS},
    )


@app.get("/jobs/{job_id}/customers/{customer_id}/explanation", response_model=Explanation)
def get_explanation(job_id: str, customer_id: int, horizon: int = 360):
    if horizon not in (180, 360):
        raise HTTPException(status_code=422, detail="horizon must be 180 or 360.")
    f_row, _ = _customer_rows(job_id, customer_id)
    # SHAP explainers are slow to build, so they're created on first use and then reused.
    if not hasattr(app.state, "explainers"):
        app.state.explainers = build_explainers(app.state.models)
    result = explain_customer(f_row, app.state.models, app.state.explainers, horizon)
    return Explanation(customer_id=customer_id, **result)
