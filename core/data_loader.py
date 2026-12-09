
import sqlite3
import pandas as pd
from pathlib import Path

# Duong dan den thu muc du an
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Duong dan den database
DB_PATH = (
    PROJECT_ROOT
    / "data"
    / "ai-merchant-revenue-assurance"
    / "data"
    / "revenue_assurance.sqlite"
)


# Ham ket noi database
def get_connection():
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    return sqlite3.connect(
        DB_PATH.as_uri() + "?mode=ro",
        uri=True
    )


# Ham doc du lieu don hang
def load_orders():
    conn = get_connection()

    try:
        query = """
            SELECT order_id, merchant_id, channel_code,
                   order_time, gmv_vnd, seller_basis_vnd,
                   customer_payable_vnd
            FROM sales_orders
        """

        df = pd.read_sql_query(query, conn)

        money_columns = [
            "gmv_vnd",
            "seller_basis_vnd",
            "customer_payable_vnd"
        ]

        for col in money_columns:
            df[col] = pd.to_numeric(df[col]).astype("Int64")

        return df

    finally:
        conn.close()


# Ham doc du lieu merchant
def load_merchants():
    conn = get_connection()

    try:
        query = """
            SELECT merchant_id, trade_name,
                   business_type, industry_name
            FROM merchants
        """

        return pd.read_sql_query(query, conn)

    finally:
        conn.close()


# Kiem tra chuong trinh
if __name__ == "__main__":
    orders = load_orders()
    merchants = load_merchants()

    print("Total orders:", len(orders))
    print("Total merchants:", len(merchants))

    print("\nFirst 5 orders:")
    print(orders.head())

    print("\nData types:")
    print(orders.dtypes)
