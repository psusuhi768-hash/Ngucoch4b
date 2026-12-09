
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
orders = load_orders()
payments = load_payments()
refunds = load_refunds()
contracts = load_contracts()
cod_shipments = load_cod_shipments()
settlements = load_settlements()
settlement_lines = load_settlement_lines()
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
