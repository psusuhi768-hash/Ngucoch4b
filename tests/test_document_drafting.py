import unittest
from agent.document_drafting import build_document_draft, validate_document_draft, create_amount_mismatch_test_scenario

class DocumentDraftingTests(unittest.TestCase):
    def setUp(self):
        self.order={"merchant_id":"MCH-018","order_id":"ORD-00047","status":"OVERDUE",
                    "action_type":"CLAIM","action_amount_vnd":418460,"root_cause_code":"COD_NOT_REMITTED"}
        self.evidence=[{"merchant_id":"MCH-018","order_id":"ORD-00047","source_table":"payments",
                        "record_id":"PAY-00047","evidence_ref":"payments:PAY-00047","source_found":True}]
    def test_grounded_draft_passes(self):
        d=build_document_draft(self.order,self.evidence)
        self.assertEqual(validate_document_draft(d,self.order,self.evidence).status,"PASS")
    def test_wrong_amount_is_blocked(self):
        d=create_amount_mismatch_test_scenario(self.order,self.evidence)
        result=validate_document_draft(d,self.order,self.evidence)
        self.assertEqual(result.status,"BLOCK")
        self.assertTrue(any("Số tiền" in x for x in result.reasons))
        self.assertTrue(d["is_test_scenario"])
    def test_wrong_action_is_blocked(self):
        d=build_document_draft(self.order,self.evidence); d["action_type"]="REFUND"
        self.assertEqual(validate_document_draft(d,self.order,self.evidence).status,"BLOCK")
    def test_invalid_evidence_is_blocked(self):
        d=build_document_draft(self.order,self.evidence); d["evidence_refs"]=["payments:OTHER"]
        self.assertEqual(validate_document_draft(d,self.order,self.evidence).status,"BLOCK")
    def test_human_correction_can_revalidate(self):
        d=create_amount_mismatch_test_scenario(self.order,self.evidence)
        self.assertEqual(validate_document_draft(d,self.order,self.evidence).status,"BLOCK")
        d["action_amount_vnd"]=418460
        self.assertEqual(validate_document_draft(d,self.order,self.evidence).status,"PASS")
    def test_wrong_merchant_evidence_is_not_verified(self):
        e=[{**self.evidence[0],"merchant_id":"MCH-011"}]
        d=build_document_draft(self.order,e)
        self.assertEqual(validate_document_draft(d,self.order,e).status,"PASS")
        d["evidence_refs"]=["payments:PAY-00047"]
        self.assertEqual(validate_document_draft(d,self.order,e).status,"BLOCK")

if __name__ == '__main__':
    unittest.main()
