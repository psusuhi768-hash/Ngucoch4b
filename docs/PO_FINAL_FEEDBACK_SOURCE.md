# PO Final Feedback — 14/12/2026

## 1. Four demo scenarios

- ORD-02186: IN_TRANSIT / NO_ACTION_WAIT. Display carrier GHTK – COD and source documents CTR-0210, PAY-002183, SHP-000136. Use wording “tính đến chốt ngày 02/12/2026” and “hạn ân hạn 03/12/2026”. Show a reassuring blue notice that 120,990 VND is not a loss yet; no proposal or approval. Never label this case INCOMPLETE or “Chưa đủ cơ sở để kết luận tự động”.
- ORD-00047: COD_NOT_REMITTED. CLAIM 418,460 VND, L1 only. Explain the JNT order placed on 02/09/2026 holiday, SLA starts 03/09/2026, expected payout 14/09/2026, grace ends 15/09/2026, 56 business days overdue. Preserve exact Backend evidence refs.
- ORD-00373: DUPLICATE_CAPTURE. REFUND 931,000 VND; exposure -922,807 VND; G1 Customer Money First; L2 because impacts_books=true. Explain the gross customer refund vs net payout after fees.
- ORD-01255: STALE_FEE_SCHEDULE. JOURNAL_CORRECTION 2,940 VND; exposure 0; no MoMo claim; L2. Explain 150 bps = 11,025 VND vs 110 bps = 8,085 VND, transaction date 16/10/2026, new schedule effective 15/10/2026, MoMo payout 723,975 VND.

## 2. UI wording

- Confidence has High (green), Medium (amber), Low / Insufficient Data (red/grey); do not show percentages.
- Remove “(Prototype)” from Confidence badge in Live API.
- Evidence citations appear as compact chips using exact Backend `evidence_ref` values.
- Fallback label: “Standard Rule Explanation (Verified Fallback)” / “Giải thích chuẩn từ Rule Engine”, with the explanatory note supplied by PO.

## 3. Investigator and Governance

- LLM may repeat only numbers/dates/IDs already present in Engine input; Output Validator must reject unsupported values and fall back.
- When L2 checker is not assigned, show PENDING_SECOND_APPROVER for the PENDING_L2 condition.
