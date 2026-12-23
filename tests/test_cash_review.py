"""Dataset-backed regression tests for the direct-CASH review decision."""
import unittest

from core.evaluate import evaluate_order, evaluate_merchant, load_evaluation_inputs
from core.analyze import summarize_orders
from core.reconcile import reconcile_cash_drawer


class CashReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_evaluation_inputs()
        cls.merchant, cls.order = "MCH-018", "ORD-00022"
        cls.day = "2026-09-01"

    def changed(self, key, column, value, **updates):
        d = dict(self.data)
        frame = d[key].copy()
        mask = frame["merchant_id"].eq(self.merchant) & frame[column].eq(value)
        if not updates:
            frame = frame[~mask]
        else:
            for k, v in updates.items():
                if mask.any() and isinstance(frame.loc[mask, k].iloc[0], str):
                    v = str(v)
                frame.loc[mask, k] = v
        d[key] = frame
        return d

    def check_review(self, data, reason):
        r = evaluate_order(self.merchant, self.order, data)
        self.assertEqual(r["status"], "NEEDS_REVIEW")
        self.assertTrue(r["insufficient_data"])
        self.assertIn(reason, r["review_reason"])
        self.assertEqual(r["confidence_level"], "LOW")
        self.assertIsNone(r["open_exposure_vnd"])
        self.assertIsNone(r["action_amount_vnd"])
        self.assertIsNone(r["actual_received_vnd"])
        self.assertFalse(r["approval_allowed"])
        self.assertFalse(r["claim_allowed"])
        return r

    def test_balanced_cash_and_books_match(self):
        r = evaluate_order(self.merchant, self.order, self.data)
        self.assertEqual((r["status"], r["root_cause_code"]), ("MATCHED", "NONE"))
        self.assertEqual(r["actual_received_vnd"], 77000)
        self.assertEqual(r["open_exposure_vnd"], 0)
        self.assertEqual(r["difference_vnd"], 0)
        self.assertIsNone(r["expected_payout_date"])
        self.assertIsNone(r["grace_deadline"])
        self.assertIsNone(r["action_type"])
        self.assertIsNone(r["action_amount_vnd"])
        self.assertFalse(r["approval_allowed"])
        self.assertFalse(r["claim_allowed"])
        self.assertEqual(r["approval_levels"], 0)
        self.assertIn("drawer balanced", r["confidence_reason"])
        self.assertTrue(all(e["source_found"] for e in r["evidence"]))
        tables = {e["source_table"] for e in r["evidence"]}
        self.assertTrue({"cash_drawer_daily", "payments", "ar_subledger", "gl_journal"} <= tables)
        self.assertFalse({"bank_statement", "settlements", "settlement_lines"} & tables)

    def test_all_demo_merchant_cash_orders(self):
        p = self.data["payments"]
        ids = p.loc[p["merchant_id"].eq(self.merchant) & p["method_code"].eq("CASH"), "order_id"].unique()
        self.assertEqual(len(ids), 9)
        for oid in ids:
            with self.subTest(order=oid):
                r = evaluate_order(self.merchant, oid, self.data)
                self.assertEqual(r["status"], "MATCHED")
                self.assertFalse(r["approval_allowed"])

    def test_missing_order_ar_with_balanced_drawer(self):
        d = self.changed("books", "order_id", self.order)
        self.check_review(d, "daily drawer balanced, but order AR evidence is missing")

    def test_wrong_ar_amount_with_balanced_drawer(self):
        d = self.changed("books", "order_id", self.order, cash_booked_vnd=77001)
        self.check_review(d, "daily drawer balanced, but order AR amount")

    def test_open_receivable_with_balanced_drawer(self):
        d = self.changed("books", "order_id", self.order, open_ar_vnd=1)
        self.check_review(d, "daily drawer balanced, but order AR amount")

    def test_missing_order_gl_with_balanced_drawer(self):
        d = self.changed("journal", "order_id", self.order)
        self.check_review(d, "daily drawer balanced, but order GL journal evidence is missing")

    def test_wrong_gl_amount_with_balanced_drawer(self):
        d = self.changed("journal", "order_id", self.order)
        src = self.data["journal"]
        frame = src.copy()
        mask = frame["merchant_id"].eq(self.merchant) & frame["order_id"].eq(self.order) & frame["account_code"].eq("111")
        value = "77001" if isinstance(frame.loc[mask, "debit_vnd"].iloc[0], str) else 77001
        frame.loc[mask, "debit_vnd"] = value
        d["journal"] = frame
        self.check_review(d, "daily drawer balanced, but order GL journal is unbalanced")

    def test_missing_drawer(self):
        d = self.changed("drawers", "business_date", self.day)
        self.check_review(d, "missing or ambiguous merchant/day drawer")

    def test_inconsistent_raw_drawer_even_with_cached_match(self):
        d = self.changed("drawers", "business_date", self.day, variance_vnd=1)
        self.check_review(d, "drawer figures are missing or inconsistent")

    def test_surplus_day_is_not_matched(self):
        raw = self.data["drawers"]
        old = raw.loc[raw["merchant_id"].eq(self.merchant) & raw["business_date"].eq(self.day)].iloc[0]
        d = self.changed("drawers", "business_date", self.day,
                         counted_cash_vnd=int(old["expected_cash_vnd"])+1000, variance_vnd=1000)
        d["cash"] = reconcile_cash_drawer(d["orders"], d["payments"], d["drawers"])
        self.check_review(d, "drawer surplus requires review")

    def test_cross_merchant_drawer_cannot_match(self):
        d = self.changed("drawers", "business_date", self.day, merchant_id="MCH-011")
        self.check_review(d, "missing or ambiguous merchant/day drawer")

    def test_existing_shortage_anchor_stays_operational(self):
        r = evaluate_order("MCH-001", "ORD-01335", self.data)
        self.assertEqual((r["root_cause_code"], r["status"]), ("CASH_DRAWER_SHORT", "OPERATIONAL_ALERT"))
        self.assertEqual(r["action_amount_vnd"], 10000)
        self.assertTrue(r["kpi_excluded"])
        self.assertFalse(r["approval_allowed"])
        self.assertFalse(r["claim_allowed"])

    def test_non_anchor_cash_shortage_does_not_become_order_loss(self):
        p = self.data["payments"]
        count = 0
        for row in self.data["cash"].loc[self.data["cash"]["cash_status"].eq("CASH_DRAWER_SHORT")].itertuples():
            others = p[p["merchant_id"].eq(row.merchant_id) & p["payment_id"].isin(row.payment_ids)
                       & p["order_id"].ne(row.allocated_order_id)]
            for oid in others["order_id"].unique():
                r = evaluate_order(row.merchant_id, oid, self.data)
                self.assertEqual(r["status"], "NEEDS_REVIEW")
                self.assertIn("review daily cash alert", r["review_reason"])
                self.assertIsNone(r["open_exposure_vnd"])
                self.assertIsNone(r["action_amount_vnd"])
                self.assertFalse(r["approval_allowed"])
                count += 1
        self.assertEqual(count, 2)

    def test_order_api_projection(self):
        from api.read_api import order_view
        r = order_view(evaluate_order(self.merchant, self.order, self.data), self.data, set())
        self.assertEqual(r["payment_method"], "CASH")
        self.assertEqual(r["status"], "MATCHED")
        self.assertEqual(r["actual_received_vnd"], 77000)
        self.assertFalse(r["third_party_export_allowed"])
        d = self.changed("books", "order_id", self.order)
        review = order_view(evaluate_order(self.merchant, self.order, d), d, set())
        self.assertIn("daily drawer balanced, but order AR evidence is missing", review["review_reason"])
        self.assertFalse(review["approval_allowed"])
        self.assertIsNone(review["action_type"])

    def test_four_mandatory_cases_and_evidence(self):
        cases = [
            ("MCH-018", "ORD-00047", "COD_NOT_REMITTED", 418460, 418460, 1),
            ("MCH-011", "ORD-00373", "DUPLICATE_CAPTURE", -922807, 931000, 2),
            ("MCH-018", "ORD-02186", "IN_TRANSIT", 0, None, 0),
            ("MCH-011", "ORD-01255", "STALE_FEE_SCHEDULE", 0, 2940, 2),
        ]
        count = 0
        for merchant, oid, cause, exposure, amount, levels in cases:
            with self.subTest(order=oid):
                r = evaluate_order(merchant, oid, self.data)
                self.assertEqual((r["root_cause_code"], r["open_exposure_vnd"],
                                  r["action_amount_vnd"], r["approval_levels"]),
                                 (cause, exposure, amount, levels))
                self.assertTrue(all(e["source_found"] for e in r["evidence"]))
                count += len(r["evidence"])
        self.assertEqual(count, 29)

    def test_demo_merchant_kpi_denominator(self):
        rows = evaluate_merchant(self.merchant, self.data)
        summary = summarize_orders(rows)
        print("MCH-018 summary:", {k: summary[k] for k in ("matched_orders", "match_rate_denominator",
                                                            "match_rate_pct", "manual_review_count")})
        self.assertEqual(summary["matched_orders"], 45)
        self.assertEqual(summary["match_rate_denominator"], 52)
        self.assertEqual(summary["match_rate_pct"], 86.54)


if __name__ == "__main__":
    unittest.main()
