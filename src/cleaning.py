"""Transaction cleaning, matching notebook 01 exactly.

The API uses this on uploaded CSVs. It must stay identical to the cleaning the models
were trained on, otherwise the feature distributions drift and predictions get worse
without any error being raised.
"""
import pandas as pd

# Column names exactly as they appear in online_retail_II.csv.
REQUIRED_COLUMNS = [
    "Invoice", "StockCode", "Description", "Quantity",
    "InvoiceDate", "Price", "Customer ID", "Country",
]

RENAME = {
    "Invoice": "invoice",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_timestamp",
    "Price": "unit_price",
    "Customer ID": "customer_id",
    "Country": "country",
}


def validate_columns(df: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. "
                         f"Expected the online_retail_II.csv format.")


def clean_transactions(raw: pd.DataFrame) -> pd.DataFrame:
    """Same rules as notebook 01:
    1. drop cancellation invoices (Invoice starts with 'C')
    2. drop rows with no Customer ID
    3. keep Quantity > 0 and Price > 0
    4. drop exact duplicates
    5. revenue = Quantity * Price
    6. Customer ID -> int64, columns renamed to snake_case
    """
    validate_columns(raw)
    df = raw.copy()

    df["Invoice"] = df["Invoice"].astype("string")
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], errors="raise")
    df["Quantity"] = pd.to_numeric(df["Quantity"], errors="coerce")
    df["Price"] = pd.to_numeric(df["Price"], errors="coerce")

    df = df[~df["Invoice"].str.startswith("C", na=False)]
    df = df.dropna(subset=["Customer ID", "Quantity", "Price", "InvoiceDate"])
    df = df[(df["Quantity"] > 0) & (df["Price"] > 0)]
    df = df.drop_duplicates()

    df["Customer ID"] = df["Customer ID"].astype("int64")
    df["revenue"] = df["Quantity"] * df["Price"]
    df = df.rename(columns=RENAME)

    if df.empty:
        raise ValueError("No valid transactions remain after cleaning.")
    return df.reset_index(drop=True)
