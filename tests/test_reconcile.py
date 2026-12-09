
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


orders = load_orders()
payments = load_payments()
refunds = load_refunds()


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
