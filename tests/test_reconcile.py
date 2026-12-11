import pandas as pd

from core.reconcile import (
    classify_bank_entries,
    find_transfer_candidates,
    reconcile_direct_transfers
)
import pytest

from core.data_loader import (
    load_orders,
    load_payments,
    load_refunds
)

from core.reconcile import (
    reconcile_payment,
    reconcile_refund
)
from core.data_loader import (
    load_contracts,
    load_cod_shipments
)

from core.reconcile import reconcile_cod
from core.data_loader import (
    load_settlements,
    load_settlement_lines
)

from core.reconcile import reconcile_settlement
from core.data_loader import load_bank_statement

from core.reconcile import (
    reconcile_bank_batch,
    reconcile_all_bank_batches,
    reconcile_bank_order,
    check_settlement_batch
)
orders = load_orders()
payments = load_payments()
refunds = load_refunds()
contracts = load_contracts()
cod_shipments = load_cod_shipments()
settlements = load_settlements()
settlement_lines = load_settlement_lines()
bank_statement = load_bank_statement()
classified_bank = classify_bank_entries(
    bank_statement,
    settlements
)
def get_order(order_id):

    return orders[
        orders["order_id"] == order_id
    ].iloc[0]


# TEST 1: Thu tien trung
def test_duplicate_capture():

    order = get_order("ORD-00373")

    result = reconcile_payment(
        order, payments
    )

    assert result["capture_count"] == 2
    assert result["customer_payable_vnd"] == 931000
    assert result["captured_amount_vnd"] == 1862000
    assert result["capture_difference_vnd"] == 931000


# TEST 2: Thu tien trung chua hoan
def test_duplicate_capture_not_refunded():

    order = get_order("ORD-00373")

    result = reconcile_refund(
        order, payments, refunds
    )

    assert result["refunded_amount_vnd"] == 0
    assert result["customer_money_due_vnd"] == 931000


# TEST 3: Tra hang va da hoan du
def test_full_refund():

    order = get_order("ORD-00018")

    result = reconcile_refund(
        order, payments, refunds
    )

    assert result["captured_amount_vnd"] == 236000
    assert result["refunded_amount_vnd"] == 236000
    assert result["net_collected_vnd"] == 0
    assert result["customer_money_due_vnd"] == 0


# TEST 4: Hoan tien qua muc
def test_excess_refund():

    order = get_order("ORD-01090")

    result = reconcile_refund(
        order, payments, refunds
    )

    assert result["captured_amount_vnd"] == 232000
    assert result["refunded_amount_vnd"] == 332000
    assert result["net_collected_vnd"] == -100000
    assert result["customer_balance_difference_vnd"] == -100000
    assert result["customer_money_due_vnd"] == 0

# TEST 5: COD qua han
def test_cod_overdue():

    result = reconcile_cod(
        "ORD-00047",
        orders,
        payments,
        contracts,
        cod_shipments
    )

    assert result["cod_amount_vnd"] == 436000
    assert result["carrier_fee_vnd"] == 17540
    assert result["expected_net_vnd"] == 418460
    assert result["pending_net_vnd"] == 418460
    assert result["expected_payout_date"] == "2026-09-14"
    assert result["grace_deadline"] == "2026-09-15"
    assert result["is_overdue"] is True
    assert result["cod_status"] == "COD_OVERDUE"


# TEST 6: COD van trong han
def test_cod_in_transit():

    result = reconcile_cod(
        "ORD-02186",
        orders,
        payments,
        contracts,
        cod_shipments
    )

    assert result["expected_net_vnd"] == 120990
    assert result["pending_net_vnd"] == 120990
    assert result["expected_payout_date"] == "2026-12-02"
    assert result["grace_deadline"] == "2026-12-03"
    assert result["is_overdue"] is False
    assert result["cod_status"] == "IN_TRANSIT"


# TEST 7: Hang bao da chuyen tien
def test_cod_remitted():

    result = reconcile_cod(
        "ORD-00011",
        orders,
        payments,
        contracts,
        cod_shipments
    )

    assert result["carrier_net_vnd"] == 127885
    assert result["pending_net_vnd"] == 0
    assert result["cod_status"] == (
        "CARRIER_REPORTED_REMITTED"
    )


# TEST 8: Don hang khong phai COD
def test_non_cod_order():

    result = reconcile_cod(
        "ORD-00373",
        orders,
        payments,
        contracts,
        cod_shipments
    )

    assert result is None

# TEST 9: COD da quyet toan
def test_cod_settlement():

    result = reconcile_settlement(
        get_order("ORD-00011"),
        payments,
        settlements,
        settlement_lines
    )

    assert result["sale_vnd"] == 141000
    assert result["payment_fee_vnd"] == 13115
    assert result["settlement_net_vnd"] == 127885
    assert result["settlement_line_count"] == 2
    assert result["settlement_count"] == 1
    assert result["has_settlement"] is True


# TEST 10: Thu tien trung
def test_duplicate_capture_settlement():

    result = reconcile_settlement(
        get_order("ORD-00373"),
        payments,
        settlements,
        settlement_lines
    )

    assert result["sale_vnd"] == 1862000
    assert result["payment_fee_vnd"] == 16386
    assert result["settlement_net_vnd"] == 1845614
    assert result["settlement_line_count"] == 4
    assert result["settlement_count"] == 1
    assert result["settlement_ids"] == ["STL-00203"]


# TEST 11: COD chua co quyet toan
def test_missing_settlement():

    result = reconcile_settlement(
        get_order("ORD-00047"),
        payments,
        settlements,
        settlement_lines
    )

    assert result["settlement_net_vnd"] is None
    assert result["settlement_line_count"] == 0
    assert result["settlement_count"] == 0
    assert result["has_settlement"] is False


# TEST 12: Hoan tien qua nhieu batch
def test_refund_across_settlements():

    result = reconcile_settlement(
        get_order("ORD-00018"),
        payments,
        settlements,
        settlement_lines
    )

    assert result["sale_vnd"] == 236000
    assert result["refund_vnd"] == 236000
    assert result["settlement_net_vnd"] == 0
    assert result["settlement_line_count"] == 2
    assert result["settlement_count"] == 2
    assert result["has_settlement"] is True

# TEST 13: Settlement khop ngan hang
def test_bank_batch_matched():

    settlement = settlements[
        settlements["settlement_id"] == "STL-00168"
    ].iloc[0]

    result = reconcile_bank_batch(
        settlement,
        bank_statement
    )

    assert result["bank_amount_vnd"] == 127885
    assert result["bank_difference_vnd"] == 0
    assert result["bank_status"] == "BANK_AMOUNT_MATCHED"
    assert result["bank_entry_count"] == 1


# TEST 14: Doi soat toan bo settlement
def test_all_bank_batches():

    result = reconcile_all_bank_batches(
        settlements,
        bank_statement
    )

    assert len(result) == 1695

    assert (
        result["bank_status"] == "BANK_AMOUNT_MATCHED"
    ).all()


# TEST 15-18: Doi soat ngan hang cap don hang
@pytest.mark.parametrize(
    "order_id,expected_net,expected_status",
    [
        (
            "ORD-00011",
            127885,
            "BANK_CONFIRMED_VIA_BATCH"
        ),
        (
            "ORD-00373",
            1845614,
            "BANK_CONFIRMED_VIA_BATCH"
        ),
        (
            "ORD-00047",
            None,
            "NO_SETTLEMENT"
        ),
        (
            "ORD-00018",
            0,
            "BANK_CONFIRMED_VIA_BATCH"
        )
    ]
)
def test_bank_order(
    order_id,
    expected_net,
    expected_status
):

    result = reconcile_bank_order(
        get_order(order_id),
        payments,
        settlements,
        settlement_lines,
        bank_statement
    )

    assert result["bank_confirmed_net_vnd"] == expected_net
    assert result["bank_order_status"] == expected_status


# TEST 19: Ngan hang chuyen thieu tien
def test_bank_amount_short():

    settlement = settlements[
        settlements["settlement_id"] == "STL-00168"
    ].iloc[0]

    modified_bank = bank_statement.copy()

    mask = (
        modified_bank["statement_line_id"]
        == "BNK-001673"
    )

    modified_bank.loc[mask, "amount_vnd"] -= 10000

    result = reconcile_bank_batch(
        settlement,
        modified_bank
    )

    assert result["bank_amount_vnd"] == 117885
    assert result["bank_difference_vnd"] == -10000
    assert result["bank_status"] == "BANK_AMOUNT_SHORT"


# TEST 20: Khong tim thay giao dich ngan hang
def test_missing_bank_entry():

    settlement = settlements[
        settlements["settlement_id"] == "STL-00168"
    ].iloc[0]

    modified_bank = bank_statement[
        bank_statement["statement_line_id"]
        != "BNK-001673"
    ].copy()

    result = reconcile_bank_batch(
        settlement,
        modified_bank
    )

    assert result["bank_amount_vnd"] is None
    assert result["bank_status"] == "BANK_ENTRY_NOT_FOUND"


# TEST 21: Tong chi tiet batch bi sai
def test_batch_lines_mismatch():

    settlement = settlements[
        settlements["settlement_id"] == "STL-00168"
    ].iloc[0]

    modified_lines = settlement_lines.copy()

    mask = (
        modified_lines["line_id"]
        == "STL-00168-001"
    )

    modified_lines.loc[mask, "amount_vnd"] -= 10000

    result = check_settlement_batch(
        settlement,
        modified_lines
    )

    assert result["difference_vnd"] == -10000
    assert not result["is_matched"]

# Kiem tra tien thuc nhan cua demo case 4
def test_bank_ord_01255():

    result = reconcile_bank_order(
        get_order("ORD-01255"),
        payments,
        settlements,
        settlement_lines,
        bank_statement
    )

    assert result["payment_fee_vnd"] == 11025

    assert result["settlement_net_vnd"] == 723975

    assert result["bank_confirmed_net_vnd"] == 723975

    assert result["bank_order_status"] == (
        "BANK_CONFIRMED_VIA_BATCH"
    )

    assert result["settlement_ids"] == [
        "STL-00934"
    ]

    assert result["bank_statement_line_ids"] == [
        "BNK-000530"
    ]

# Kiem tra phan loai giao dich ngan hang
def test_bank_classification():

    counts = classified_bank[
        "bank_category"
    ].value_counts().to_dict()

    assert counts == {
        "SETTLEMENT_PAYOUT": 1695,
        "BANK_INTEREST": 160,
        "BANK_FEE": 120,
        "CHARGEBACK": 15,
        "OWNER_CAPITAL": 4,
        "UNCLASSIFIED": 25
    }


# Kiem tra dong tien khong phai doanh thu
def test_non_sales_amounts():

    amounts = classified_bank.groupby(
        "bank_category"
    )["amount_vnd"].sum()

    assert amounts["OWNER_CAPITAL"] == 320000000
    assert amounts["BANK_INTEREST"] == 12750000
    assert amounts["BANK_FEE"] == -2673000
    assert amounts["CHARGEBACK"] == -4715000

# Kiem tra ung vien cua mot payment
def test_transfer_candidate():

    payment = payments[
        payments["payment_id"] == "PAY-000183"
    ].iloc[0]

    result = find_transfer_candidates(
        payment,
        classified_bank
    )

    assert len(result) == 1

    assert result.iloc[0][
        "statement_line_id"
    ] == "BNK-001779"

    assert result.iloc[0]["amount_vnd"] == 734000

    assert result.iloc[0]["days_difference"] == 0


# Kiem tra toan bo 25 giao dich
def test_all_direct_transfers():

    result = reconcile_direct_transfers(
        payments,
        classified_bank
    )

    assert len(result) == 25

    assert (
        result["transfer_status"]
        == "UNIQUE_CANDIDATE"
    ).all()

    assert result[
        "suggested_amount_vnd"
    ].sum() == 9597000

    assert result[
        "suggested_bank_id"
    ].is_unique

    assert result["requires_review"].all()

def test_transfer_missing_candidate():

    payment = payments[
        payments["payment_id"] == "PAY-000183"
    ].copy()

    modified_bank = classified_bank[
        classified_bank["statement_line_id"]
        != "BNK-001779"
    ].copy()

    result = reconcile_direct_transfers(
        payment,
        modified_bank
    ).iloc[0]

    assert result["candidate_count"] == 0

    assert result["transfer_status"] == (
        "NO_BANK_CANDIDATE"
    )

    assert pd.isna(
        result["suggested_bank_id"]
    )

def test_transfer_multiple_candidates():

    payment = payments[
        payments["payment_id"] == "PAY-000183"
    ].copy()

    duplicate = classified_bank[
        classified_bank["statement_line_id"]
        == "BNK-001779"
    ].copy()

    duplicate["statement_line_id"] = "BNK-TEST-001"

    modified_bank = pd.concat(
        [classified_bank, duplicate],
        ignore_index=True
    )

    result = reconcile_direct_transfers(
        payment,
        modified_bank
    ).iloc[0]

    assert result["candidate_count"] == 2

    assert result["transfer_status"] == (
        "AMBIGUOUS_MATCH"
    )

    assert pd.isna(
        result["suggested_bank_id"]
    )

def test_transfer_shared_bank_candidate():

    original = payments[
        payments["payment_id"] == "PAY-000183"
    ].copy()

    duplicate = original.copy()

    duplicate["payment_id"] = "PAY-TEST-001"
    duplicate["order_id"] = "ORD-TEST-001"

    modified_payments = pd.concat(
        [original, duplicate],
        ignore_index=True
    )

    result = reconcile_direct_transfers(
        modified_payments,
        classified_bank
    )

    assert len(result) == 2

    assert (
        result["transfer_status"]
        == "AMBIGUOUS_MATCH"
    ).all()

    assert result[
        "suggested_bank_id"
    ].isna().all()

def test_transfer_merchant_isolation():

    payment = payments[
        payments["payment_id"] == "PAY-000183"
    ].iloc[0].copy()

    bank = classified_bank[
        classified_bank["statement_line_id"]
        == "BNK-001779"
    ].copy()

    # Co tinh doi merchant
    bank["merchant_id"] = "MCH-TEST"

    result = find_transfer_candidates(
        payment,
        bank
    )

    assert result.empty
# ========================================
# CHARGEBACK RECONCILIATION TESTS
# ========================================

import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from core.reconcile import reconcile_chargebacks


@pytest.fixture
def chargeback_data():

    path = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "ai-merchant-revenue-assurance"
        / "data"
        / "revenue_assurance.sqlite"
    )

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        bank = pd.read_sql_query(
            "SELECT * FROM bank_statement",
            conn
        )

        orders = pd.read_sql_query(
            "SELECT * FROM sales_orders",
            conn
        )

        payments = pd.read_sql_query(
            "SELECT * FROM payments",
            conn
        )

        return bank, orders, payments

    finally:
        conn.close()


def test_chargeback_count(chargeback_data):

    result = reconcile_chargebacks(*chargeback_data)

    assert len(result) == 15


def test_chargeback_total_amount(chargeback_data):

    result = reconcile_chargebacks(*chargeback_data)

    assert result["chargeback_amount_vnd"].sum() == 4715000


def test_chargeback_all_orders_matched(chargeback_data):

    result = reconcile_chargebacks(*chargeback_data)

    assert (result["match_status"] == "MATCHED").all()


def test_chargeback_specific_order(chargeback_data):

    result = reconcile_chargebacks(*chargeback_data)

    row = result[
        result["statement_line_id"] == "BNK-000047"
    ].iloc[0]

    assert row["order_id"] == "ORD-01219"
    assert row["payment_id"] == "PAY-001219"
    assert row["chargeback_amount_vnd"] == 339000
    assert row["capture_amount_vnd"] == 239000


def test_chargeback_unique_bank_records(chargeback_data):

    result = reconcile_chargebacks(*chargeback_data)

    assert result["statement_line_id"].is_unique


def test_chargeback_cross_merchant_blocked(chargeback_data):

    bank, orders, payments = chargeback_data

    bank = bank[
        bank["statement_line_id"] == "BNK-000047"
    ].copy()

    bank["merchant_id"] = "MCH-011"

    result = reconcile_chargebacks(
        bank, orders, payments
    )

    assert len(result) == 1
    assert result.iloc[0]["match_status"] == "UNMATCHED"
    assert pd.isna(result.iloc[0]["order_id"])


def test_chargeback_future_transaction_excluded(
    chargeback_data
):

    bank, orders, payments = chargeback_data

    bank = bank[
        bank["statement_line_id"] == "BNK-000047"
    ].copy()

    bank["booking_date"] = "2026-12-03"

    result = reconcile_chargebacks(
        bank, orders, payments
    )

    assert result.empty


def test_chargeback_missing_reference(chargeback_data):

    bank, orders, payments = chargeback_data

    bank = bank[
        bank["statement_line_id"] == "BNK-000047"
    ].copy()

    bank["description"] = "CHARGEBACK"

    result = reconcile_chargebacks(
        bank, orders, payments
    )

    assert len(result) == 1
    assert result.iloc[0]["match_status"] == "UNMATCHED"


def test_chargeback_ambiguous_order(chargeback_data):

    bank, orders, payments = chargeback_data

    bank = bank[
        bank["statement_line_id"] == "BNK-000047"
    ].copy()

    duplicate = orders[
        orders["order_id"] == "ORD-01219"
    ].copy()

    duplicate["order_id"] = "ORD-DUPLICATE"

    orders = pd.concat(
        [orders, duplicate],
        ignore_index=True
    )

    result = reconcile_chargebacks(
        bank, orders, payments
    )

    assert result.iloc[0]["match_status"] == "AMBIGUOUS_ORDER"


def test_chargeback_positive_amount_excluded(
    chargeback_data
):

    bank, orders, payments = chargeback_data

    bank = bank[
        bank["statement_line_id"] == "BNK-000047"
    ].copy()

    bank["amount_vnd"] = 339000

    result = reconcile_chargebacks(
        bank, orders, payments
    )

    assert result.empty
    # ========================================
# ACCOUNTING RECONCILIATION TESTS
# ========================================

from core.reconcile import reconcile_accounting


@pytest.fixture(scope="module")
def accounting_data():

    path = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "ai-merchant-revenue-assurance"
        / "data"
        / "revenue_assurance.sqlite"
    )

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        tables = [
            "sales_orders",
            "ar_subledger",
            "gl_journal",
            "settlement_lines",
            "settlements",
        ]

        return tuple(
            pd.read_sql_query(
                f"SELECT * FROM {table}",
                conn
            )
            for table in tables
        )

    finally:
        conn.close()


@pytest.fixture(scope="module")
def accounting_results(accounting_data):

    return reconcile_accounting(*accounting_data)


def test_accounting_demo_fee_difference(
    accounting_results
):

    row = accounting_results[
        accounting_results["order_id"] == "ORD-01255"
    ].iloc[0]

    fee = row["fee_differences"]["payment_fee"]

    assert row["merchant_id"] == "MCH-011"

    assert fee["actual_vnd"] == 11025

    assert fee["booked_vnd"] == 8085

    assert fee["difference_vnd"] == 2940

    assert row["total_difference_vnd"] == 2940

    assert bool(row["has_accounting_difference"])

    assert row["accounting_status"] == "DISCREPANCY"


def test_accounting_demo_journal_evidence(
    accounting_results
):

    row = accounting_results[
        accounting_results["order_id"] == "ORD-01255"
    ].iloc[0]

    assert "JNL-01255" in row["journal_ids"]

    assert len(row["settlement_line_ids"]) > 0


def test_accounting_unique_order_results(
    accounting_results
):

    assert not accounting_results.duplicated(
        subset=["merchant_id", "order_id"]
    ).any()


def test_accounting_matched_orders_exist(
    accounting_results
):

    matched = accounting_results[
        accounting_results["accounting_status"]
        == "MATCHED"
    ]

    assert not matched.empty

    assert (
        matched["total_difference_vnd"] == 0
    ).all()


def test_accounting_missing_books(
    accounting_data
):

    orders, books, journal, lines, settlements = (
        accounting_data
    )

    books = books[
        books["order_id"] != "ORD-01255"
    ]

    result = reconcile_accounting(
        orders,
        books,
        journal,
        lines,
        settlements
    )

    row = result[
        result["order_id"] == "ORD-01255"
    ].iloc[0]

    assert row["accounting_status"] == "INSUFFICIENT_DATA"

    assert pd.isna(row["total_difference_vnd"])


def test_accounting_cross_merchant_blocked(
    accounting_data
):

    orders, books, journal, lines, settlements = (
        accounting_data
    )

    books = books.copy()

    books.loc[
        books["order_id"] == "ORD-01255",
        "merchant_id"
    ] = "MCH-018"

    result = reconcile_accounting(
        orders,
        books,
        journal,
        lines,
        settlements
    )

    row = result[
        result["order_id"] == "ORD-01255"
    ].iloc[0]

    assert row["merchant_id"] == "MCH-011"

    assert row["accounting_status"] == "INSUFFICIENT_DATA"


def test_accounting_future_cutoff(
    accounting_data
):

    result = reconcile_accounting(
        *accounting_data,
        as_of="2026-08-31"
    )

    assert result.empty


def test_accounting_offsetting_differences(
    accounting_data
):

    orders, books, journal, lines, settlements = (
        accounting_data
    )

    books = books.copy()

    books["commission_booked_vnd"] = pd.to_numeric(
        books["commission_booked_vnd"],
        errors="coerce"
    )

    books.loc[
        books["order_id"] == "ORD-01255",
        "commission_booked_vnd"
    ] = 2940

    result = reconcile_accounting(
        orders,
        books,
        journal,
        lines,
        settlements
    )

    row = result[
        result["order_id"] == "ORD-01255"
    ].iloc[0]

    assert row["total_difference_vnd"] == 0

    assert bool(row["has_accounting_difference"])

    assert row["accounting_status"] == "DISCREPANCY"
    # ========================================
# CASH DRAWER RECONCILIATION TESTS
# ========================================

from core.reconcile import reconcile_cash_drawer


@pytest.fixture(scope="module")
def cash_drawer_data():

    path = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "ai-merchant-revenue-assurance"
        / "data"
        / "revenue_assurance.sqlite"
    )

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )

    try:

        tables = [
            "sales_orders",
            "payments",
            "cash_drawer_daily"
        ]

        return tuple(
            pd.read_sql_query(
                f"SELECT * FROM {table}",
                conn
            )
            for table in tables
        )

    finally:
        conn.close()


@pytest.fixture(scope="module")
def cash_drawer_results(cash_drawer_data):

    return reconcile_cash_drawer(
        *cash_drawer_data
    )


def test_cash_drawer_shortage_count(
    cash_drawer_results
):

    shortages = cash_drawer_results[
        cash_drawer_results["cash_status"]
        == "CASH_DRAWER_SHORT"
    ]

    assert len(shortages) == 15


def test_cash_drawer_total_shortage(
    cash_drawer_results
):

    shortages = cash_drawer_results[
        cash_drawer_results["cash_status"]
        == "CASH_DRAWER_SHORT"
    ]

    assert shortages["shortage_vnd"].sum() == 1022000


def test_cash_drawer_specific_merchant(
    cash_drawer_results
):

    row = cash_drawer_results[
        (cash_drawer_results["merchant_id"] == "MCH-001")
        & (
            cash_drawer_results["business_date"]
            == "2026-10-19"
        )
    ].iloc[0]

    assert row["expected_cash_vnd"] == 52000

    assert row["counted_cash_vnd"] == 42000

    assert row["variance_vnd"] == -10000

    assert row["shortage_vnd"] == 10000

    assert row["cash_status"] == "CASH_DRAWER_SHORT"


def test_cash_drawer_allocation_exists(
    cash_drawer_results
):

    shortages = cash_drawer_results[
        cash_drawer_results["cash_status"]
        == "CASH_DRAWER_SHORT"
    ]

    assert shortages[
        "allocated_order_id"
    ].notna().all()


def test_cash_drawer_unique_daily_result(
    cash_drawer_results
):

    assert not cash_drawer_results.duplicated(
        subset=[
            "merchant_id",
            "business_date"
        ]
    ).any()


def test_cash_drawer_no_third_party_claim(
    cash_drawer_results
):

    assert not cash_drawer_results[
        "claim_allowed"
    ].any()


def test_cash_drawer_matched_records(
    cash_drawer_results
):

    matched = cash_drawer_results[
        cash_drawer_results["cash_status"]
        == "MATCHED"
    ]

    assert not matched.empty

    assert (
        matched["shortage_vnd"] == 0
    ).all()


def test_cash_drawer_future_cutoff(
    cash_drawer_data
):

    result = reconcile_cash_drawer(
        *cash_drawer_data,
        as_of="2026-08-31"
    )

    assert result.empty


def test_cash_drawer_missing_record(
    cash_drawer_data
):

    orders, payments, drawers = cash_drawer_data

    drawers = drawers[
        ~(
            (drawers["merchant_id"] == "MCH-001")
            & (
                drawers["business_date"]
                == "2026-10-19"
            )
        )
    ]

    result = reconcile_cash_drawer(
        orders,
        payments,
        drawers
    )

    row = result[
        (result["merchant_id"] == "MCH-001")
        & (result["business_date"] == "2026-10-19")
    ].iloc[0]

    assert row["cash_status"] == "INSUFFICIENT_DATA"

    assert pd.isna(row["shortage_vnd"])


def test_cash_drawer_expected_conflict(
    cash_drawer_data
):

    orders, payments, drawers = cash_drawer_data

    drawers = drawers.copy()

    drawers["expected_cash_vnd"] = pd.to_numeric(
        drawers["expected_cash_vnd"],
        errors="coerce"
    )

    mask = (
        (drawers["merchant_id"] == "MCH-001")
        & (
            drawers["business_date"]
            == "2026-10-19"
        )
    )

    drawers.loc[
        mask,
        "expected_cash_vnd"
    ] = 999999

    result = reconcile_cash_drawer(
        orders,
        payments,
        drawers
    )

    row = result[
        (result["merchant_id"] == "MCH-001")
        & (result["business_date"] == "2026-10-19")
    ].iloc[0]

    assert row["cash_status"] == (
        "CASH_EXPECTATION_CONFLICT"
    )

    assert pd.isna(row["shortage_vnd"])
    # ========================================
# CASH ALLOCATION EDGE CASES
# ========================================

@pytest.fixture
def sample_cash_allocation():

    orders = pd.DataFrame([
        {
            "merchant_id": "MCH-TEST",
            "order_id": "ORD-A",
            "customer_payable_vnd": 100000
        },
        {
            "merchant_id": "MCH-TEST",
            "order_id": "ORD-B",
            "customer_payable_vnd": 200000
        }
    ])

    payments = pd.DataFrame([
        {
            "merchant_id": "MCH-TEST",
            "order_id": "ORD-A",
            "payment_id": "PAY-A",
            "method_code": "CASH",
            "status": "success",
            "completed_at": "2026-12-01T10:00:00+07:00",
            "amount_vnd": 100000
        },
        {
            "merchant_id": "MCH-TEST",
            "order_id": "ORD-B",
            "payment_id": "PAY-B",
            "method_code": "CASH",
            "status": "success",
            "completed_at": "2026-12-01T11:00:00+07:00",
            "amount_vnd": 200000
        }
    ])

    drawers = pd.DataFrame([
        {
            "merchant_id": "MCH-TEST",
            "business_date": "2026-12-01",
            "expected_cash_vnd": 300000,
            "counted_cash_vnd": 250000,
            "variance_vnd": -50000
        }
    ])

    return orders, payments, drawers


def test_cash_drawer_largest_order_allocation(
    sample_cash_allocation
):

    result = reconcile_cash_drawer(
        *sample_cash_allocation
    )

    row = result.iloc[0]

    assert len(result) == 1

    assert row["shortage_vnd"] == 50000

    assert row["allocated_order_id"] == "ORD-B"


def test_cash_drawer_equal_amount_tie_break(
    sample_cash_allocation
):

    orders, payments, drawers = sample_cash_allocation

    orders["customer_payable_vnd"] = 150000

    payments["amount_vnd"] = 150000

    result = reconcile_cash_drawer(
        orders,
        payments,
        drawers
    )

    assert result.iloc[0][
        "allocated_order_id"
    ] == "ORD-B"


def test_cash_drawer_cross_merchant_allocation(
    sample_cash_allocation
):

    orders, payments, drawers = sample_cash_allocation

    orders.loc[
        orders["order_id"] == "ORD-B",
        "merchant_id"
    ] = "OTHER-MERCHANT"

    result = reconcile_cash_drawer(
        orders,
        payments,
        drawers
    )

    row = result.iloc[0]

    assert row["cash_status"] == "INSUFFICIENT_DATA"

    assert pd.isna(row["allocated_order_id"])