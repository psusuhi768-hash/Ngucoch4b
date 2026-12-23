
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
                   channel_order_ref, order_time,
                   fulfillment_status, delivered_at,
                   cancelled_at,
                   gmv_vnd,
                   discount_merchant_vnd,
                   discount_platform_vnd,
                   shipping_customer_vnd,
                   shipping_merchant_vnd,
                   seller_basis_vnd,
                   customer_payable_vnd
            FROM sales_orders
        """

        df = pd.read_sql_query(query, conn)

        money_columns = [
            "gmv_vnd",
            "discount_merchant_vnd",
            "discount_platform_vnd",
            "shipping_customer_vnd",
            "shipping_merchant_vnd",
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


# Ham doc hop dong
def load_contracts():
    conn = get_connection()

    try:
        query = """
            SELECT contract_id, merchant_id,
                   rail_code, provider_code, method_code,
                   effective_from, effective_to,
                   percent_bps, fixed_fee_vnd,
                   commission_bps, payment_fee_bps,
                   withholding_bps, sla_business_days,
                   cutoff_hour
            FROM merchant_provider_contracts
        """

        df = pd.read_sql_query(query, conn)

        numeric_columns = [
            "percent_bps",
            "fixed_fee_vnd",
            "commission_bps",
            "payment_fee_bps",
            "withholding_bps",
            "sla_business_days",
            "cutoff_hour"
        ]

        for col in numeric_columns:
            df[col] = pd.to_numeric(df[col]).astype("Int64")

        return df

    finally:
        conn.close()

# Ham doc giao dich thanh toan
def load_payments():
    conn = get_connection()

    try:
        query = """
            SELECT payment_id, merchant_id, order_id,
                   channel_code, provider_code, method_code,
                   provider_txn_id, provider_order_ref,
                   initiated_at, completed_at, status,
                   amount_vnd, fee_vnd, net_vnd
            FROM payments
        """

        df = pd.read_sql_query(query, conn)

        numeric_columns = [
            "amount_vnd",
            "fee_vnd",
            "net_vnd"
        ]

        for col in numeric_columns:
            df[col] = pd.to_numeric(df[col]).astype("Int64")

        return df

    finally:
        conn.close()

# Ham doc du lieu giao hang COD
def load_cod_shipments():
    conn = get_connection()

    try:
        query = """
            SELECT shipment_id, order_id, merchant_id,
                   carrier, picked_at, delivered_at,
                   cod_amount_vnd, carrier_fee_vnd,
                   expected_remit_date, remittance_status,
                   remitted_at
            FROM cod_shipments
        """

        df = pd.read_sql_query(query, conn)

        numeric_columns = [
            "cod_amount_vnd",
            "carrier_fee_vnd"
        ]

        for col in numeric_columns:
            df[col] = pd.to_numeric(df[col]).astype("Int64")

        return df

    finally:
        conn.close()

# Kiem tra chuong trinh

def load_refunds():

    conn = get_connection()

    try:
        query = """
            SELECT
                refund_id,
                payment_id,
                order_id,
                merchant_id,
                provider_refund_id,
                requested_at,
                completed_at,
                status,
                amount_vnd,
                reason_code,
                reason_text
            FROM refunds
        """

        df = pd.read_sql_query(query, conn)

        df["amount_vnd"] = pd.to_numeric(
            df["amount_vnd"]
        ).astype("Int64")

        return df

    finally:
        conn.close()

def load_settlements():

    conn = get_connection()

    try:
        query = """
            SELECT
                settlement_id,
                merchant_id,
                provider_code,
                settlement_date,
                status,
                gross_credit_vnd,
                gross_debit_vnd,
                net_vnd,
                bank_reference,
                bank_account_no,
                paid_out_at
            FROM settlements
        """

        df = pd.read_sql_query(query, conn)

        money_columns = [
            "gross_credit_vnd",
            "gross_debit_vnd",
            "net_vnd"
        ]

        for col in money_columns:
            df[col] = pd.to_numeric(
                df[col]
            ).astype("Int64")

        return df

    finally:
        conn.close()

def load_settlement_lines():

    conn = get_connection()

    try:
        query = """
            SELECT
                line_id,
                settlement_id,
                merchant_id,
                provider_code,
                channel_order_ref,
                provider_txn_id,
                line_type,
                amount_vnd,
                description
            FROM settlement_lines
        """

        df = pd.read_sql_query(query, conn)

        df["amount_vnd"] = pd.to_numeric(
            df["amount_vnd"]
        ).astype("Int64")

        return df

    finally:
        conn.close()

def load_bank_statement():

    conn = get_connection()

    try:
        query = """
            SELECT
                statement_line_id,
                merchant_id,
                bank_name,
                account_no,
                booking_date,
                value_date,
                amount_vnd,
                balance_after_vnd,
                counterparty,
                description,
                bank_ref,
                end_to_end_id
            FROM bank_statement
        """

        df = pd.read_sql_query(query, conn)

        money_columns = [
            "amount_vnd",
            "balance_after_vnd"
        ]

        for col in money_columns:
            df[col] = pd.to_numeric(
                df[col]
            ).astype("Int64")

        return df

    finally:
        conn.close()

if __name__ == "__main__":
    orders = load_orders()
    merchants = load_merchants()

    print("Total orders:", len(orders))
    print("Total merchants:", len(merchants))

    print("\nFirst 5 orders:")
    print(orders.head())

    print("\nData types:")
    print(orders.dtypes)

