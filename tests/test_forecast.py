
import pandas as pd
import pytest
from core.forecast import select_contract
from core.data_loader import (
    PROJECT_ROOT,
    load_orders,
    load_payments,
    load_contracts
)

from core.forecast import forecast_order


PRACTICE_PATH = (
    PROJECT_ROOT
    / "data"
    / "ai-merchant-revenue-assurance"
    / "practice_set"
    / "practice_t2_payouts.csv"
)


practice = pd.read_csv(PRACTICE_PATH)

orders = load_orders()
payments = load_payments()
contracts = load_contracts()


@pytest.mark.parametrize(
    "sample",
    practice.to_dict("records"),
    ids=practice["order_id"].tolist()
)
def test_forecast(sample):

    result = forecast_order(
        sample["order_id"],
        orders,
        payments,
        contracts
    )

    expected_net = sample["contractual_net_vnd"]

    if pd.isna(expected_net):
        expected_net = None
    else:
        expected_net = int(expected_net)

    expected_date = sample["expected_payout_date"]

    if pd.isna(expected_date):
        expected_date = None

    assert (
        result["contractual_net_vnd"] == expected_net
    ), f"Wrong net amount: {result}"

    assert (
        result["expected_payout_date"] == expected_date
    ), f"Wrong payout date: {result}"

# Kiem tra demo case thu tu
def test_effective_contract_ord_01255():

    result = forecast_order(
        "ORD-01255",
        orders,
        payments,
        contracts
    )

    assert result["contract_id"] == "CTR-0119"
    assert result["customer_payable_vnd"] == 735000
    assert result["processing_fee_vnd"] == 11025
    assert result["contractual_net_vnd"] == 723975

    assert result["expected_payout_date"] == (
        "2026-10-19"
    )

@pytest.mark.parametrize(
    "transaction_time,contract_id,expected_bps",
    [
        (
            "2026-10-14T10:00:00+07:00",
            "CTR-0118",
            110
        ),
        (
            "2026-10-15T10:00:00+07:00",
            "CTR-0119",
            150
        )
    ]
)
def test_contract_effective_date_boundary(
    transaction_time,
    contract_id,
    expected_bps
):

    order = orders[
        orders["order_id"] == "ORD-01255"
    ].iloc[0].copy()

    payment = payments[
        payments["order_id"] == "ORD-01255"
    ].iloc[0].copy()

    payment["completed_at"] = transaction_time

    contract, assumption = select_contract(
        order,
        payment,
        contracts
    )

    assert contract["contract_id"] == contract_id

    assert int(
        contract["percent_bps"]
    ) == expected_bps

    assert assumption is None
