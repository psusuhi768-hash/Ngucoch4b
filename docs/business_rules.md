# Business rules — draft / BA review required
Binding references: official published clarifications log (if available), Round 2 Topic 2 Case, data package, in that order. This is a short implementation checklist; consult originals for full details.

## Mandatory sandbox rules (Case Appendix A)
- Reference cut-off: 2026-12-02 23:59:59 Vietnam time. Business days Monday–Friday excluding 2026-09-02.
- Apply contract terms by effective date. Seller basis = GMV − merchant discount.
- Contractual net = seller basis + platform subsidy + customer shipping − processing fee − commission − payout deduction − merchant shipping.
- Processing fee uses customer paid amount, percent_bps/payment_fee_bps as applicable and fixed_fee_vnd. Commission and withholding apply to seller basis. Round fees to nearest VND. Sandbox 150 bps withholding for household marketplace sellers is not a legal tax rate.
- Card rail: match actually charged fee where possible, else domestic rail.
- Payout date: transaction at/after cutoff or on non-business day moves to next business day, then add SLA business days. COD starts from order time, SLA 7 business days. No date without successful capture or carrier-confirmed COD collection.
- Overdue only when cut-off date is later than expected payout date + 1 business day grace. COD claim targets net after carrier fee.
- Root causes must use or map to reference/root_causes.csv. Rules depend on reconciliation evidence, not fixed order IDs or description wording.

## Mandatory protections (Case sections 6.3–6.4)
- Customer money first. AI proposes but never executes refunds, chargeback responses, journal entries, write-offs or claims.
- Named human approval for every action; second named approver for amounts > 1,000,000 VND or any book change. Distinct authorized approvers. Evidence and approval audit trail.
- Record consent before using verified revenue for financing or other purposes. Mask buyer PII in prompts/logs/video; isolate merchants.
- Channel recommendation for each merchant, with closest VPBank alternative when keeping/naming a non-VPBank service. VPBank fees/times must be dated sources or explicitly assumptions, not copied sandbox terms. Honest ranking.

## Team-defined rules to agree with BA
Matching precedence, tolerance values, effective fee denominator, net/actual allocation for batch payments, partial payments/refunds, exposure and ageing definitions, match-rate denominator, channel ranking, priority and multiple findings, missing evidence/ambiguous identifiers, cash scope. Record each rule, rationale and test cases; do not treat this list as settled decisions.

## Required demos and tests
ORD-00047 (MCH-018) COD money at risk; ORD-00373 (MCH-011) customer money; ORD-02186 (MCH-018) no loss/no chase; fourth case TBD with BA/PO. Merchant views/recommendations for MCH-018 and MCH-011. Validate 50 practice orders for arithmetic/date logic. Generalize across the dataset; document edge cases and actual results in README.
