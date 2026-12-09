import pandas as pd
from datetime import date, timedelta
def calculate_bps(amount, bps):
    return (int(amount) * int(bps) + 5000) // 10000


def calculate_expected_net(order, contract):

    # 1. Tinh gia tri hang hoa
    seller_basis = (
        int(order["gmv_vnd"])
        - int(order["discount_merchant_vnd"])
    )

    subsidy = int(order["discount_platform_vnd"])
    ship_customer = int(order["shipping_customer_vnd"])
    ship_merchant = int(order["shipping_merchant_vnd"])

    # 2. Tinh so tien khach phai tra
    customer_payable = (
        seller_basis
        - subsidy
        + ship_customer
    )

    # 3. Tinh phi xu ly thanh toan
    processing_fee = (
        calculate_bps(
            customer_payable,
            contract["percent_bps"]
        )
        + int(contract["fixed_fee_vnd"])
    )

    # Phi thanh toan bo sung cua san
    if contract["method_code"] == "ESCROW":
        processing_fee += calculate_bps(
            customer_payable,
            contract["payment_fee_bps"]
        )

    # 4. Tinh hoa hong
    commission = calculate_bps(
        seller_basis,
        contract["commission_bps"]
    )

    # 5. Tinh khau tru payout
    withholding = calculate_bps(
        seller_basis,
        contract["withholding_bps"]
    )

    # 6. Tinh net theo hop dong
    expected_net = (
        seller_basis
        + subsidy
        + ship_customer
        - processing_fee
        - commission
        - withholding
        - ship_merchant
    )

    # 7. Tra ve ket qua
    return {
        "seller_basis_vnd": seller_basis,
        "customer_payable_vnd": customer_payable,
        "processing_fee_vnd": processing_fee,
        "commission_vnd": commission,
        "withholding_vnd": withholding,
        "expected_net_vnd": expected_net
    }

def select_contract(order, payment, contracts):

    # Kiem tra cung merchant
    if order["merchant_id"] != payment["merchant_id"]:
        raise ValueError("Merchant mismatch")

    # 1. Xac dinh thoi diem giao dich
    if payment["method_code"] == "COD":
        timestamp = order["order_time"]
    else:
        timestamp = payment["completed_at"]

        if pd.isna(timestamp) or not str(timestamp).strip():
            timestamp = payment["initiated_at"]

    if pd.isna(timestamp) or not str(timestamp).strip():
        raise ValueError("Missing transaction time")

    tx_date = pd.Timestamp(timestamp).strftime("%Y-%m-%d")

    # 2. Loc hop dong con hieu luc
    end = contracts["effective_to"].fillna("")

    candidates = contracts[
        (contracts["merchant_id"] == order["merchant_id"])
        & (contracts["provider_code"] == payment["provider_code"])
        & (contracts["method_code"] == payment["method_code"])
        & (contracts["effective_from"] <= tx_date)
        & ((end == "") | (end >= tx_date))
    ]

    if candidates.empty:
        raise ValueError("No active contract")

    # 3. Chon hop dong khong phai the
    if payment["method_code"] != "CARD":

        if len(candidates) != 1:
            raise ValueError("Ambiguous contract")

        return candidates.iloc[0], None

    # 4. Doi chieu phi giao dich the
    if not pd.isna(payment["fee_vnd"]):

        matches = candidates[
            candidates.apply(
                lambda row: (
                    calculate_bps(
                        payment["amount_vnd"],
                        row["percent_bps"]
                    )
                    + int(row["fixed_fee_vnd"])
                    == int(payment["fee_vnd"])
                ),
                axis=1
            )
        ]

        if len(matches) == 1:
            return matches.iloc[0], None

    # 5. Gia dinh the noi dia neu khong xac dinh duoc
    domestic = candidates[
        candidates["rail_code"] == "CARD_DOM"
    ]

    if len(domestic) != 1:
        raise ValueError("No unique domestic card contract")

    return domestic.iloc[0], "CARD_DOM_ASSUMED"

# Ngay nghi theo quy dinh cua BTC
HOLIDAYS = {date(2026, 9, 2)}

# Ngay chot du lieu
AS_OF_DATE = date(2026, 12, 2)


# Kiem tra ngay lam viec
def is_business_day(day):
    return day.weekday() < 5 and day not in HOLIDAYS


# Cong them n ngay lam viec
def add_business_days(day, n):

    while n > 0:
        day += timedelta(days=1)

        if is_business_day(day):
            n -= 1

    return day

def calculate_expected_payout_date(order, payment, contract):

    method = payment["method_code"]
    status = payment["status"]

    # 1. Kiem tra da thu tien hay chua
    if status != "success" and not (
        method == "COD"
        and status == "collected_by_carrier"
    ):
        return None

    # 2. Xac dinh thoi diem giao dich
    if method == "COD":
        timestamp = order["order_time"]
    else:
        timestamp = payment["completed_at"]

        if pd.isna(timestamp) or not str(timestamp).strip():
            timestamp = payment["initiated_at"]

    if pd.isna(timestamp) or not str(timestamp).strip():
        raise ValueError("Missing transaction time")

    timestamp = pd.Timestamp(timestamp)

    # Chuyen ve mui gio Viet Nam
    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize("Asia/Ho_Chi_Minh")
    else:
        timestamp = timestamp.tz_convert("Asia/Ho_Chi_Minh")

    # 3. Xac dinh ngay goc
    base_date = timestamp.date()
    cutoff = int(contract["cutoff_hour"])

    if (
        not is_business_day(base_date)
        or timestamp.hour >= cutoff
    ):
        base_date = add_business_days(base_date, 1)

    # 4. Cong SLA
    payout_date = add_business_days(
        base_date,
        int(contract["sla_business_days"])
    )

    return payout_date.isoformat()


# Tinh ngay het han an han
def calculate_grace_deadline(payout_date):

    if payout_date is None:
        return None

    payout_date = date.fromisoformat(payout_date)

    return add_business_days(
        payout_date, 1
    ).isoformat()


# Kiem tra qua han ve thoi gian
def is_overdue(payout_date):

    if payout_date is None:
        return None

    deadline = calculate_grace_deadline(payout_date)

    return AS_OF_DATE > date.fromisoformat(deadline)

def forecast_order(order_id, orders, payments, contracts):

    # 1. Tim don hang
    matched_orders = orders[
        orders["order_id"] == order_id
    ]

    if len(matched_orders) != 1:
        raise ValueError("Order not found or ambiguous")

    order = matched_orders.iloc[0]

    # 2. Tim giao dich theo ma tham chieu
    related = payments[
        (payments["merchant_id"] == order["merchant_id"])
        & (
            payments["provider_order_ref"].str.strip()
            == order["channel_order_ref"].strip()
        )
    ].copy()

    # 3. Loc giao dich da thu tien
    captured = related[
        (related["status"] == "success")
        | (
            (related["method_code"] == "COD")
            & (related["status"] == "collected_by_carrier")
        )
    ].copy()

    # 4. Truong hop chua thu tien thanh cong
    if captured.empty:
        return {
            "order_id": order_id,
            "merchant_id": order["merchant_id"],
            "contract_id": None,
            "contractual_net_vnd": None,
            "expected_net_vnd": None,
            "expected_payout_date": None,
            "grace_deadline": None,
            "capture_count": 0,
            "assumption": None
        }

    # 5. Chon giao dich thu tien dau tien
    captured["sort_time"] = pd.to_datetime(
        captured["completed_at"].fillna(
            captured["initiated_at"]
        ),
        utc=True
    )

    captured = captured.sort_values(
        ["sort_time", "payment_id"]
    )

    payment = captured.iloc[0]

    # 6. Tu dong tim hop dong
    contract, assumption = select_contract(
        order, payment, contracts
    )

    # 7. Tinh so tien ky vong
    result = calculate_expected_net(
        order, contract
    )

    # 8. Tinh ngay payout
    payout_date = calculate_expected_payout_date(
        order, payment, contract
    )

    # 9. Tra ve ket qua forecast
    return {
        **result,
        "order_id": order_id,
        "merchant_id": order["merchant_id"],
        "contract_id": contract["contract_id"],
        "rail_code": contract["rail_code"],
        "contractual_net_vnd": (
            None if assumption is not None
            else result["expected_net_vnd"]
        ),
        "expected_payout_date": payout_date,
        "grace_deadline": calculate_grace_deadline(
            payout_date
        ),
        "capture_count": len(captured),
        "assumption": assumption
    }
