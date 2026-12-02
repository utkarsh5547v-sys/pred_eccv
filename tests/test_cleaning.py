import io

import pandas as pd
import pytest

from src.cleaning import REQUIRED_COLUMNS, clean_transactions
from tests.sample_data import SAMPLE_CLEAN_ROWS, SAMPLE_CSV, SAMPLE_CUSTOMERS


def _raw(csv_text: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(csv_text), dtype={"Invoice": "string", "StockCode": "string"})


def test_sample_cleans_to_expected_rows_and_customers():
    cleaned = clean_transactions(_raw(SAMPLE_CSV))
    assert len(cleaned) == SAMPLE_CLEAN_ROWS
    assert cleaned["customer_id"].nunique() == SAMPLE_CUSTOMERS


def test_cancellations_are_dropped():
    cleaned = clean_transactions(_raw(SAMPLE_CSV))
    assert not cleaned["invoice"].str.startswith("C").any()


def test_missing_customer_id_is_dropped():
    cleaned = clean_transactions(_raw(SAMPLE_CSV))
    assert cleaned["customer_id"].notna().all()
    assert "536369" not in set(cleaned["invoice"])


def test_non_positive_quantity_and_price_are_dropped():
    csv = """Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country
100001,A,x,0,2010-01-01 10:00:00,1.0,1,UK
100002,A,x,2,2010-01-01 10:00:00,-1.0,1,UK
100003,A,x,2,2010-01-01 10:00:00,1.0,1,UK
"""
    cleaned = clean_transactions(_raw(csv))
    assert list(cleaned["invoice"]) == ["100003"]


def test_exact_duplicates_are_dropped():
    csv = """Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country
100001,A,x,2,2010-01-01 10:00:00,1.0,1,UK
100001,A,x,2,2010-01-01 10:00:00,1.0,1,UK
100002,B,y,1,2010-01-02 10:00:00,5.0,1,UK
"""
    assert len(clean_transactions(_raw(csv))) == 2


def test_revenue_is_quantity_times_price():
    cleaned = clean_transactions(_raw(SAMPLE_CSV))
    first = cleaned[cleaned["invoice"] == "536365"].iloc[0]
    assert first["revenue"] == pytest.approx(6 * 2.55)


def test_customer_id_is_integer_and_columns_are_renamed():
    cleaned = clean_transactions(_raw(SAMPLE_CSV))
    assert str(cleaned["customer_id"].dtype) == "int64"
    for col in ["invoice", "stock_code", "quantity", "invoice_timestamp", "customer_id", "revenue"]:
        assert col in cleaned.columns


def test_missing_required_column_raises_with_column_names():
    raw = _raw(SAMPLE_CSV).drop(columns=["Price"])
    with pytest.raises(ValueError, match="Missing required columns"):
        clean_transactions(raw)


def test_every_required_column_is_checked():
    base = _raw(SAMPLE_CSV)
    for col in REQUIRED_COLUMNS:
        with pytest.raises(ValueError):
            clean_transactions(base.drop(columns=[col]))


def test_all_cancelled_input_raises():
    csv = """Invoice,StockCode,Description,Quantity,InvoiceDate,Price,Customer ID,Country
C100001,A,x,-1,2010-01-01 10:00:00,1.0,1,UK
"""
    with pytest.raises(ValueError, match="No valid transactions"):
        clean_transactions(_raw(csv))
