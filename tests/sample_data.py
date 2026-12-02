"""Small hand-made dataset in the online_retail_II.csv format.

Contents, and what each row is meant to exercise:
  536365  customer 17850  valid                     -> kept
  536366  customer 17850  valid, second order       -> kept
  536367  customer 13047  valid                     -> kept
  C536368 customer 13047  cancellation (C prefix)   -> dropped
  536369  no Customer ID                             -> dropped
  536370  customer 14688  valid                     -> kept

Expected after cleaning: 4 rows, 3 customers, span of 59 days (triggers the
short-history warning in the API).
"""

SAMPLE_CSV = """Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country
536365,85123A,LANTERN,6,2010-01-05 08:26:00,2.55,17850,United Kingdom
536366,71053,LANTERN,6,2010-01-20 08:26:00,3.39,17850,United Kingdom
536367,84406B,CARD,8,2010-02-10 09:00:00,2.75,13047,United Kingdom
C536368,84029G,MUG,-1,2010-02-11 09:00:00,1.0,13047,United Kingdom
536369,22752,BAG,2,2010-03-01 10:00:00,4.0,,United Kingdom
536370,22633,BOX,3,2010-03-05 10:00:00,1.5,14688,France
"""

SAMPLE_CLEAN_ROWS = 4
SAMPLE_CUSTOMERS = 3


def make_transactions_csv(n_customers: int = 120, seed: int = 7, span_days: int = 330) -> str:
    """A reproducible synthetic transaction history in the online_retail_II format.

    Each customer gets 1 to 8 orders at random dates across `span_days`, each order has 1 to
    3 lines. Large enough to give every value tier some customers, small enough to score in
    well under a second.
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2010-01-01 09:00:00")
    lines, invoice = [], 500000
    for customer in range(1, n_customers + 1):
        n_orders = int(rng.integers(1, 9))
        days = np.sort(rng.integers(0, span_days, size=n_orders))
        for day in days:
            invoice += 1
            for _ in range(int(rng.integers(1, 4))):
                lines.append({
                    "Invoice": str(invoice),
                    "StockCode": f"S{int(rng.integers(1, 40))}",
                    "Description": "ITEM",
                    "Quantity": int(rng.integers(1, 13)),
                    "InvoiceDate": (start + pd.Timedelta(days=int(day))).strftime("%Y-%m-%d %H:%M:%S"),
                    "Price": round(float(rng.uniform(1, 20)), 2),
                    "Customer ID": 10000 + customer,
                    "Country": "United Kingdom",
                })
    return pd.DataFrame(lines).to_csv(index=False)
