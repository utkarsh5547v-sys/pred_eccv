"""CLV Retention Engine API.

Run from the project root:
    uvicorn src.api.main:app --reload

Endpoints:
    GET  /health                          liveness + whether models loaded
    GET  /model-info                      training metadata and tier boundaries
    POST /jobs                            upload a transaction CSV, get a scored job
    GET  /jobs/{job_id}                   summary of a scored job
    GET  /jobs/{job_id}/retention-list    download the full scored customer list (CSV)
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

from src.scoring import (
    MODELS_DIR, load_models, load_tier_boundaries, score_transactions,
)
from src.api.schemas import HealthResponse, JobSummary, ModelInfo, TopCustomer

PROJECT_ROOT = Path(__file__).resolve().parents[2]
JOBS_DIR = PROJECT_ROOT / "data" / "processed" / "uploads"
JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")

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
        scored, cutoff, n_clean = score_transactions(raw, app.state.models, app.state.boundaries)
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

    job_id = uuid.uuid4().hex
    job_path = JOBS_DIR / job_id
    job_path.mkdir(parents=True)
    scored[EXPORT_COLS].to_csv(job_path / "retention_list.csv", index=False)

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
