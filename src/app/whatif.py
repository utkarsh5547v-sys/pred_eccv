"""Budget what-if: spread a retention budget evenly, or concentrate it on the best customers?

Every number here comes from two things: the model's forecasts, and an *uplift rate that
the user sets*. The model does not measure how well a campaign works. It only predicts
how much each customer is likely to spend. So the output is "what happens IF a campaign
adds this much", never a prediction of campaign results.

Definitions:
    uplift rate   share of a contacted customer's forecast revenue that the campaign is
                  expected to add. 5% means a customer forecast at 1,000 is worth 50 extra.
    uniform       contact customers chosen without regard to value (a random sample),
                  so the expected value is the average forecast times the number contacted.
    top-N         contact the N customers with the highest forecast.
    ROI           (extra revenue - spend) / spend.
    break-even    the lowest uplift rate at which a strategy earns back its spend.
"""
import pandas as pd

UNIFORM = "Uniform (customers picked without regard to value)"
TOP_N = "Top-N (highest forecast customers)"


def compare_strategies(forecasts: pd.Series, budget: float, cost_per_contact: float,
                       uplift_rate: float) -> pd.DataFrame:
    """Returns one row per strategy.

    forecasts        predicted revenue per customer, for the horizon being analysed
    budget           total money available for the campaign
    cost_per_contact what it costs to reach one customer
    uplift_rate      between 0 and 1
    """
    if cost_per_contact <= 0:
        raise ValueError("Cost per contact must be greater than zero.")
    if budget < 0:
        raise ValueError("Budget cannot be negative.")
    if not 0 <= uplift_rate <= 1:
        raise ValueError("Uplift rate must be between 0 and 1.")

    forecasts = forecasts.dropna().astype(float)
    n_contacts = int(min(budget // cost_per_contact, len(forecasts)))
    spend = n_contacts * cost_per_contact

    base_value = {
        UNIFORM: n_contacts * forecasts.mean() if len(forecasts) else 0.0,
        TOP_N: forecasts.nlargest(n_contacts).sum(),
    }

    rows = []
    for strategy, value in base_value.items():
        extra = value * uplift_rate
        rows.append({
            "strategy": strategy,
            "customers_contacted": n_contacts,
            "spend": spend,
            "forecast_revenue_of_contacted": value,
            "expected_extra_revenue": extra,
            "net_gain": extra - spend,
            "roi": (extra - spend) / spend if spend > 0 else None,
            "break_even_uplift": spend / value if value > 0 else None,
        })
    return pd.DataFrame(rows)
