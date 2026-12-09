import pandas as pd

from core.forecast import (
    forecast_order,
    is_overdue
)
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

def match_cod_shipments(order, cod_shipments):

    related = cod_shipments[
        (cod_shipments["order_id"] == order["order_id"])
        & (
            cod_shipments["merchant_id"]
            == order["merchant_id"]
        )
    ].copy()

    return related

def reconcile_cod(
    order_id,
    orders,
    payments,
    contracts,
    cod_shipments
):

    # 1. Tim don hang
    order = orders[
        orders["order_id"] == order_id
    ].iloc[0]

    # 2. Tim ban ghi van chuyen
    shipments = match_cod_shipments(
        order, cod_shipments
    )

    if shipments.empty:
        return None

    # 3. Lay ket qua Forecast
    forecast = forecast_order(
        order_id,
        orders,
        payments,
        contracts
    )

    expected_net = forecast["expected_net_vnd"]
    payout_date = forecast["expected_payout_date"]

    # 4. Tong tien COD va phi van chuyen
    cod_amount = int(
        shipments["cod_amount_vnd"].sum()
    )

    carrier_fee = int(
        shipments["carrier_fee_vnd"].sum()
    )

    carrier_net = cod_amount - carrier_fee

    # 5. Loc cac ban ghi chua chuyen tien
    pending = shipments[
        shipments["remittance_status"] == "pending"
    ]

    pending_net = int(
        pending["cod_amount_vnd"].sum()
        - pending["carrier_fee_vnd"].sum()
    )

    # 6. Kiem tra thoi han
    overdue = is_overdue(payout_date)

    # 7. Phan loai so bo
    if expected_net is None:
        cod_status = "REQUIRES_REVIEW"

    elif pending.empty:
        cod_status = "CARRIER_REPORTED_REMITTED"

    elif overdue:
        cod_status = "COD_OVERDUE"

    else:
        cod_status = "IN_TRANSIT"

    # 8. Tra ve ket qua
    return {
        "order_id": order_id,
        "merchant_id": order["merchant_id"],
        "shipment_ids": (
            shipments["shipment_id"].tolist()
        ),
        "carriers": (
            shipments["carrier"].unique().tolist()
        ),
        "cod_amount_vnd": cod_amount,
        "carrier_fee_vnd": carrier_fee,
        "carrier_net_vnd": carrier_net,
        "expected_net_vnd": expected_net,
        "expected_payout_date": payout_date,
        "grace_deadline": forecast["grace_deadline"],
        "pending_net_vnd": pending_net,
        "is_overdue": overdue,
        "cod_status": cod_status
    }

def match_settlement_lines(
    order,
    payments,
    settlement_lines
):

    # 1. Tim giao dich cua don hang
    related_payments = match_payments(
        order, payments
    )

    # 2. Lay ma giao dich cua cong thanh toan
    txn_ids = (
        related_payments["provider_txn_id"]
        .dropna()
        .astype(str)
        .str.strip()
        .tolist()
    )

    txn_ids = [
        txn for txn in txn_ids
        if txn != ""
    ]

    # 3. Chuan hoa ma tham chieu don hang
    order_ref = str(
        order["channel_order_ref"]
    ).strip()

    # 4. Loc settlement cua dung merchant
    merchant_lines = settlement_lines[
        settlement_lines["merchant_id"]
        == order["merchant_id"]
    ]

    # 5. Lien ket theo ma giao dich
    match_txn = (
        merchant_lines["provider_txn_id"]
        .str.strip()
        .isin(txn_ids)
    )

    # 6. Lien ket theo ma don hang
    match_ref = (
        merchant_lines["channel_order_ref"]
        .str.strip()
        == order_ref
    ) & (order_ref != "")

    # 7. Tim tat ca dong lien quan
    related_lines = merchant_lines[
        match_txn | match_ref
    ].copy()

    return related_lines

def reconcile_settlement(
    order,
    payments,
    settlements,
    settlement_lines
):

    # 1. Tim cac dong quyet toan cua don hang
    related = match_settlement_lines(
        order,
        payments,
        settlement_lines
    )

    # 2. Tong hop so tien theo line_type
    amounts = (
        related.groupby("line_type")["amount_vnd"]
        .sum()
        .to_dict()
    )

    # 3. Lay cac ma settlement lien quan
    settlement_ids = (
        related["settlement_id"]
        .dropna()
        .unique()
        .tolist()
    )

    # 4. Tim cac dot quyet toan
    batches = settlements[
        (
            settlements["merchant_id"]
            == order["merchant_id"]
        )
        & (
            settlements["settlement_id"]
            .isin(settlement_ids)
        )
    ]

    # 5. Tinh tong net cua rieng don hang
    settlement_net = (
        int(related["amount_vnd"].sum())
        if not related.empty
        else None
    )

    # 6. Tra ve ket qua
    return {
        "order_id": order["order_id"],
        "merchant_id": order["merchant_id"],

        "sale_vnd": int(
            amounts.get("sale", 0)
        ),

        "platform_subsidy_vnd": int(
            amounts.get("platform_subsidy", 0)
        ),

        "payment_fee_vnd": int(
            -amounts.get("payment_fee", 0)
        ),

        "commission_vnd": int(
            -amounts.get("commission", 0)
        ),

        "withholding_vnd": int(
            -amounts.get("withholding", 0)
        ),

        "shipping_fee_vnd": int(
            -amounts.get("shipping_fee", 0)
        ),

        "refund_vnd": int(
            -amounts.get("refund", 0)
        ),

        "penalty_vnd": int(
            -amounts.get("penalty", 0)
        ),

        "adjustment_vnd": int(
            amounts.get("adjustment", 0)
        ),

        "settlement_net_vnd": settlement_net,

        "settlement_line_count": len(related),
        "settlement_ids": settlement_ids,
        "settlement_count": len(batches),

        "settlement_line_ids": (
            related["line_id"].tolist()
        ),

        "bank_references": (
            batches["bank_reference"]
            .dropna()
            .unique()
            .tolist()
        ),

        "has_settlement": not related.empty
    }
