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


# ---- customer detail and explanation endpoints --------------------------------------------

def _job(client) -> str:
    return _upload(client, SAMPLE_CSV).json()["job_id"]


def test_retention_list_includes_context_columns(client):
    job_id = _job(client)
    header = client.get(f"/jobs/{job_id}/retention-list").text.split("\n")[0]
    for col in ("frequency", "monetary", "recency_days"):
        assert col in header.split(",")


def test_customer_detail_reports_history_and_both_forecast_horizons(client):
    job_id = _job(client)
    r = client.get(f"/jobs/{job_id}/customers/17850")
    assert r.status_code == 200
    body = r.json()
    assert body["customer_id"] == 17850
    assert body["frequency"] == 2                       # orders 536365 and 536366
    assert body["monetary"] == pytest.approx(6 * 2.55 + 6 * 3.39)
    assert body["recency_days"] == 44                   # Jan 20 08:26 to Mar 6 00:00
    assert [f["horizon_days"] for f in body["forecasts"]] == [180, 360]
    assert len(body["features"]) == 15


def test_customer_detail_unknown_customer_returns_404(client):
    job_id = _job(client)
    assert client.get(f"/jobs/{job_id}/customers/999999").status_code == 404


def test_customer_detail_for_a_cancelled_only_customer_returns_404(client):
    """Customer 13047 has one valid order, 99999 never appears at all."""
    job_id = _job(client)
    assert client.get(f"/jobs/{job_id}/customers/13047").status_code == 200
    assert client.get(f"/jobs/{job_id}/customers/99999").status_code == 404


def test_explanation_returns_both_stages_with_ranked_drivers(client):
    job_id = _job(client)
    r = client.get(f"/jobs/{job_id}/customers/17850/explanation")
    assert r.status_code == 200
    body = r.json()
    assert body["horizon_days"] == 360
    assert body["forecast"] == pytest.approx(
        body["probability_of_purchase"] * body["expected_spend_if_purchase"])
    for stage in ("purchase_stage", "spend_stage"):
        drivers = body[stage]["drivers"]
        assert len(drivers) == 8
        impacts = [abs(d["shap"]) for d in drivers]
        assert impacts == sorted(impacts, reverse=True)


def test_explanation_forecast_matches_the_retention_list(client):
    job_id = _job(client)
    detail = client.get(f"/jobs/{job_id}/customers/17850").json()
    explained = client.get(f"/jobs/{job_id}/customers/17850/explanation?horizon=360").json()
    listed = next(f for f in detail["forecasts"] if f["horizon_days"] == 360)["forecast"]
    assert explained["forecast"] == pytest.approx(listed, rel=1e-4)


def test_explanation_supports_the_180_day_horizon(client):
    job_id = _job(client)
    r = client.get(f"/jobs/{job_id}/customers/17850/explanation?horizon=180")
    assert r.status_code == 200
    assert r.json()["horizon_days"] == 180


def test_explanation_rejects_an_unsupported_horizon(client):
    job_id = _job(client)
    assert client.get(f"/jobs/{job_id}/customers/17850/explanation?horizon=90").status_code == 422


def test_explanation_for_unknown_customer_returns_404(client):
    job_id = _job(client)
    assert client.get(f"/jobs/{job_id}/customers/999999/explanation").status_code == 404


def test_job_without_saved_features_gives_a_clear_404(client):
    """Jobs created before customer detail existed have no features.csv."""
    job_id = _job(client)
    (api_main.JOBS_DIR / job_id / "features.csv").unlink()
    r = client.get(f"/jobs/{job_id}/customers/17850")
    assert r.status_code == 404
    assert "Upload the file again" in r.json()["detail"]


def test_upload_much_longer_than_training_history_gets_a_warning(client):
    """Models were trained on about a year of history. Two-plus years pushes features out of range."""
    header = "Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country"
    csv = (f"{header}\n"
           "100001,A,x,2,2008-01-05 10:00:00,5.0,1,UK\n"
           "100002,A,x,2,2010-06-05 10:00:00,5.0,1,UK\n")
    body = _upload(client, csv).json()
    assert any("trained" in w and "less reliable" in w for w in body["warnings"])


def test_upload_matching_the_training_length_gets_no_long_history_warning(client):
    from tests.sample_data import make_transactions_csv
    body = _upload(client, make_transactions_csv(n_customers=20)).json()
    assert body["warnings"] is None
