# Channel Recommendation — Dev2 deterministic scoring boundary

Status: helper implementation aligned to BA RULE-23..26; not a Live recommendation feature and not PO-approved UI.

## Rule basis

- RULE-23: compare same merchant/period/volume/use case; payment-method fit, coverage, consent, evidence availability and eligibility are gates. Unknown stays Unknown.
- RULE-24: monthly TCO includes transaction fees by mix, fixed charges, applicable VAT, rental/maintenance, allocated integration and reconciliation operations. Do not treat withholding/refund as provider fees.
- RULE-25: score 0–100 using fee 35%, settlement speed 30%, exception/loss rate 20%, automation 15%. Lower fee/speed/exception rate is better; equal values score 100. Automation rubric: manual 0, structured file 50, verified automated reconciliation 100.
- RULE-26: VPBank alternative depends on verified rail. VIETQR/TRANSFER → MerchantQR; POS CARD → POS/SmartPOS or SoftPOS; WEB CARD/EWALLET/QR_GATEWAY → EcomPay after rail verification. COD/marketplace has no direct equivalent in the supplied snapshot.

## Implemented helper

`agent/channel_recommendations.py`:
- Requires all four scoring metrics, monthly TCO and explicit `True` for payment fit, coverage, consent and evidence integration.
- Unknown/missing fields are excluded; they are never coerced to zero.
- Scores eligible candidates using RULE-25 weights.
- Returns conditional VPBank product candidates only when rail mapping is explicit.
- Does not calculate provider fees, TCO, or assert VPBank is best.

## Not yet possible from Phase 9.1 captures

The captured channel metrics do not supply all gates, automation score, monthly TCO or verified product rail for each row. Therefore the supplied captures cannot produce a defensible ranking. The correct current result is `NOT_RANKABLE`, not an invented score.

Before enabling UI recommendation, BA/PO must provide/approve comparable TCO assumptions and source-dated VPBank product/fee/SLA facts; Dev1 must confirm whether a backend Channel Recommendation API will own this output.
