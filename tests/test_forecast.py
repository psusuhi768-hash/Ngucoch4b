
import pandas as pd
import pytest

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
