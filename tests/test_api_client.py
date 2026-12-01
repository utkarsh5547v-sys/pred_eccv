import pytest
import requests
from fastapi.testclient import TestClient

import src.api.main as api_main
from src.app import api_client
from src.app.api_client import ApiError
from src.scoring import MODELS_DIR
from tests.sample_data import SAMPLE_CSV

MODELS_PRESENT = (MODELS_DIR / "xgb_two_stage_clf_360.json").exists()
needs_models = pytest.mark.skipif(not MODELS_PRESENT, reason="trained models not found in models/")

BASE = "http://testserver"


@pytest.fixture
def routed(tmp_path, monkeypatch):
    """Route the client's HTTP calls to the in-process API instead of the network."""
    monkeypatch.setattr(api_main, "JOBS_DIR", tmp_path / "uploads")
    with TestClient(api_main.app) as client:
        monkeypatch.setattr(api_client, "_send",
                            lambda method, url, **kw: client.request(method, url, **kw))
        yield client


def test_unreachable_api_gives_a_message_that_says_how_to_start_it(monkeypatch):
    def refuse(method, url, **kwargs):
        raise requests.exceptions.ConnectionError("refused")
    monkeypatch.setattr(api_client, "_send", refuse)

    with pytest.raises(ApiError, match="uvicorn src.api.main:app"):
        api_client.check_health("http://127.0.0.1:9")


def test_timeout_gives_a_readable_message(monkeypatch):
    def slow(method, url, **kwargs):
        raise requests.exceptions.Timeout("slow")
    monkeypatch.setattr(api_client, "_send", slow)

    with pytest.raises(ApiError, match="too long"):
        api_client.check_health(BASE)


def test_trailing_slash_in_the_base_url_is_handled(monkeypatch):
    seen = []

    class Fake:
        status_code = 200
        def json(self): return {"status": "ok", "models_loaded": True}

    monkeypatch.setattr(api_client, "_send", lambda method, url, **kw: seen.append(url) or Fake())
    api_client.check_health("http://example.test/")
    assert seen == ["http://example.test/health"]


def test_error_response_with_a_string_detail_is_surfaced(monkeypatch):
    class Fake:
        status_code = 422
        text = ""
        def json(self): return {"detail": "Missing required columns: ['Price']"}

    monkeypatch.setattr(api_client, "_send", lambda method, url, **kw: Fake())
    with pytest.raises(ApiError) as exc:
        api_client.get_job(BASE, "x")
    assert "Missing required columns" in str(exc.value)
    assert exc.value.status_code == 422


def test_error_response_with_a_list_detail_is_flattened(monkeypatch):
    """FastAPI returns validation errors as a list of dicts."""
    class Fake:
        status_code = 422
        text = ""
        def json(self): return {"detail": [{"msg": "value is not a valid integer"}, {"msg": "field required"}]}

    monkeypatch.setattr(api_client, "_send", lambda method, url, **kw: Fake())
    with pytest.raises(ApiError) as exc:
        api_client.get_job(BASE, "x")
    assert "value is not a valid integer; field required" in str(exc.value)


def test_non_json_error_body_falls_back_to_the_text(monkeypatch):
    class Fake:
        status_code = 502
        text = "Bad gateway"
        def json(self): raise ValueError("not json")

    monkeypatch.setattr(api_client, "_send", lambda method, url, **kw: Fake())
    with pytest.raises(ApiError, match="Bad gateway"):
        api_client.get_job(BASE, "x")


@needs_models
def test_upload_then_fetch_round_trip(routed):
    job = api_client.upload_transactions(BASE, "t.csv", SAMPLE_CSV.encode())
    assert job["n_customers"] == 3

    assert api_client.get_job(BASE, job["job_id"])["job_id"] == job["job_id"]

    results = api_client.get_retention_list(BASE, job["job_id"])
    assert len(results) == 3
    assert {"customer_id", "value_tier", "pred_clv_360", "monetary"}.issubset(results.columns)

    customer = api_client.get_customer(BASE, job["job_id"], 17850)
    assert customer["frequency"] == 2

    explanation = api_client.get_explanation(BASE, job["job_id"], 17850, horizon=180)
    assert explanation["horizon_days"] == 180


@needs_models
def test_bad_upload_raises_api_error_with_the_servers_message(routed):
    with pytest.raises(ApiError, match="Missing required columns"):
        api_client.upload_transactions(BASE, "bad.csv", b"Foo,Bar\n1,2\n")


@needs_models
def test_unknown_customer_raises_api_error(routed):
    job = api_client.upload_transactions(BASE, "t.csv", SAMPLE_CSV.encode())
    with pytest.raises(ApiError) as exc:
        api_client.get_customer(BASE, job["job_id"], 999999)
    assert exc.value.status_code == 404


def test_unreachable_api_inside_docker_points_at_the_container_not_uvicorn(monkeypatch):
    """In Docker the API address is a service name like http://api:8000, where the advice
    to run uvicorn by hand would be wrong."""
    def refuse(method, url, **kwargs):
        raise requests.exceptions.ConnectionError("refused")
    monkeypatch.setattr(api_client, "_send", refuse)

    with pytest.raises(ApiError) as exc:
        api_client.check_health("http://api:8000")
    assert "docker compose ps" in str(exc.value)
    assert "uvicorn" not in str(exc.value)
