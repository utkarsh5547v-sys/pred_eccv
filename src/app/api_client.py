"""Thin client for the CLV Retention Engine API.

The dashboard never imports the models directly. It only talks to the API, as the
architecture in the synopsis describes, so the dashboard and the model service can later
run in separate containers without any code change.
"""
import io
import os

import pandas as pd
import requests

DEFAULT_API_URL = os.environ.get("CLV_API_URL", "http://127.0.0.1:8000")

# Scoring the full two-year dataset (about 90 MB) takes a while, so don't time out early.
TIMEOUT_SECONDS = 600


class ApiError(Exception):
    """Anything that went wrong talking to the API. The message is safe to show to a user."""

    def __init__(self, message: str, status_code: int = None):
        super().__init__(message)
        self.status_code = status_code


def _send(method: str, url: str, **kwargs):
    # A separate function so tests can reroute requests to an in-process test client.
    return requests.request(method, url, timeout=TIMEOUT_SECONDS, **kwargs)


def _detail_text(response) -> str:
    """Pull a readable message out of an error response (FastAPI puts it under 'detail')."""
    try:
        detail = response.json().get("detail", response.text)
    except Exception:
        return response.text or f"HTTP {response.status_code}"
    if isinstance(detail, list):  # request-validation errors arrive as a list of dicts
        return "; ".join(str(item.get("msg", item)) for item in detail)
    return str(detail)


def _call(base_url: str, method: str, path: str, **kwargs):
    url = base_url.rstrip("/") + path
    try:
        response = _send(method, url, **kwargs)
    except requests.exceptions.ConnectionError:
        local = any(host in base_url for host in ("127.0.0.1", "localhost"))
        hint = ("Start it with: uvicorn src.api.main:app --reload" if local
                else "If you're using Docker, check that the API container is running "
                     "and healthy with: docker compose ps")
        raise ApiError(f"Can't reach the API at {base_url}. {hint}")
    except requests.exceptions.Timeout:
        raise ApiError("The API took too long to respond. Try a smaller file.")
    if response.status_code >= 400:
        raise ApiError(_detail_text(response), response.status_code)
    return response


def check_health(base_url: str) -> dict:
    return _call(base_url, "GET", "/health").json()


def get_model_info(base_url: str) -> dict:
    return _call(base_url, "GET", "/model-info").json()


def upload_transactions(base_url: str, filename: str, content: bytes) -> dict:
    """Upload a transaction CSV. Returns the job summary."""
    files = {"file": (filename, content, "text/csv")}
    return _call(base_url, "POST", "/jobs", files=files).json()


def get_job(base_url: str, job_id: str) -> dict:
    return _call(base_url, "GET", f"/jobs/{job_id}").json()


def get_retention_list(base_url: str, job_id: str) -> pd.DataFrame:
    response = _call(base_url, "GET", f"/jobs/{job_id}/retention-list")
    return pd.read_csv(io.StringIO(response.text))


def get_customer(base_url: str, job_id: str, customer_id: int) -> dict:
    return _call(base_url, "GET", f"/jobs/{job_id}/customers/{customer_id}").json()


def get_explanation(base_url: str, job_id: str, customer_id: int, horizon: int = 360) -> dict:
    return _call(base_url, "GET", f"/jobs/{job_id}/customers/{customer_id}/explanation",
                 params={"horizon": horizon}).json()
