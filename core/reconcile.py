import pandas as pd
import re
from core.matching_rules import compare_vnd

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
        & payments["provider_order_ref"].fillna("").str.strip().eq(order_ref)
        & bool(order_ref)
    ].copy()
    if "channel_code" in related.columns and "channel_code" in order:
        related = related[related["channel_code"].eq(order["channel_code"])]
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

    # Transaction IDs are scoped by merchant and provider.
    order_ref = str(order["channel_order_ref"]).strip()
    providers = set(related_payments["provider_code"].dropna())
    txn_keys = {(r.provider_code, str(r.provider_txn_id).strip())
                for r in related_payments.itertuples()
                if pd.notna(r.provider_txn_id) and str(r.provider_txn_id).strip()}
    scoped = settlement_lines[(settlement_lines["merchant_id"] == order["merchant_id"])
                              & settlement_lines["provider_code"].isin(providers)]
    match_txn = pd.Series([(r.provider_code, str(r.provider_txn_id).strip()) in txn_keys
                           for r in scoped.itertuples()], index=scoped.index, dtype=bool)
    match_ref = scoped["channel_order_ref"].fillna("").str.strip().eq(order_ref) & bool(order_ref)
    return scoped[(match_txn | match_ref) & ~(
        scoped["line_type"].eq("adjustment") & scoped["channel_order_ref"].fillna("").str.strip().eq("")
    )].copy()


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

    # Preserve conflicting evidence, but never confirm the resulting order receipt.
    order_ref = _clean_ref(order["channel_order_ref"])
    linked_payments = match_payments(order, payments)
    txn_keys = {(r.provider_code, _clean_ref(r.provider_txn_id)) for r in linked_payments.itertuples()
                if _clean_ref(r.provider_txn_id)}
    link_conflict = any(
        (_clean_ref(r.channel_order_ref) and _clean_ref(r.channel_order_ref) != order_ref)
        or (_clean_ref(r.provider_txn_id) and (r.provider_code, _clean_ref(r.provider_txn_id)) not in txn_keys)
        for r in related.itertuples()
    )
    # A duplicate transaction key is not reliable evidence even when money totals match.
    scoped_payments = payments[payments["merchant_id"].eq(order["merchant_id"])]
    counts = scoped_payments.assign(clean_txn=scoped_payments["provider_txn_id"].map(_clean_ref))
    for provider, txn in txn_keys:
        if (counts["provider_code"].eq(provider) & counts["clean_txn"].eq(txn)).sum() != 1:
            link_conflict = True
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

        "has_settlement": not related.empty,
        "settlement_link_conflict": bool(link_conflict)
    }

def _clean_ref(value):
    return "" if pd.isna(value) else str(value).strip()


def _reference_tokens(value):
    return set(re.findall(r"[A-Za-z0-9_-]+", _clean_ref(value)))


def _bank_match(settlement, bank_statement):
    """Exact scoped reference first, then conservative whole-token fallback."""
    ref = _clean_ref(settlement.get("bank_reference"))
    account = _clean_ref(settlement.get("bank_account_no"))
    provider = _clean_ref(settlement.get("provider_code"))
    scoped = bank_statement[bank_statement["merchant_id"].eq(settlement["merchant_id"])]
    if not account:
        return scoped.iloc[:0].copy(), "NONE"
    scoped = scoped[scoped["account_no"].map(_clean_ref).eq(account)]
    exact = scoped[scoped["end_to_end_id"].map(_clean_ref).eq(ref)] if ref else scoped.iloc[:0]
    if not exact.empty:
        return exact.copy(), "EXACT_END_TO_END_ID"
    # The source CSV uses description for bank narrative. Never match by amount alone.
    known = {ref, _clean_ref(settlement.get("settlement_id"))} - {""}
    if not known or not provider:
        return scoped.iloc[:0].copy(), "NONE"
    candidates = scoped[scoped["end_to_end_id"].map(_clean_ref).eq("")]
    if candidates.empty:
        return candidates.copy(), "NONE"
    def supports(row):
        tokens = _reference_tokens(row.get("narrative", row.get("description", "")))
        refs = {t for t in tokens if re.fullmatch(r"(?:STL-\d+|E2ESTL\d+)", t)}
        bank_id = _clean_ref(row.get("bank_ref"))
        return (bool(tokens & known) and refs <= known and (not bank_id or bank_id in known)
                and _clean_ref(row.get("counterparty")).upper() == provider.upper())
    candidates = candidates[candidates.apply(supports, axis=1)]
    return candidates.copy(), "NARRATIVE_TOKEN" if not candidates.empty else "NONE"


def match_bank_entries(settlement, bank_statement):
    return _bank_match(settlement, bank_statement)[0]


def reconcile_bank_batch(
    settlement,
    bank_statement
):

    # 1. Tim giao dich ngan hang
    related, match_method = _bank_match(settlement, bank_statement)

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

    elif len(related) != 1 or related["amount_vnd"].isna().any():

        bank_status = "BANK_REFERENCE_AMBIGUOUS"
        bank_amount = difference = None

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
        "bank_status": bank_status,
        "bank_match_method": match_method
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

    frame = pd.DataFrame(results)
    if not frame.empty:
        counts = {}
        for ids in frame["bank_statement_line_ids"]:
            for bid in ids:
                counts[bid] = counts.get(bid, 0) + 1
        for idx, row in frame.iterrows():
            if any(counts[bid] > 1 for bid in row["bank_statement_line_ids"]):
                frame.at[idx, "bank_status"] = "BANK_REFERENCE_AMBIGUOUS"
                frame.at[idx, "bank_amount_vnd"] = None
                frame.at[idx, "bank_difference_vnd"] = None
    return frame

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
    all_matched = not result["settlement_link_conflict"]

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
        ref = _clean_ref(settlement.get("bank_reference"))
        same_scope = settlements[settlements["merchant_id"].eq(order["merchant_id"])]
        if ref and same_scope["bank_reference"].map(_clean_ref).eq(ref).sum() != 1:
            all_matched = False
            continue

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

    # Reserve narrative-linked payout candidates, including amount discrepancies.
    exact_keys = set(zip(bank.loc[payout_mask, "merchant_id"], bank.loc[payout_mask, "end_to_end_id"].map(_clean_ref)))
    for _, settlement in settlements.iterrows():
        key = (settlement["merchant_id"], _clean_ref(settlement.get("bank_reference")))
        if key not in exact_keys:
            related, method = _bank_match(settlement, bank)
            if method == "NARRATIVE_TOKEN":
                payout_mask.loc[related.index] = True
                bank.loc[related.index, "bank_category"] = "SETTLEMENT_PAYOUT"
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
# ========================================
# CHARGEBACK RECONCILIATION
# ========================================

def reconcile_chargebacks(
    bank_statement,
    orders,
    payments,
    as_of="2026-12-02"
):

    cutoff_date = pd.Timestamp(as_of).date()

    results = []

    for _, bank in bank_statement.iterrows():

        description = str(
            bank.get("description", "")
        ).strip()

        amount = int(bank["amount_vnd"])

        booking_date = pd.to_datetime(
            bank["booking_date"],
            errors="coerce"
        )

        if pd.isna(booking_date):
            continue

        if booking_date.date() > cutoff_date:
            continue

        if amount >= 0:
            continue

        parts = description.split()

        if not parts or parts[0].upper() != "CHARGEBACK":
            continue

        order_ref = (
            parts[1].strip()
            if len(parts) >= 2
            else ""
        )

        merchant_id = bank["merchant_id"]

        provider = str(
            bank.get("counterparty", "")
        ).strip().upper()

        result = {
            "statement_line_id": bank["statement_line_id"],
            "merchant_id": merchant_id,
            "bank_ref": bank["bank_ref"],
            "provider_code": provider,
            "channel_order_ref": order_ref,
            "booking_date": str(booking_date.date()),
            "chargeback_amount_vnd": abs(amount),
            "order_id": None,
            "payment_id": None,
            "capture_amount_vnd": None,
            "match_status": "UNMATCHED",
        }

        if not order_ref:
            results.append(result)
            continue

        matched_orders = orders[
            (orders["merchant_id"] == merchant_id)
            &
            (
                orders["channel_order_ref"]
                .fillna("")
                .astype(str)
                .str.strip()
                == order_ref
            )
        ]

        if len(matched_orders) != 1:

            if len(matched_orders) > 1:
                result["match_status"] = "AMBIGUOUS_ORDER"

            results.append(result)
            continue

        order = matched_orders.iloc[0]

        matched_payments = payments[
            (payments["merchant_id"] == merchant_id)
            &
            (
                payments["provider_order_ref"]
                .fillna("")
                .astype(str)
                .str.strip()
                == order_ref
            )
            &
            (
                payments["provider_code"]
                .fillna("")
                .astype(str)
                .str.upper()
                == provider
            )
            &
            (
                payments["status"]
                .astype(str)
                .str.lower()
                == "success"
            )
        ].copy()

        payment_times = pd.to_datetime(
            matched_payments["completed_at"].fillna(
                matched_payments["initiated_at"]
            ),
            errors="coerce"
        )

        matched_payments = matched_payments[
            payment_times.dt.date <= booking_date.date()
        ]

        result["order_id"] = order["order_id"]

        if len(matched_payments) != 1:

            result["match_status"] = (
                "AMBIGUOUS_PAYMENT"
                if len(matched_payments) > 1
                else "PAYMENT_NOT_FOUND"
            )

            results.append(result)
            continue

        payment = matched_payments.iloc[0]

        result["payment_id"] = payment["payment_id"]

        result["capture_amount_vnd"] = int(
            payment["amount_vnd"]
        )

        result["match_status"] = "MATCHED"

        results.append(result)

    columns = [
        "statement_line_id",
        "merchant_id",
        "bank_ref",
        "provider_code",
        "channel_order_ref",
        "booking_date",
        "chargeback_amount_vnd",
        "order_id",
        "payment_id",
        "capture_amount_vnd",
        "match_status",
    ]

    return pd.DataFrame(results, columns=columns)
    # ========================================
# ACCOUNTING RECONCILIATION
# ========================================

def reconcile_accounting(
    orders,
    ar_subledger,
    gl_journal,
    settlement_lines,
    settlements,
    as_of="2026-12-02"
):

    cutoff = pd.Timestamp(as_of).date()

    fee_mapping = {
        "payment_fee": "fee_booked_vnd",
        "commission": "commission_booked_vnd",
        "withholding": "withholding_booked_vnd",
        "shipping_fee": "shipping_expense_booked_vnd",
    }

    batches = settlements.copy()

    paid_dates = pd.to_datetime(
        batches["paid_out_at"],
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Ho_Chi_Minh")

    batches = batches[
        (batches["status"] == "paid")
        & (paid_dates.dt.date <= cutoff)
    ]

    valid_batches = batches[
        ["settlement_id", "merchant_id", "provider_code"]
    ].drop_duplicates()

    lines = settlement_lines.merge(
        valid_batches,
        on=[
            "settlement_id",
            "merchant_id",
            "provider_code"
        ],
        how="inner"
    )

    lines = lines.copy()

    lines["clean_ref"] = (
        lines["channel_order_ref"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    lines = lines[lines["clean_ref"] != ""]

    order_keys = orders[
        ["order_id", "merchant_id", "channel_order_ref"]
    ].copy()

    order_keys["clean_ref"] = (
        order_keys["channel_order_ref"]
        .fillna("")
        .astype(str)
        .str.strip()
    )

    order_keys = order_keys[
        order_keys["clean_ref"] != ""
    ]

    order_keys = order_keys[
        ~order_keys.duplicated(
            subset=["merchant_id", "clean_ref"],
            keep=False
        )
    ]

    lines = lines.merge(
        order_keys[
            ["order_id", "merchant_id", "clean_ref"]
        ],
        on=["merchant_id", "clean_ref"],
        how="inner"
    )

    books = ar_subledger.copy()

    book_dates = pd.to_datetime(
        books["updated_at"],
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Ho_Chi_Minh")

    books = books[book_dates.dt.date <= cutoff]

    books = books[
        ~books.duplicated(
            subset=["merchant_id", "order_id"],
            keep=False
        )
    ]

    journal = gl_journal.copy()

    journal_dates = pd.to_datetime(
        journal["posted_at"],
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Ho_Chi_Minh")

    journal = journal[
        journal_dates.dt.date <= cutoff
    ]

    results = []

    for (merchant_id, order_id), group in lines.groupby(
        ["merchant_id", "order_id"]
    ):

        order_book = books[
            (books["merchant_id"] == merchant_id)
            & (books["order_id"] == order_id)
        ]

        order_journal = journal[
            (journal["merchant_id"] == merchant_id)
            & (journal["order_id"] == order_id)
        ]

        result = {
            "merchant_id": merchant_id,
            "order_id": order_id,
            "journal_ids": sorted(
                order_journal["journal_id"]
                .dropna()
                .unique()
                .tolist()
            ),
            "settlement_line_ids": sorted(
                group["line_id"]
                .dropna()
                .unique()
                .tolist()
            ),
            "fee_differences": {},
            "total_difference_vnd": None,
            "has_accounting_difference": None,
            "accounting_status": "INSUFFICIENT_DATA",
        }

        if len(order_book) != 1:
            results.append(result)
            continue

        book = order_book.iloc[0]

        total_difference = 0
        has_difference = False
        missing_book_value = False

        for line_type, book_column in fee_mapping.items():

            fee_lines = group[
                group["line_type"] == line_type
            ]

            actual_values = pd.to_numeric(
                fee_lines["amount_vnd"],
                errors="coerce"
            )

            if actual_values.isna().any():
                missing_book_value = True
                break

            actual = -int(actual_values.sum())

            booked_value = pd.to_numeric(
                book[book_column],
                errors="coerce"
            )

            if pd.isna(booked_value):
                missing_book_value = True
                break

            booked = int(booked_value)

            difference = actual - booked

            result["fee_differences"][line_type] = {
                "actual_vnd": actual,
                "booked_vnd": booked,
                "difference_vnd": difference,
                "rounding_comparison": compare_vnd(booked, actual, line_type),
                "settlement_line_ids": sorted(
                    fee_lines["line_id"]
                    .dropna()
                    .unique()
                    .tolist()
                ),
            }

            total_difference += difference

            if difference != 0:
                has_difference = True

        if missing_book_value:
            results.append(result)
            continue

        result["total_difference_vnd"] = total_difference

        result["has_accounting_difference"] = has_difference

        result["accounting_status"] = (
            "DISCREPANCY"
            if has_difference
            else "MATCHED"
        )

        results.append(result)

    columns = [
        "merchant_id",
        "order_id",
        "journal_ids",
        "settlement_line_ids",
        "fee_differences",
        "total_difference_vnd",
        "has_accounting_difference",
        "accounting_status",
    ]

    return pd.DataFrame(
        results,
        columns=columns
    )
# ========================================
# CASH DRAWER RECONCILIATION
# ========================================

def reconcile_cash_drawer(
    orders,
    payments,
    cash_drawer,
    as_of="2026-12-02"
):

    cutoff = pd.Timestamp(as_of).date()

    cash = payments[
        (payments["method_code"] == "CASH")
        & (payments["status"] == "success")
    ].copy()

    # Convert payment time to Vietnam business date

    cash["business_date"] = pd.to_datetime(
        cash["completed_at"],
        errors="coerce",
        utc=True
    ).dt.tz_convert(
        "Asia/Ho_Chi_Minh"
    ).dt.date

    cash = cash[
        cash["business_date"] <= cutoff
    ]

    cash["amount_vnd"] = pd.to_numeric(
        cash["amount_vnd"],
        errors="coerce"
    )

    drawers = cash_drawer.copy()

    drawers["business_date"] = pd.to_datetime(
        drawers["business_date"],
        errors="coerce"
    ).dt.date

    drawers = drawers[
        drawers["business_date"] <= cutoff
    ]

    results = []

    for (merchant_id, business_date), group in cash.groupby(
        ["merchant_id", "business_date"]
    ):

        drawer = drawers[
            (drawers["merchant_id"] == merchant_id)
            & (drawers["business_date"] == business_date)
        ]

        result = {
            "merchant_id": merchant_id,
            "business_date": str(business_date),
            "expected_cash_vnd": None,
            "drawer_expected_cash_vnd": None,
            "counted_cash_vnd": None,
            "variance_vnd": None,
            "shortage_vnd": None,
            "allocated_order_id": None,
            "payment_ids": sorted(
                group["payment_id"]
                .dropna()
                .unique()
                .tolist()
            ),
            "cash_status": "INSUFFICIENT_DATA",
            "claim_allowed": False,
        }

        # Reject invalid or duplicate payment records

        if (
            group["amount_vnd"].isna().any()
            or (group["amount_vnd"] < 0).any()
            or group["payment_id"].duplicated().any()
        ):

            results.append(result)
            continue

        expected = int(
            group["amount_vnd"].sum()
        )

        result["expected_cash_vnd"] = expected

        # A merchant/date must have one drawer record

        if len(drawer) != 1:

            results.append(result)
            continue

        drawer_row = drawer.iloc[0]

        drawer_expected = pd.to_numeric(
            drawer_row["expected_cash_vnd"],
            errors="coerce"
        )

        counted = pd.to_numeric(
            drawer_row["counted_cash_vnd"],
            errors="coerce"
        )

        recorded_variance = pd.to_numeric(
            drawer_row["variance_vnd"],
            errors="coerce"
        )

        if (
            pd.isna(drawer_expected)
            or pd.isna(counted)
            or pd.isna(recorded_variance)
            or counted < 0
        ):

            results.append(result)
            continue

        drawer_expected = int(drawer_expected)
        counted = int(counted)

        result["drawer_expected_cash_vnd"] = (
            drawer_expected
        )

        result["counted_cash_vnd"] = counted

        # Check consistency against payment records

        if expected != drawer_expected:

            result["cash_status"] = (
                "CASH_EXPECTATION_CONFLICT"
            )

            results.append(result)
            continue

        variance = counted - expected

        result["variance_vnd"] = variance

        if variance != int(recorded_variance):

            result["cash_status"] = (
                "CASH_VARIANCE_CONFLICT"
            )

            results.append(result)
            continue

        if variance == 0:

            result["shortage_vnd"] = 0
            result["cash_status"] = "MATCHED"

            results.append(result)
            continue

        if variance > 0:

            result["shortage_vnd"] = 0
            result["cash_status"] = "CASH_DRAWER_OVER"

            results.append(result)
            continue

        # Negative variance means cash shortage

        shortage = abs(variance)

        result["shortage_vnd"] = shortage

        candidates = orders[
            (orders["merchant_id"] == merchant_id)
            & (
                orders["order_id"].isin(
                    group["order_id"]
                )
            )
        ].copy()

        candidates["customer_payable_vnd"] = (
            pd.to_numeric(
                candidates["customer_payable_vnd"],
                errors="coerce"
            )
        )

        if (
            candidates.empty
            or candidates["customer_payable_vnd"].isna().any()
            or candidates["order_id"].duplicated().any()
            or set(candidates["order_id"])
            != set(group["order_id"])
        ):

            results.append(result)
            continue

        # Largest payable first.
        # If tied, largest order_id first.

        candidates = candidates.sort_values(
            by=[
                "customer_payable_vnd",
                "order_id"
            ],
            ascending=[False, False]
        )

        allocated_order = candidates.iloc[0]

        result["allocated_order_id"] = (
            allocated_order["order_id"]
        )

        result["cash_status"] = "CASH_DRAWER_SHORT"

        results.append(result)

    columns = [
        "merchant_id",
        "business_date",
        "expected_cash_vnd",
        "drawer_expected_cash_vnd",
        "counted_cash_vnd",
        "variance_vnd",
        "shortage_vnd",
        "allocated_order_id",
        "payment_ids",
        "cash_status",
        "claim_allowed",
    ]

    return pd.DataFrame(
        results,
        columns=columns
    )