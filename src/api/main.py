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
import mimetypes
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from src.scoring import (
    MODELS_DIR, RETENTION_LIST_PATH, load_models, load_tier_boundaries,
    score_features, score_transactions,
)
from src.api.schemas import (
    BenchmarksResponse, CustomerPrediction, HealthResponse, JobSummary,
    ModelInfo, PortfolioDatasetResponse, SimulateRequest, TopCustomer,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
JOBS_DIR = PROCESSED_DIR / "uploads"
STATIC_DIR = Path(__file__).resolve().parent / "static"
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
SAMPLE_CSV_PATH = PROJECT_ROOT / "data" / "sample_transactions.csv"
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


def _build_portfolio_response(df: pd.DataFrame, source: str, scoring_cutoff: str) -> PortfolioDatasetResponse:
    df_sorted = df.sort_values("pred_clv_360", ascending=False)
    at_risk_mask = df_sorted["at_risk_high_value"].astype(bool)
    customers = [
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
        for r in df_sorted.itertuples()
    ]
    return PortfolioDatasetResponse(
        source=source,
        scoring_cutoff=scoring_cutoff,
        n_customers=int(len(df_sorted)),
        tier_counts={str(t): int(c) for t, c in df_sorted["value_tier"].value_counts().items()},
        at_risk_high_value_count=int(at_risk_mask.sum()),
        total_predicted_clv_360=float(df_sorted["pred_clv_360"].sum()),
        total_predicted_clv_180=float(df_sorted["pred_clv_180"].sum()),
        at_risk_clv_360=float(df_sorted.loc[at_risk_mask, "pred_clv_360"].sum()),
        customers=customers,
    )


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
