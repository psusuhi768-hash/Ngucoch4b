"""Conservative order-level reconciliation for directly collected CASH.

The daily drawer is merchant/day evidence, never a per-order allocation.
Only a simple, fully captured sale with consistent AR/GL can be matched.
"""
from decimal import Decimal, InvalidOperation

import pandas as pd


def _integer(value):
    try:
        n = Decimal(str(value))
        return int(n) if n.is_finite() and n == n.to_integral_value() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _business_day(value):
    t = pd.to_datetime(value, errors="coerce", utc=True)
    return None if pd.isna(t) else t.tz_convert("Asia/Ho_Chi_Minh").date()


def direct_cash_review(order, related, refund, forecast, bank, scoped, as_of):
    """Return (review reason, evidence references, verified cash or None).

    All input frames are scoped to the order's merchant by the caller.
    Review reasons are deterministic and do not contain raw notes or PII.
    """
    refs = []
    merchant, oid = order["merchant_id"], order["order_id"]
    if len(related) != 1 or not related["status"].eq("success").all():
        return "CASH: requires one unambiguous successful payment", refs, None
    p = related.iloc[0]
    paid = _integer(p["amount_vnd"])
    day = _business_day(p["completed_at"])
    if day is None or day > as_of:
        return "CASH: missing or out-of-snapshot payment date", refs, None
    if (refund["capture_count"] != 1 or refund["capture_difference_vnd"] != 0
            or paid is None or paid <= 0 or paid != _integer(order["customer_payable_vnd"])
            or paid != refund["captured_amount_vnd"]
            or order["fulfillment_status"] != "delivered"
            or order.get("oms_payment_status") != "paid"
            or order.get("oms_settlement_status") != "cash"
            or _integer(order.get("oms_paid_amount_vnd")) != paid):
        return "CASH: payment, order completion or OMS amount is not reconciled", refs, None
    # Do not classify refunds, disputed captures or settlement-bearing cash as normal.
    refunds = scoped["refunds"]
    if (refund["customer_money_due_vnd"] or refund["refunded_amount_vnd"]
            or not refunds[refunds["order_id"].eq(oid) | refunds["payment_id"].eq(p["payment_id"])].empty
            or bank["has_settlement"]):
        return "CASH: refund or settlement evidence requires separate review", refs, None
    if (forecast["contractual_net_vnd"] != paid
            or any(_integer(forecast.get(k)) != 0 for k in
                   ("processing_fee_vnd", "commission_vnd", "withholding_vnd"))
            or _integer(p["fee_vnd"]) != 0 or _integer(p["net_vnd"]) != paid):
        return "CASH: contractual amount or payment fees are inconsistent", refs, None

    daily = scoped["cash"][scoped["cash"]["business_date"].eq(str(day))]
    drawers = scoped["drawers"][scoped["drawers"]["business_date"].eq(str(day))]
    if len(drawers) == 1:
        refs.append(("cash_drawer_daily", [f"{merchant}/{day}"]))
    if len(daily) != 1 or len(drawers) != 1:
        return "CASH: missing or ambiguous merchant/day drawer evidence", refs, None
    d, raw = daily.iloc[0], drawers.iloc[0]
    if not isinstance(d["payment_ids"], (list, tuple)) or p["payment_id"] not in d["payment_ids"]:
        return "CASH: payment is not linked to the merchant/day drawer", refs, None
    status = d["cash_status"]
    if status == "CASH_DRAWER_SHORT":
        return "CASH: merchant/day drawer shortage; review daily cash alert, not individual order loss", refs, None
    if status == "CASH_DRAWER_OVER":
        return "CASH: merchant/day drawer surplus requires review", refs, None
    if status != "MATCHED":
        return "CASH: merchant/day drawer figures are missing or inconsistent", refs, None
    total = _integer(d["expected_cash_vnd"])
    # Confirm the daily evidence against the same source payment group. Do not
    # silently accept a cached aggregate or truncated fractional currency.
    payments = scoped["payments"]
    cash_payments = payments[payments["method_code"].eq("CASH") & payments["status"].eq("success")]
    days = pd.to_datetime(cash_payments["completed_at"], errors="coerce", utc=True).dt.tz_convert("Asia/Ho_Chi_Minh").dt.date
    group = cash_payments[days.eq(day)]
    amounts = [_integer(v) for v in group["amount_vnd"]]
    if (group["payment_id"].isna().any() or not group["payment_id"].is_unique
            or set(group["payment_id"]) != set(d["payment_ids"])
            or any(v is None or v < 0 for v in amounts)
            or sum(amounts) != total):
        return "CASH: merchant/day payment total is missing or inconsistent", refs, None
    if (total is None or total < paid
            or any(_integer(v) != total for v in
                   (d["drawer_expected_cash_vnd"], d["counted_cash_vnd"],
                    raw["expected_cash_vnd"], raw["counted_cash_vnd"]))
            or any(_integer(v) != 0 for v in
                   (d["variance_vnd"], d["shortage_vnd"], raw["variance_vnd"]))):
        return "CASH: merchant/day drawer figures are missing or inconsistent", refs, None

    # Daily balance is not sufficient: require the order's own source bookkeeping.
    books = scoped["books"][scoped["books"]["order_id"].eq(oid)]
    journal = scoped["journal"][scoped["journal"]["order_id"].eq(oid)]
    prefix = "CASH: daily drawer balanced, but "
    if len(books) != 1:
        return prefix + "order AR evidence is missing or ambiguous", refs, None
    refs.append(("ar_subledger", [oid]))
    book = books.iloc[0]
    book_day = _business_day(book["updated_at"])
    revenue, vat = _integer(book["revenue_511_vnd"]), _integer(book["vat_amount_vnd"])
    if (book_day is None or not day <= book_day <= as_of
            or _integer(book["invoice_ar_vnd"]) != paid
            or _integer(book["cash_booked_vnd"]) != paid
            or any(_integer(book[k]) != 0 for k in
                   ("bank_booked_vnd", "open_ar_vnd", "liability_3387_vnd",
                    "fee_booked_vnd", "commission_booked_vnd", "withholding_booked_vnd",
                    "shipping_expense_booked_vnd"))
            or revenue is None or vat is None or min(revenue, vat) < 0
            or revenue + vat != paid):
        return prefix + "order AR amount, posting date or balances do not reconcile", refs, None
    if journal.empty:
        return prefix + "order GL journal evidence is missing", refs, None
    if (journal["journal_id"].isna().any()
            or journal["journal_id"].astype(str).str.strip().eq("").any()
            or journal.duplicated(["journal_id", "line_no"]).any()):
        return prefix + "order GL journal linkage is ambiguous", refs, None
    refs.append(("gl_journal", journal["journal_id"].unique()))
    gross = {k: [0, 0] for k in ("111", "112", "131", "511", "3331")}
    for _, lines in journal.groupby("journal_id"):
        balance = 0
        for _, line in lines.iterrows():
            debit, credit = _integer(line["debit_vnd"]), _integer(line["credit_vnd"])
            line_day = _business_day(line["posted_at"])
            account = str(line["account_code"])
            if (debit is None or credit is None or min(debit, credit) < 0
                    or (debit and credit) or line_day is None or not day <= line_day <= as_of
                    or account not in gross):
                return prefix + "order GL posting contains unsupported or invalid entries", refs, None
            balance += debit - credit
            gross[account][0] += debit
            gross[account][1] += credit
        if balance:
            return prefix + "order GL journal is unbalanced", refs, None
    expected_gross = {"111": [paid, 0], "112": [0, 0], "131": [paid, paid],
                      "511": [0, revenue], "3331": [0, vat]}
    if gross != expected_gross:
        return prefix + "order GL cash, receivable, revenue or VAT does not reconcile", refs, None
    return None, refs, paid
