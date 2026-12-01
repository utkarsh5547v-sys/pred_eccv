"""Dashboard tests. These execute the real Streamlit script with Streamlit's headless
test runner, wired to the real API in-process, so they catch crashes that only show up
when the page actually renders (such as an invalid argument passed to a Streamlit widget).
"""
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

import src.api.main as api_main
from src.app import api_client
from src.app.whatif import compare_strategies
from src.scoring import MODELS_DIR
from tests.sample_data import make_transactions_csv

MODELS_PRESENT = (MODELS_DIR / "xgb_two_stage_clf_360.json").exists()
pytestmark = pytest.mark.skipif(not MODELS_PRESENT, reason="trained models not found in models/")

APP_PATH = str(Path(__file__).resolve().parents[1] / "src" / "app" / "streamlit_app.py")
BASE = "http://testserver"
VIEWS = ["Overview", "Value tiers", "At-risk customers", "Customer view", "Budget what-if"]


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(api_main, "JOBS_DIR", tmp_path / "uploads")
    with TestClient(api_main.app) as client:
        monkeypatch.setattr(api_client, "_send",
                            lambda method, url, **kw: client.request(method, url, **kw))
        monkeypatch.setattr(api_client, "DEFAULT_API_URL", BASE)
        yield client


@pytest.fixture
def job(api):
    return api_client.upload_transactions(BASE, "synthetic.csv", make_transactions_csv().encode())


@pytest.fixture
def results(job):
    return api_client.get_retention_list(BASE, job["job_id"])


def open_app(job=None) -> AppTest:
    at = AppTest.from_file(APP_PATH, default_timeout=120)
    if job is not None:
        at.session_state["job"] = job
    return at.run()


def go_to(at: AppTest, view: str) -> AppTest:
    at.radio(key="view").set_value(view)
    return at.run()


def metrics(at: AppTest) -> dict:
    return {m.label: m.value for m in at.metric}


# ---------------------------------------------------------------- landing

def test_landing_page_shows_before_anything_is_uploaded(api):
    at = open_app()
    assert not at.exception
    assert any("Predict customer value" in t.value for t in at.title)


def test_score_button_is_disabled_until_a_file_is_chosen(api):
    at = open_app()
    assert at.button(key="score_button").disabled


def test_sidebar_reports_a_healthy_api(api):
    at = open_app()
    assert any("API connected" in s.value for s in at.sidebar.success)


def test_unreachable_api_is_reported_in_the_sidebar(monkeypatch):
    def refuse(method, url, **kwargs):
        raise requests.exceptions.ConnectionError("refused")
    monkeypatch.setattr(api_client, "_send", refuse)

    at = open_app()
    assert not at.exception
    assert any("Can't reach the API" in e.value for e in at.sidebar.error)


# ---------------------------------------------------------------- every view renders

@pytest.mark.parametrize("view", VIEWS)
def test_every_view_renders_without_errors(api, job, view):
    at = go_to(open_app(job), view)
    assert not at.exception, [e.value for e in at.exception]


# ---------------------------------------------------------------- overview

def test_overview_metrics_match_the_job_summary(api, job):
    m = metrics(open_app(job))
    assert m["Customers scored"] == f"{job['n_customers']:,}"
    assert m["At-risk high-value customers"] == f"{job['at_risk_high_value_count']:,}"
    assert m["Scored as of"] == job["scoring_cutoff"]
    assert m["Forecast revenue, next 360 days"] == f"£{job['total_predicted_clv_360']:,.0f}"


def test_overview_offers_the_full_retention_list_download(api, job):
    at = open_app(job)
    assert not at.exception
    # The download button is not exposed by AppTest, so confirm the heading that owns it.
    assert any("Export" in h.value for h in at.subheader)


# ---------------------------------------------------------------- customer view

def test_customer_view_shows_the_same_history_as_the_api(api, job, results):
    at = go_to(open_app(job), "Customer view")
    top_customer = int(results.sort_values("pred_clv_360", ascending=False)["customer_id"].iloc[0])
    detail = api_client.get_customer(BASE, job["job_id"], top_customer)

    m = metrics(at)
    assert m["Orders so far"] == f"{detail['frequency']:,}"
    assert m["Total spend so far"] == f"£{detail['monetary']:,.0f}"
    assert m["Days since last order"] == f"{detail['recency_days']:,}"


def test_selecting_another_customer_updates_the_page(api, job, results):
    at = go_to(open_app(job), "Customer view")
    ordered = results.sort_values("pred_clv_360", ascending=False)["customer_id"].tolist()
    other = int(ordered[len(ordered) // 2])

    at.selectbox(key=f"customer_{job['job_id']}").set_value(other)
    at.run()

    assert not at.exception
    detail = api_client.get_customer(BASE, job["job_id"], other)
    assert metrics(at)["Orders so far"] == f"{detail['frequency']:,}"


def test_explanation_sentence_matches_the_api_forecast(api, job, results):
    at = go_to(open_app(job), "Customer view")
    top_customer = int(results.sort_values("pred_clv_360", ascending=False)["customer_id"].iloc[0])
    exp = api_client.get_explanation(BASE, job["job_id"], top_customer, 360)

    sentence = next(md.value for md in at.markdown if "chance of buying" in md.value and "=" in md.value)
    assert f"£{exp['forecast']:,.0f}" in sentence
    assert f"{exp['probability_of_purchase']:.0%}" in sentence


def test_switching_the_explanation_horizon_does_not_break_the_page(api, job):
    at = go_to(open_app(job), "Customer view")
    at.radio(key="explain_horizon").set_value(180)
    at.run()
    assert not at.exception


# ---------------------------------------------------------------- value tiers and at-risk

def test_tier_selection_renders_for_every_tier(api, job):
    at = go_to(open_app(job), "Value tiers")
    for tier in ["Platinum", "Gold", "Silver", "Bronze"]:
        at.selectbox(key="tier_select").set_value(tier)
        at.run()
        assert not at.exception, tier


def test_at_risk_view_counts_match_the_summary(api, job):
    at = go_to(open_app(job), "At-risk customers")
    assert not at.exception
    if job["at_risk_high_value_count"] == 0:
        assert any("No at-risk" in i.value for i in at.info)
    else:
        assert metrics(at)["At-risk high-value customers"] == f"{job['at_risk_high_value_count']:,}"


# ---------------------------------------------------------------- budget what-if

def test_whatif_contact_count_follows_budget_and_cost(api, job, results):
    at = go_to(open_app(job), "Budget what-if")
    at.number_input(key=f"whatif_budget_{job['job_id']}").set_value(20.0)
    at.run()
    assert metrics(at)["Customers you can contact"] == f"10 of {len(results)}"   # 20 / 2.0
    assert metrics(at)["Campaign spend"] == "£20"


def test_whatif_message_matches_the_calculation(api, job, results):
    at = go_to(open_app(job), "Budget what-if")
    at.number_input(key=f"whatif_budget_{job['job_id']}").set_value(20.0)
    at.run()

    expected = compare_strategies(results["pred_clv_360"], 20.0, 2.0, 0.05).set_index("strategy")
    diff = expected["net_gain"].iloc[1] - expected["net_gain"].iloc[0]
    assert any(f"£{diff:,.0f}" in s.value for s in at.success)


def test_whatif_warns_when_the_budget_covers_nobody(api, job):
    at = go_to(open_app(job), "Budget what-if")
    at.number_input(key=f"whatif_budget_{job['job_id']}").set_value(1.0)
    at.run()
    assert not at.exception
    assert any("doesn't cover" in w.value for w in at.warning)


def test_whatif_explains_when_the_budget_covers_everyone(api, job):
    at = go_to(open_app(job), "Budget what-if")
    at.number_input(key=f"whatif_budget_{job['job_id']}").set_value(100000.0)
    at.run()
    assert any("covers every customer" in i.value for i in at.info)
