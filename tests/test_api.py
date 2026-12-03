import pytest
from fastapi.testclient import TestClient

import src.api.main as api_main
from src.scoring import MODELS_DIR
from tests.sample_data import SAMPLE_CLEAN_ROWS, SAMPLE_CSV, SAMPLE_CUSTOMERS

MODELS_PRESENT = (MODELS_DIR / "xgb_two_stage_clf_360.json").exists()
pytestmark = pytest.mark.skipif(not MODELS_PRESENT, reason="trained models not found in models/")


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Test client with the upload folder redirected to a temporary directory."""
    monkeypatch.setattr(api_main, "JOBS_DIR", tmp_path / "uploads")
    with TestClient(api_main.app) as c:
        yield c


def _upload(client, text: str, name: str = "transactions.csv"):
    return client.post("/jobs", files={"file": (name, text.encode("utf-8"), "text/csv")})


def test_root_redirects_to_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/docs"


def test_health_reports_models_loaded(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "models_loaded": True}


def test_model_info_describes_the_training_run(client):
    r = client.get("/model-info")
    assert r.status_code == 200
    body = r.json()
    assert body["final_cutoff"] == "2010-12-09"
    assert body["n_customers_trained_on"] == 4309
    assert set(body["horizons"]) == {"clv_180", "clv_360"}
    assert set(body["tier_boundaries"]) == {"b25", "b50", "b75"}
    assert len(body["feature_cols"]) == 15


def test_valid_upload_returns_201_and_a_summary(client):
    r = _upload(client, SAMPLE_CSV)
    assert r.status_code == 201
    body = r.json()
    assert body["n_transactions_cleaned"] == SAMPLE_CLEAN_ROWS
    assert body["n_customers"] == SAMPLE_CUSTOMERS
    assert body["scoring_cutoff"] == "2010-03-06"
    assert sum(body["tier_counts"].values()) == SAMPLE_CUSTOMERS
    assert len(body["top_customers"]) == SAMPLE_CUSTOMERS


def test_short_history_upload_gets_a_warning(client):
    body = _upload(client, SAMPLE_CSV).json()
    assert body["warnings"] is not None
    assert any("less reliable" in w for w in body["warnings"])


def test_uploaded_job_can_be_fetched_by_id(client):
    job_id = _upload(client, SAMPLE_CSV).json()["job_id"]
    r = client.get(f"/jobs/{job_id}")
    assert r.status_code == 200
    assert r.json()["job_id"] == job_id


def test_retention_list_download_has_one_row_per_customer(client):
    job_id = _upload(client, SAMPLE_CSV).json()["job_id"]
    r = client.get(f"/jobs/{job_id}/retention-list")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    lines = [line for line in r.text.strip().split("\n") if line]
    assert len(lines) - 1 == SAMPLE_CUSTOMERS
    assert lines[0].startswith("customer_id,value_tier,at_risk_high_value")


def test_missing_columns_return_422_naming_the_missing_columns(client):
    r = _upload(client, "Foo,Bar\n1,2\n")
    assert r.status_code == 422
    assert "Missing required columns" in r.json()["detail"]


def test_empty_file_returns_400(client):
    r = _upload(client, "")
    assert r.status_code == 400
    assert "empty" in r.json()["detail"].lower()


def test_file_with_no_valid_transactions_returns_422(client):
    header = "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country"
    r = _upload(client, f"{header}\nC100001,A,x,-1,2010-01-01 10:00:00,1.0,1,UK\n")
    assert r.status_code == 422


def test_malformed_job_id_is_rejected_before_touching_disk(client):
    r = client.get("/jobs/not-a-real-id")
    assert r.status_code == 400


def test_path_traversal_attempt_is_rejected(client):
    r = client.get("/jobs/..%2F..%2Fetc%2Fpasswd/retention-list")
    assert r.status_code in (400, 404)


def test_unknown_but_well_formed_job_id_returns_404(client):
    r = client.get("/jobs/" + "0" * 32)
    assert r.status_code == 404


def test_dashboard_endpoint_returns_html(client):
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "CLV Retention Engine" in r.text

    from pathlib import Path
    assets_dir = Path("frontend/dist/assets")
    if assets_dir.exists():
        for asset in assets_dir.iterdir():
            asset_res = client.get(f"/dashboard/assets/{asset.name}")
            assert asset_res.status_code == 200


def test_sample_csv_endpoint_returns_csv(client):
    r = client.get("/api/sample-csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "Invoice,StockCode" in r.text


def test_list_jobs_and_fetch_customers_json(client):
    job_id = _upload(client, SAMPLE_CSV).json()["job_id"]
    jobs_res = client.get("/api/jobs")
    assert jobs_res.status_code == 200
    jobs = jobs_res.json()
    assert len(jobs) == 1
    assert jobs[0]["job_id"] == job_id

    cust_res = client.get(f"/api/jobs/{job_id}/customers")
    assert cust_res.status_code == 200
    payload = cust_res.json()
    assert payload["n_customers"] == SAMPLE_CUSTOMERS
    assert len(payload["customers"]) == SAMPLE_CUSTOMERS


def test_simulate_endpoint_scores_feature_vector(client):
    payload = {
        "frequency": 10,
        "monetary": 3000.0,
        "avg_order_value": 300.0,
        "avg_qty_per_order": 30.0,
        "avg_distinct_products_per_order": 12.0,
        "recency_days": 15.0,
        "tenure_days": 300.0,
        "mean_gap_days": 30.0,
        "std_gap_days": 10.0,
        "gap_anomaly": 0,
        "rev_last_30d": 600.0,
        "rev_last_60d": 900.0,
        "rev_last_90d": 1200.0,
        "rev_last_180d": 1800.0,
        "is_single_purchase": 0,
    }
    r = client.post("/api/simulate", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["value_tier"] in {"Bronze", "Silver", "Gold", "Platinum"}
    assert body["pred_clv_360"] >= 0
    assert body["pred_clv_180"] >= 0


def test_benchmarks_endpoint_returns_metrics(client):
    r = client.get("/api/benchmarks")
    assert r.status_code == 200
    body = r.json()
    assert "validation_metrics" in body
    assert len(body["validation_metrics"]) > 0


def test_portfolio_endpoint_returns_baseline_when_present(client):
    r = client.get("/api/portfolio")
    assert r.status_code == 200
    body = r.json()
    assert body["n_customers"] == 4309
    assert len(body["customers"]) == 4309


def test_job_customer_explain_returns_shap_drivers(client):
    summary = _upload(client, SAMPLE_CSV).json()
    job_id = summary["job_id"]
    cust_id = summary["top_customers"][0]["customer_id"]

    r = client.get(f"/api/jobs/{job_id}/customers/{cust_id}/explain?horizon=360")
    assert r.status_code == 200
    body = r.json()
    assert body["customer_id"] == cust_id
    assert body["horizon"] == 360
    assert 0.0 <= body["purchase_probability"] <= 1.0
    assert len(body["propensity_drivers"]) == 15
    assert len(body["spend_drivers"]) == 15

    missing = client.get(f"/api/jobs/{job_id}/customers/99999999/explain")
    assert missing.status_code == 404


def test_simulate_explain_returns_shap_drivers(client):
    payload = {
        "frequency": 10,
        "monetary": 3000.0,
        "avg_order_value": 300.0,
        "avg_qty_per_order": 30.0,
        "avg_distinct_products_per_order": 12.0,
        "recency_days": 15.0,
        "tenure_days": 300.0,
        "mean_gap_days": 30.0,
        "std_gap_days": 10.0,
        "gap_anomaly": 0,
        "rev_last_30d": 600.0,
        "rev_last_60d": 900.0,
        "rev_last_90d": 1200.0,
        "rev_last_180d": 1800.0,
        "is_single_purchase": 0,
    }
    r = client.post("/api/simulate/explain?horizon=360", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body["horizon"] == 360
    assert len(body["spend_drivers"]) == 15
    assert len(body["propensity_drivers"]) == 15


def test_budget_whatif_compares_targeting_strategies(client):
    r = client.post(
        "/api/budget-whatif",
        json={
            "source": "baseline",
            "budget": 10000.0,
            "cost_per_customer": 25.0,
            "uplift_rate": 0.15,
            "horizon": 360,
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["max_customers_affordable"] == 400
    by_name = {s["strategy"]: s for s in body["strategies"]}
    assert set(by_name) == {"top_n_clv", "at_risk_priority", "uniform"}
    assert by_name["top_n_clv"]["expected_incremental_revenue"] >= by_name["uniform"]["expected_incremental_revenue"]


def test_synopsis_predict_and_batch_aliases(client):
    payload = {
        "frequency": 5,
        "monetary": 1000.0,
        "avg_order_value": 200.0,
        "avg_qty_per_order": 15.0,
        "avg_distinct_products_per_order": 8.0,
        "recency_days": 20.0,
        "tenure_days": 180.0,
        "mean_gap_days": 30.0,
        "std_gap_days": 5.0,
        "gap_anomaly": 0,
        "rev_last_30d": 200.0,
        "rev_last_60d": 400.0,
        "rev_last_90d": 600.0,
        "rev_last_180d": 1000.0,
        "is_single_purchase": 0,
    }
    single = client.post("/predict", json=payload)
    assert single.status_code == 200
    assert single.json()["value_tier"] in {"Bronze", "Silver", "Gold", "Platinum"}

    batch = client.post(
        "/predict/batch?horizon=180",
        files={"file": ("transactions.csv", SAMPLE_CSV.encode("utf-8"), "text/csv")},
    )
    assert batch.status_code == 201
    b_body = batch.json()
    assert b_body["horizon"] == 180
    assert b_body["summary"]["n_customers"] == SAMPLE_CUSTOMERS
    assert len(b_body["customers"]) == SAMPLE_CUSTOMERS


def test_oversized_upload_returns_413(client, monkeypatch):
    monkeypatch.setattr(api_main, "MAX_UPLOAD_BYTES", 100)
    r = _upload(client, SAMPLE_CSV)
    assert r.status_code == 413
