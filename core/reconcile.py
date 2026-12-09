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

def match_bank_entries(settlement, bank_statement):

    bank_ref = settlement["bank_reference"]

    # Khong lien ket bang ma bi thieu
    if pd.isna(bank_ref) or not str(bank_ref).strip():
        return bank_statement.iloc[0:0].copy()

    bank_ref = str(bank_ref).strip()

    # Lien ket theo merchant va ma tham chieu
    related = bank_statement[
        (
            bank_statement["merchant_id"]
            == settlement["merchant_id"]
        )
        & (
            bank_statement["end_to_end_id"]
            .str.strip()
            == bank_ref
        )
    ].copy()

    # Kiem tra tai khoan nhan tien
    account = settlement["bank_account_no"]

    if pd.notna(account) and str(account).strip():

        related = related[
            related["account_no"].str.strip()
            == str(account).strip()
        ]

    return related

def reconcile_bank_batch(
    settlement,
    bank_statement
):

    # 1. Tim giao dich ngan hang
    related = match_bank_entries(
        settlement,
        bank_statement
    )

    # 2. So tien theo settlement
    expected = int(settlement["net_vnd"])

    # 3. So tien tim thay trong sao ke
    bank_amount = (
        int(related["amount_vnd"].sum())
        if not related.empty
        else None
    )

    # 4. Tinh chenh lech
    difference = (
        bank_amount - expected
        if bank_amount is not None
        else None
    )

    # 5. Phan loai so bo
    if related.empty:

        bank_status = "BANK_ENTRY_NOT_FOUND"

    elif difference == 0:

        bank_status = "BANK_AMOUNT_MATCHED"

    elif difference < 0:

        bank_status = "BANK_AMOUNT_SHORT"

    else:

        bank_status = "BANK_AMOUNT_EXCESS"

    # 6. Tra ve ket qua
    return {
        "settlement_id": settlement["settlement_id"],
        "merchant_id": settlement["merchant_id"],
        "bank_reference": settlement["bank_reference"],
        "settlement_net_vnd": expected,
        "bank_amount_vnd": bank_amount,
        "bank_difference_vnd": difference,
        "bank_entry_count": len(related),
        "bank_statement_line_ids": (
            related["statement_line_id"].tolist()
        ),
        "bank_status": bank_status
    }

def reconcile_all_bank_batches(
    settlements,
    bank_statement
):

    results = []

    for _, settlement in settlements.iterrows():

        result = reconcile_bank_batch(
            settlement,
            bank_statement
        )

        results.append(result)

    return pd.DataFrame(results)

def check_settlement_batch(
    settlement,
    settlement_lines
):

    related = settlement_lines[
        (
            settlement_lines["settlement_id"]
            == settlement["settlement_id"]
        )
        & (
            settlement_lines["merchant_id"]
            == settlement["merchant_id"]
        )
        & (
            settlement_lines["provider_code"]
            == settlement["provider_code"]
        )
    ]

    expected = int(settlement["net_vnd"])

    lines_net = (
        int(related["amount_vnd"].sum())
        if not related.empty
        else None
    )

    difference = (
        lines_net - expected
        if lines_net is not None
        else None
    )

    return {
        "settlement_id": settlement["settlement_id"],
        "settlement_net_vnd": expected,
        "lines_net_vnd": lines_net,
        "difference_vnd": difference,
        "line_count": len(related),
        "is_matched": (
            difference == 0
            and not related.empty
            and related["line_id"].is_unique
            and related["amount_vnd"].notna().all()
        )
    }

def reconcile_bank_order(
    order,
    payments,
    settlements,
    settlement_lines,
    bank_statement
):

    # 1. Lay ket qua Settlement cua don hang
    result = reconcile_settlement(
        order,
        payments,
        settlements,
        settlement_lines
    )

    # 2. Chua tim thay Settlement
    if not result["has_settlement"]:

        return {
            **result,
            "bank_confirmed_net_vnd": None,
            "bank_order_status": "NO_SETTLEMENT",
            "bank_statement_line_ids": [],
            "batch_results": []
        }

    # 3. Kiem tra tung batch lien quan
    batch_results = []
    bank_line_ids = []
    all_matched = True

    for settlement_id in result["settlement_ids"]:

        matched = settlements[
            (
                settlements["settlement_id"]
                == settlement_id
            )
            & (
                settlements["merchant_id"]
                == order["merchant_id"]
            )
        ]

        if len(matched) != 1:
            all_matched = False
            continue

        settlement = matched.iloc[0]

        # Kiem tra tong cac dong chi tiet
        batch_check = check_settlement_batch(
            settlement,
            settlement_lines
        )

        # Kiem tra tien ngan hang
        bank_check = reconcile_bank_batch(
            settlement,
            bank_statement
        )

        batch_results.append({
            **bank_check,
            "lines_net_vnd": batch_check[
                "lines_net_vnd"
            ],
            "batch_lines_matched": batch_check[
                "is_matched"
            ]
        })

        bank_line_ids.extend(
            bank_check["bank_statement_line_ids"]
        )

        if (
            bank_check["bank_status"]
            != "BANK_AMOUNT_MATCHED"
            or not batch_check["is_matched"]
        ):
            all_matched = False

    # 4. Kiem tra co du batch hay khong
    if not batch_results:
        all_matched = False

    if len(bank_line_ids) != len(set(bank_line_ids)):
        all_matched = False

    # 5. Xac nhan so tien qua Settlement
    confirmed_net = (
        result["settlement_net_vnd"]
        if all_matched
        else None
    )

    # 6. Phan loai
    bank_order_status = (
        "BANK_CONFIRMED_VIA_BATCH"
        if all_matched
        else "REQUIRES_REVIEW"
    )

    return {
        **result,
        "bank_confirmed_net_vnd": confirmed_net,
        "bank_order_status": bank_order_status,
        "bank_statement_line_ids": list(
            dict.fromkeys(bank_line_ids)
        ),
        "batch_results": batch_results
    }

def classify_bank_entries(
    bank_statement,
    settlements
):

    bank = bank_statement.copy()

    # 1. Chuan hoa noi dung giao dich
    description = (
        bank["description"]
        .fillna("")
        .str.strip()
        .str.upper()
    )

    # 2. Mac dinh chua xac dinh
    bank["bank_category"] = "UNCLASSIFIED"

    # 3. Lay cac ma payout theo merchant
    settlement_keys = set()

    for _, row in settlements.iterrows():

        ref = row["bank_reference"]

        if pd.notna(ref) and str(ref).strip():

            settlement_keys.add((
                row["merchant_id"],
                str(ref).strip()
            ))

    # 4. Xac dinh giao dich payout
    payout_mask = bank.apply(
        lambda row: (
            row["merchant_id"],
            str(row["end_to_end_id"]).strip()
        ) in settlement_keys,
        axis=1
    )

    bank.loc[
        payout_mask,
        "bank_category"
    ] = "SETTLEMENT_PAYOUT"

    # 5. Phan loai cac dong ngoai payout
    outside = ~payout_mask

    bank.loc[
        outside
        & (description == "TRA LAI TIEN GUI"),
        "bank_category"
    ] = "BANK_INTEREST"

    bank.loc[
        outside
        & (description == "PHI DICH VU TAI KHOAN"),
        "bank_category"
    ] = "BANK_FEE"

    bank.loc[
        outside
        & (description == "BO SUNG VON LUU DONG"),
        "bank_category"
    ] = "OWNER_CAPITAL"

    bank.loc[
        outside
        & description.str.startswith("CHARGEBACK"),
        "bank_category"
    ] = "CHARGEBACK"

    return bank

def find_transfer_candidates(
    payment,
    classified_bank,
    max_days=2
):

    # 1. Chi xu ly chuyen khoan
    if payment["method_code"] != "TRANSFER":
        return classified_bank.iloc[0:0].copy()

    # 2. Loc cung merchant va so tien
    candidates = classified_bank[
        (
            classified_bank["merchant_id"]
            == payment["merchant_id"]
        )
        & (
            classified_bank["bank_category"]
            == "UNCLASSIFIED"
        )
        & (
            classified_bank["amount_vnd"]
            == int(payment["amount_vnd"])
        )
        & (
            classified_bank["amount_vnd"] > 0
        )
    ].copy()

    # 3. Lay ngay khoi tao giao dich
    initiated_at = pd.to_datetime(
        payment["initiated_at"],
        errors="coerce",
        utc=True
    )

    if pd.isna(initiated_at):
        return candidates.iloc[0:0].copy()

    initiated_date = (
        initiated_at
        .tz_convert("Asia/Ho_Chi_Minh")
        .tz_localize(None)
        .normalize()
    )

    # 4. Chuyen ngay ngan hang ve datetime
    booking_dates = pd.to_datetime(
        candidates["booking_date"],
        errors="coerce"
    ).dt.normalize()

    # 5. Tinh khoang cach theo ngay
    candidates["days_difference"] = (
        booking_dates - initiated_date
    ).dt.days

    # 6. Loc trong khoang thoi gian
    candidates = candidates[
        candidates["days_difference"].between(
            0, max_days
        )
    ]

    return candidates

def reconcile_direct_transfers(
    payments,
    classified_bank,
    max_days=2
):

    # 1. Loc cac giao dich chuyen khoan pending
    pending = payments[
        (payments["method_code"] == "TRANSFER")
        & (payments["status"] == "pending")
    ].copy()

    # 2. Luu danh sach ung vien
    candidate_map = {}

    # Dem so payment cung su dung mot bank entry
    bank_usage = {}

    for _, payment in pending.iterrows():

        payment_id = payment["payment_id"]

        candidates = find_transfer_candidates(
            payment,
            classified_bank,
            max_days
        )

        candidate_map[payment_id] = candidates

        for bank_id in (
            candidates["statement_line_id"].unique()
        ):

            bank_usage[bank_id] = (
                bank_usage.get(bank_id, 0) + 1
            )

    # 3. Phan loai tung payment
    results = []

    for _, payment in pending.iterrows():

        payment_id = payment["payment_id"]

        candidates = candidate_map[payment_id]

        candidate_ids = (
            candidates["statement_line_id"].tolist()
        )

        candidate_count = len(candidates)

        suggested_bank_id = None
        suggested_amount = None
        days_difference = None

        # Khong tim thay ung vien
        if candidate_count == 0:

            status = "NO_BANK_CANDIDATE"

        # Co nhieu ung vien
        elif candidate_count > 1:

            status = "AMBIGUOUS_MATCH"

        # Chi co mot ung vien
        else:

            candidate = candidates.iloc[0]

            bank_id = candidate["statement_line_id"]

            # Bank entry cung khop voi payment khac
            if bank_usage[bank_id] > 1:

                status = "AMBIGUOUS_MATCH"

            else:

                status = "UNIQUE_CANDIDATE"

                suggested_bank_id = bank_id

                suggested_amount = int(
                    candidate["amount_vnd"]
                )

                days_difference = int(
                    candidate["days_difference"]
                )

        # 4. Luu ket qua
        results.append({
            "payment_id": payment_id,
            "order_id": payment["order_id"],
            "merchant_id": payment["merchant_id"],
            "expected_amount_vnd": int(
                payment["amount_vnd"]
            ),
            "candidate_count": candidate_count,
            "candidate_bank_ids": candidate_ids,
            "suggested_bank_id": suggested_bank_id,
            "suggested_amount_vnd": suggested_amount,
            "days_difference": days_difference,
            "transfer_status": status,
            "requires_review": True
        })

    return pd.DataFrame(results)
