"""CLV Retention Engine dashboard.

Start the API first, then the dashboard, both from the project root:

    uvicorn src.api.main:app --reload
    streamlit run src/app/streamlit_app.py
"""
import sys
from pathlib import Path

# Streamlit puts this file's folder on the path, not the project root, so add the root
# to let `from src...` imports work however the app is launched.
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from src.app import api_client  # noqa: E402
from src.app.api_client import DEFAULT_API_URL, ApiError  # noqa: E402
from src.app.whatif import compare_strategies  # noqa: E402

st.set_page_config(page_title="CLV Retention Engine", layout="wide")

TIER_ORDER = ["Platinum", "Gold", "Silver", "Bronze"]
TIER_COLORS = {"Platinum": "#4C6EF5", "Gold": "#F59F00", "Silver": "#868E96", "Bronze": "#C2764A"}
TIER_TEXT_COLORS = {"Platinum": "blue", "Gold": "orange", "Silver": "gray", "Bronze": "red"}
RAISES, LOWERS = "#2F9E44", "#E03131"
VIEWS = ["Overview", "Value tiers", "At-risk customers", "Customer view", "Budget what-if"]

REQUIRED_COLUMNS = ["Invoice", "StockCode", "Description", "Quantity",
                    "InvoiceDate", "Price", "Customer ID", "Country"]

FEATURE_LABELS = {
    "frequency": "Number of orders",
    "monetary": "Total spend",
    "avg_order_value": "Average order value",
    "avg_qty_per_order": "Average items per order",
    "avg_distinct_products_per_order": "Average distinct products per order",
    "recency_days": "Days since last order",
    "tenure_days": "Days since first order",
    "mean_gap_days": "Average days between orders",
    "std_gap_days": "Variation in days between orders",
    "gap_anomaly": "Quieter than their usual rhythm",
    "rev_last_30d": "Spend in last 30 days",
    "rev_last_60d": "Spend in last 60 days",
    "rev_last_90d": "Spend in last 90 days",
    "rev_last_180d": "Spend in last 180 days",
    "is_single_purchase": "One-time buyer",
}
YES_NO_FEATURES = {"gap_anomaly", "is_single_purchase"}
MONEY_FEATURES = {"monetary", "avg_order_value", "rev_last_30d", "rev_last_60d",
                  "rev_last_90d", "rev_last_180d"}
DAY_FEATURES = {"recency_days", "tenure_days", "mean_gap_days", "std_gap_days"}

GBP = "£%.0f"
COLUMN_CONFIG = {
    "customer_id": st.column_config.NumberColumn("Customer", format="%d"),
    "value_tier": st.column_config.TextColumn("Tier"),
    "at_risk_high_value": st.column_config.CheckboxColumn("At risk"),
    "pred_clv_180": st.column_config.NumberColumn("Forecast 180d", format=GBP),
    "pred_clv_180_p10": st.column_config.NumberColumn("Low 180d (P10)", format=GBP),
    "pred_clv_180_p90": st.column_config.NumberColumn("High 180d (P90)", format=GBP),
    "pred_clv_360": st.column_config.NumberColumn("Forecast 360d", format=GBP),
    "pred_clv_360_p10": st.column_config.NumberColumn("Low 360d (P10)", format=GBP),
    "pred_clv_360_p90": st.column_config.NumberColumn("High 360d (P90)", format=GBP),
    "frequency": st.column_config.NumberColumn("Orders", format="%d"),
    "monetary": st.column_config.NumberColumn("Past spend", format=GBP),
    "recency_days": st.column_config.NumberColumn("Days since last order", format="%d"),
}


# ---------------------------------------------------------------- helpers

def money(x: float) -> str:
    return f"£{x:,.0f}"


def feature_label(feature: str) -> str:
    return FEATURE_LABELS.get(feature, feature)


def format_feature_value(feature: str, value: float) -> str:
    if feature in YES_NO_FEATURES:
        return "yes" if value >= 0.5 else "no"
    if feature in MONEY_FEATURES:
        return money(value)
    if feature in DAY_FEATURES:
        return f"{value:,.0f} days"
    return f"{value:,.1f}"


def show_table(df: pd.DataFrame, columns: list, height: int = None):
    columns = [c for c in columns if c in df.columns]
    config = {c: COLUMN_CONFIG[c] for c in columns if c in COLUMN_CONFIG}
    options = {"height": height} if height else {}
    st.dataframe(df[columns], column_config=config, hide_index=True, width="stretch", **options)


def csv_download(df: pd.DataFrame, label: str, file_name: str, key: str):
    st.download_button(label, data=df.to_csv(index=False).encode("utf-8"),
                       file_name=file_name, mime="text/csv", key=key)


@st.cache_data(show_spinner="Loading results...")
def load_results(api_url: str, job_id: str) -> pd.DataFrame:
    return api_client.get_retention_list(api_url, job_id)


@st.cache_data(show_spinner=False)
def load_model_info(api_url: str) -> dict:
    return api_client.get_model_info(api_url)


@st.cache_data(show_spinner="Loading customer...")
def load_customer(api_url: str, job_id: str, customer_id: int) -> dict:
    return api_client.get_customer(api_url, job_id, customer_id)


@st.cache_data(show_spinner="Working out what drives this score...")
def load_explanation(api_url: str, job_id: str, customer_id: int, horizon: int) -> dict:
    return api_client.get_explanation(api_url, job_id, customer_id, horizon)


# ---------------------------------------------------------------- sidebar

def render_sidebar():
    st.sidebar.title("CLV Retention Engine")
    api_url = st.sidebar.text_input("API address", value=DEFAULT_API_URL)

    api_ok = False
    try:
        health = api_client.check_health(api_url)
        api_ok = health.get("models_loaded", False)
        if api_ok:
            st.sidebar.success("API connected, models loaded")
        else:
            st.sidebar.warning("API is running but its models did not load")
    except ApiError as e:
        st.sidebar.error(str(e))

    st.sidebar.subheader("1. Upload transactions")
    uploaded = st.sidebar.file_uploader("Transaction CSV", type=["csv"],
                                        label_visibility="collapsed")
    with st.sidebar.expander("Required columns"):
        st.code(", ".join(REQUIRED_COLUMNS), language=None)

    if st.sidebar.button("Score customers", type="primary", key="score_button",
                         disabled=uploaded is None or not api_ok):
        with st.spinner("Cleaning data, building features and scoring customers..."):
            try:
                st.session_state["job"] = api_client.upload_transactions(
                    api_url, uploaded.name, uploaded.getvalue())
                st.session_state["view"] = "Overview"
            except ApiError as e:
                st.sidebar.error(f"Upload failed: {e}")

    st.sidebar.subheader("Or open an earlier job")
    job_id = st.sidebar.text_input("Job ID", label_visibility="collapsed",
                                   placeholder="Paste a job ID")
    if st.sidebar.button("Open job", key="open_job_button", disabled=not job_id or not api_ok):
        try:
            st.session_state["job"] = api_client.get_job(api_url, job_id.strip())
            st.session_state["view"] = "Overview"
        except ApiError as e:
            st.sidebar.error(str(e))

    return api_url, api_ok


# ---------------------------------------------------------------- views

def render_landing(api_ok: bool):
    st.title("Predict customer value. Decide who to keep.")
    st.write("Upload a transaction history and get a forecast of what each customer will "
             "spend over the next 180 and 360 days, grouped into value tiers, with a list of "
             "valuable customers who are going quiet.")
    st.markdown("**How it works**")
    st.markdown("1. Upload your transaction CSV in the sidebar.\n"
                "2. Click **Score customers**.\n"
                "3. Explore the results, then download the retention list.")
    st.markdown("**Your file needs these columns:**")
    st.code(", ".join(REQUIRED_COLUMNS), language=None)
    if not api_ok:
        st.info("The API isn't connected yet. See the sidebar for the command to start it.")


def render_overview(job: dict, results: pd.DataFrame):
    for warning in job.get("warnings") or []:
        st.warning(warning)

    cols = st.columns(4)
    cols[0].metric("Customers scored", f"{job['n_customers']:,}")
    cols[1].metric("Forecast revenue, next 360 days", money(job["total_predicted_clv_360"]))
    cols[2].metric("At-risk high-value customers", f"{job['at_risk_high_value_count']:,}")
    cols[3].metric("Scored as of", job["scoring_cutoff"])
    st.caption(f"Built from {job['n_transactions_cleaned']:,} valid transactions. "
               f"Job {job['job_id']}")

    st.subheader("Export")
    csv_download(results, "Download full retention list (CSV)",
                 f"retention_list_{job['job_id'][:8]}.csv", "dl_full")

    st.subheader("Highest-value customers")
    top = results.nlargest(10, "pred_clv_360")
    show_table(top, ["customer_id", "value_tier", "pred_clv_360", "pred_clv_360_p10",
                     "pred_clv_360_p90", "monetary", "frequency", "recency_days",
                     "at_risk_high_value"])


def _tier_bar(summary: pd.DataFrame, column: str, title: str, as_money: bool):
    text = [money(v) if as_money else f"{int(v):,}" for v in summary[column]]
    fig = go.Figure(go.Bar(
        x=summary.index, y=summary[column], text=text, textposition="outside",
        marker_color=[TIER_COLORS[t] for t in summary.index],
    ))
    fig.update_layout(title=title, height=340, margin=dict(t=50, b=10, l=10, r=10),
                      yaxis=dict(tickprefix="£" if as_money else ""), showlegend=False)
    return fig


def render_tiers(api_url: str, job: dict, results: pd.DataFrame):
    summary = (results.groupby("value_tier")
               .agg(customers=("customer_id", "count"),
                    forecast_360=("pred_clv_360", "sum"),
                    average_360=("pred_clv_360", "mean"))
               .reindex(TIER_ORDER).fillna(0))

    left, right = st.columns(2)
    left.plotly_chart(_tier_bar(summary, "customers", "Customers per tier", False),
                      width="stretch", key="tier_customers")
    right.plotly_chart(_tier_bar(summary, "forecast_360", "Forecast revenue per tier (360 days)", True),
                       width="stretch", key="tier_revenue")

    try:
        b = load_model_info(api_url)["tier_boundaries"]
        st.caption(
            f"Tiers are set by each customer's 360-day forecast: Platinum above {money(b['b75'])}, "
            f"Gold {money(b['b50'])} to {money(b['b75'])}, Silver {money(b['b25'])} to "
            f"{money(b['b50'])}, Bronze up to {money(b['b25'])}. These cut-offs are fixed from "
            f"training, so tier sizes can differ from file to file.")
    except ApiError:
        pass

    table = summary.reset_index().rename(columns={"value_tier": "Tier"})
    table["Share of customers"] = table["customers"] / table["customers"].sum()
    table["Share of forecast revenue"] = table["forecast_360"] / table["forecast_360"].sum()
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "customers": st.column_config.NumberColumn("Customers", format="%d"),
        "forecast_360": st.column_config.NumberColumn("Forecast revenue (360d)", format=GBP),
        "average_360": st.column_config.NumberColumn("Average per customer", format=GBP),
        "Share of customers": st.column_config.NumberColumn(format="percent"),
        "Share of forecast revenue": st.column_config.NumberColumn(format="percent"),
    })

    st.subheader("Customers in a tier")
    tier = st.selectbox("Tier", TIER_ORDER, key="tier_select")
    in_tier = results[results["value_tier"] == tier].sort_values("pred_clv_360", ascending=False)
    show_table(in_tier, ["customer_id", "value_tier", "pred_clv_360", "pred_clv_360_p10",
                         "pred_clv_360_p90", "pred_clv_180", "monetary", "frequency",
                         "recency_days", "at_risk_high_value"], height=380)
    csv_download(in_tier, f"Download {tier} customers (CSV)",
                 f"{tier.lower()}_customers_{job['job_id'][:8]}.csv", "dl_tier")


def render_at_risk(job: dict, results: pd.DataFrame):
    st.write("Customers in the **Gold or Platinum** tier who have already been quiet for "
             "longer than their own usual gap between orders. These are valuable customers "
             "worth contacting before they drift away.")
    at_risk = results[results["at_risk_high_value"]].sort_values("pred_clv_360", ascending=False)
    if at_risk.empty:
        st.info("No at-risk high-value customers in this file.")
        return

    c1, c2 = st.columns(2)
    c1.metric("At-risk high-value customers", f"{len(at_risk):,}")
    c2.metric("Forecast revenue at stake (360 days)", money(at_risk["pred_clv_360"].sum()))
    show_table(at_risk, ["customer_id", "value_tier", "pred_clv_360", "pred_clv_360_p10",
                         "pred_clv_360_p90", "monetary", "frequency", "recency_days"], height=420)
    csv_download(at_risk, "Download at-risk list (CSV)",
                 f"at_risk_customers_{job['job_id'][:8]}.csv", "dl_risk")


def _forecast_range_chart(forecasts: list):
    labels = [f"Next {f['horizon_days']} days" for f in forecasts]
    fig = go.Figure()
    for i, (label, f) in enumerate(zip(labels, forecasts)):
        fig.add_trace(go.Scatter(
            x=[f["p10"], f["p90"]], y=[label, label], mode="lines",
            line=dict(width=10, color="#CED4DA"), hoverinfo="skip",
            name="Likely range (P10 to P90)", showlegend=(i == 0)))
    fig.add_trace(go.Scatter(
        x=[f["p50"] for f in forecasts], y=labels, mode="markers", name="Median (P50)",
        marker=dict(symbol="diamond", size=13, color="#495057")))
    fig.add_trace(go.Scatter(
        x=[f["forecast"] for f in forecasts], y=labels, mode="markers", name="Forecast",
        marker=dict(size=13, color="#4C6EF5")))
    fig.update_layout(height=230, margin=dict(t=10, b=10, l=10, r=10),
                      xaxis=dict(title="Revenue", tickprefix="£"),
                      legend=dict(orientation="h", y=-0.35))
    return fig


def _driver_chart(stage: dict):
    labels = [f"{feature_label(d['feature'])} = {format_feature_value(d['feature'], d['value'])}"
              for d in stage["drivers"]]
    values = [d["shap"] for d in stage["drivers"]]
    if abs(stage["other_shap"]) > 1e-9:
        labels.append("All other features")
        values.append(stage["other_shap"])
    fig = go.Figure(go.Bar(
        x=values[::-1], y=labels[::-1], orientation="h",
        marker_color=[RAISES if v >= 0 else LOWERS for v in values[::-1]]))
    fig.update_layout(height=380, margin=dict(t=10, b=10, l=10, r=10),
                      xaxis=dict(title="Lowers the score  |  Raises the score",
                                 zeroline=True, zerolinewidth=2))
    return fig


def render_customer(api_url: str, job: dict, results: pd.DataFrame):
    job_id = job["job_id"]
    ordered = results.sort_values("pred_clv_360", ascending=False)["customer_id"].tolist()
    customer_id = st.selectbox("Customer (highest forecast first, type to search)", ordered,
                               key=f"customer_{job_id}")
    horizon = st.radio("Explain the forecast for", [360, 180], horizontal=True,
                       format_func=lambda h: f"the next {h} days", key="explain_horizon")

    try:
        detail = load_customer(api_url, job_id, int(customer_id))
    except ApiError as e:
        st.error(str(e))
        return

    tier = detail["value_tier"]
    st.markdown(f"### Customer {customer_id}  :{TIER_TEXT_COLORS.get(tier, 'gray')}[{tier}]")
    if detail["at_risk_high_value"]:
        st.warning("At risk: a high-value customer who has been quiet for longer than usual.")

    m = st.columns(3)
    m[0].metric("Orders so far", f"{detail['frequency']:,}")
    m[1].metric("Total spend so far", money(detail["monetary"]))
    m[2].metric("Days since last order", f"{detail['recency_days']:,}")

    st.subheader("Forecast")
    st.plotly_chart(_forecast_range_chart(detail["forecasts"]), width="stretch",
                    key=f"range_{customer_id}")
    st.caption("The grey bar is the likely range: it is designed to contain the customer's "
               "actual revenue about 80% of the time.")
    forecast_table = pd.DataFrame([{
        "Period": f"Next {f['horizon_days']} days", "Forecast": f["forecast"],
        "Low (P10)": f["p10"], "Median (P50)": f["p50"], "High (P90)": f["p90"],
    } for f in detail["forecasts"]])
    st.dataframe(forecast_table, hide_index=True, width="stretch",
                 column_config={c: st.column_config.NumberColumn(format=GBP)
                                for c in forecast_table.columns if c != "Period"})

    st.subheader(f"Why this forecast: the next {horizon} days")
    try:
        exp = load_explanation(api_url, job_id, int(customer_id), horizon)
    except ApiError as e:
        st.error(str(e))
        return

    st.write(f"Forecast = **chance of buying** x **expected spend if they buy**: "
             f"**{exp['probability_of_purchase']:.0%}** x **{money(exp['expected_spend_if_purchase'])}** "
             f"= **{money(exp['forecast'])}**")
    left, right = st.columns(2)
    with left:
        st.markdown("**What drives the chance of buying**")
        st.plotly_chart(_driver_chart(exp["purchase_stage"]), width="stretch",
                        key=f"purchase_{customer_id}_{horizon}")
    with right:
        st.markdown("**What drives how much they spend**")
        st.plotly_chart(_driver_chart(exp["spend_stage"]), width="stretch",
                        key=f"spend_{customer_id}_{horizon}")
    st.caption("Each bar shows how much a feature moves this customer's score compared with an "
               "average customer. Green raises it, red lowers it. The label shows this "
               "customer's value for that feature.")


def render_whatif(job: dict, results: pd.DataFrame):
    st.write("Compare two ways of spending a retention budget. The model forecasts what each "
             "customer is likely to spend. **How much a campaign actually adds is your "
             "assumption**, set with the uplift slider below.")

    c1, c2, c3, c4 = st.columns(4)
    horizon = c1.radio("Forecast period", [360, 180], horizontal=True,
                       format_func=lambda h: f"{h} days", key="whatif_horizon")
    # Default budget covers roughly a quarter of customers, so the strategies differ.
    default_budget = float(max(100, round(len(results) * 0.25 * 2.0 / 100) * 100))
    budget = c2.number_input("Total budget (£)", min_value=0.0, value=default_budget, step=100.0,
                             key=f"whatif_budget_{job['job_id']}")
    cost = c3.number_input("Cost per customer contacted (£)", min_value=0.01, value=2.0, step=0.5)
    uplift = c4.slider("Uplift rate", 0, 30, 5, format="%d%%",
                       help="The share of a contacted customer's forecast revenue that the "
                            "campaign is expected to add. At 5%, a customer forecast at £1,000 "
                            "adds £50.")

    forecasts = results[f"pred_clv_{horizon}"]
    comparison = compare_strategies(forecasts, budget, cost, uplift / 100)
    contacted = int(comparison["customers_contacted"].iloc[0])
    if contacted == 0:
        st.warning("This budget doesn't cover even one customer at that cost.")
        return

    if contacted >= len(results):
        st.info("This budget covers every customer, so both strategies contact the same "
                "people. Lower the budget or raise the cost per contact to see how targeting "
                "compares.")

    m = st.columns(2)
    m[0].metric("Customers you can contact", f"{contacted:,} of {len(results):,}")
    m[1].metric("Campaign spend", money(comparison["spend"].iloc[0]))

    by_name = comparison.set_index("strategy")
    uniform, top_n = by_name.iloc[0], by_name.iloc[1]
    st.success(f"Targeting the top {contacted:,} customers earns about "
               f"{money(top_n['net_gain'] - uniform['net_gain'])} more than picking customers "
               f"without regard to value.")

    fig = go.Figure(go.Bar(
        x=comparison["strategy"], y=comparison["net_gain"],
        marker_color=[RAISES if v >= 0 else LOWERS for v in comparison["net_gain"]],
        text=[money(v) for v in comparison["net_gain"]], textposition="outside"))
    fig.update_layout(title="Net gain after campaign spend", height=360,
                      margin=dict(t=50, b=10, l=10, r=10), yaxis=dict(tickprefix="£"))
    st.plotly_chart(fig, width="stretch", key="whatif_chart")

    table = comparison.rename(columns={
        "strategy": "Strategy", "expected_extra_revenue": "Expected extra revenue",
        "net_gain": "Net gain", "roi": "ROI", "break_even_uplift": "Break-even uplift"})
    st.dataframe(table[["Strategy", "Expected extra revenue", "Net gain", "ROI", "Break-even uplift"]],
                 hide_index=True, width="stretch", column_config={
                     "Expected extra revenue": st.column_config.NumberColumn(format=GBP),
                     "Net gain": st.column_config.NumberColumn(format=GBP),
                     "ROI": st.column_config.NumberColumn(format="percent"),
                     "Break-even uplift": st.column_config.NumberColumn(format="percent"),
                 })
    st.caption("Break-even uplift is the lowest uplift at which a strategy earns back what it "
               "costs. This is a what-if on your assumption, not a prediction of campaign results.")

    target_list = results.nlargest(contacted, f"pred_clv_{horizon}")[
        ["customer_id", "value_tier", f"pred_clv_{horizon}"]]
    csv_download(target_list, f"Download the top {contacted:,} customers to contact (CSV)",
                 "top_n_contact_list.csv", "dl_target")


# ---------------------------------------------------------------- main

def main():
    api_url, api_ok = render_sidebar()
    job = st.session_state.get("job")
    if job is None:
        render_landing(api_ok)
        return

    try:
        results = load_results(api_url, job["job_id"])
    except ApiError as e:
        st.error(str(e))
        return

    st.title("CLV Retention Engine")
    view = st.radio("View", VIEWS, horizontal=True, key="view", label_visibility="collapsed")
    st.divider()

    if view == "Overview":
        render_overview(job, results)
    elif view == "Value tiers":
        render_tiers(api_url, job, results)
    elif view == "At-risk customers":
        render_at_risk(job, results)
    elif view == "Customer view":
        render_customer(api_url, job, results)
    else:
        render_whatif(job, results)


main()
