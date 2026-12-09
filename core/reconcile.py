
# Tim cac giao dich thanh toan cua don hang
def match_payments(order, payments):

    order_ref = str(
        order["channel_order_ref"]
    ).strip()

    related = payments[
        (payments["merchant_id"] == order["merchant_id"])
        & (
            payments["provider_order_ref"].str.strip()
            == order_ref
        )
    ].copy()

    return related

# Doi soat so tien khach hang da thanh toan
def reconcile_payment(order, payments):

    related = match_payments(order, payments)

    # 1. Loc cac giao dich da thu tien
    captured = related[
        (related["status"] == "success")
        | (
            (related["method_code"] == "COD")
            & (
                related["status"]
                == "collected_by_carrier"
            )
        )
    ]

    # 2. So tien khach phai tra
    expected = int(
        order["customer_payable_vnd"]
    )

    # 3. Tong so tien thuc te da thu
    captured_amount = int(
        captured["amount_vnd"].sum()
    )

    # 4. Tinh chenh lech
    difference = captured_amount - expected

    # 5. Tra ve ket qua
    return {
        "order_id": order["order_id"],
        "merchant_id": order["merchant_id"],
        "customer_payable_vnd": expected,
        "captured_amount_vnd": captured_amount,
        "capture_difference_vnd": difference,
        "payment_count": len(related),
        "capture_count": len(captured),
        "captured_payment_ids": (
            captured["payment_id"].tolist()
        )
    }

def match_refunds(order, payments, refunds):

    related_payments = match_payments(
        order, payments
    )

    payment_ids = related_payments[
        "payment_id"
    ].tolist()

    related_refunds = refunds[
        (refunds["merchant_id"] == order["merchant_id"])
        & (refunds["payment_id"].isin(payment_ids))
    ].copy()

    return related_refunds

def reconcile_refund(order, payments, refunds):

    # 1. Lay ket qua doi soat thanh toan
    payment_result = reconcile_payment(
        order, payments
    )

    # 2. Tim cac giao dich hoan tien
    related = match_refunds(
        order, payments, refunds
    )

    # 3. Loc cac khoan da hoan thanh cong
    completed = related[
        related["status"] == "completed"
    ]

    # 4. Tong so tien da thu
    captured = payment_result[
        "captured_amount_vnd"
    ]

    # 5. Tong so tien da hoan
    refunded = int(
        completed["amount_vnd"].sum()
    )

    # 6. So tien con giu sau hoan tien
    net_collected = captured - refunded

    # 7. So tien duoc phep giu
    if order["fulfillment_status"] in (
        "cancelled", "returned"
    ):
        expected_retained = 0
    else:
        expected_retained = int(
            order["customer_payable_vnd"]
        )

    # 8. Tinh chenh lech
    difference = net_collected - expected_retained

    # 9. Tien khach con duoc nhan lai
    customer_money_due = max(0, difference)

    return {
        **payment_result,
        "fulfillment_status": (
            order["fulfillment_status"]
        ),
        "refunded_amount_vnd": refunded,
        "net_collected_vnd": net_collected,
        "expected_retained_vnd": expected_retained,
        "customer_balance_difference_vnd": difference,
        "customer_money_due_vnd": customer_money_due,
        "refund_count": len(completed),
        "completed_refund_ids": (
            completed["refund_id"].tolist()
        )
    }
