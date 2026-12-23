"""Deterministic, fail-closed channel scoring helpers based on BA RULE-23..26.

This module never invents missing metrics or VPBank prices. It ranks only channels
whose four required metrics and data/fit gates are explicitly supplied.
"""
from __future__ import annotations
from typing import Any
import math

WEIGHTS = {
    "effective_fee_pct": 0.35,
    "settlement_speed_business_days": 0.30,
    "exception_loss_rate_pct": 0.20,
    "automation_score": 0.15,
}

# RULE-26 alternatives are conditional mappings, not claims of equivalent coverage.
def vpbank_alternative(channel: dict[str, Any]) -> dict[str, Any]:
    rail = channel.get("payment_rail")
    name = str(channel.get("channel") or "").upper()
    # COD and marketplace settlement are not direct payment-rail substitutes;
    # reject them before considering even a malformed or inconsistent rail label.
    if name in {"COD", "SHOPEE", "TIKTOK", "LAZADA", "MARKETPLACE"}:
        return {"candidate": None, "status": "NO_DIRECT_EQUIVALENT_IN_SUPPLIED_SNAPSHOT",
                "condition": "Do not present a VPBank product as a direct COD/marketplace replacement."}
    if not isinstance(rail, str):
        return {"candidate": None, "status": "UNKNOWN",
                "condition": "Payment rail is missing or has an invalid type; no VPBank alternative can be assigned."}
    if rail == "VIETQR_TRANSFER":
        return {"candidate": "MerchantQR", "status": "CONDITIONAL_CANDIDATE",
                "condition": "Verify merchant eligibility, pricing, coverage and evidence integration."}
    if rail == "POS_CARD":
        return {"candidate": "POS/SmartPOS or SoftPOS", "status": "CONDITIONAL_CANDIDATE",
                "condition": "Select POS/SmartPOS vs SoftPOS only after volume, device and operating needs are confirmed."}
    if rail in {"WEB_CARD", "EWALLET", "QR_GATEWAY"}:
        return {"candidate": "EcomPay", "status": "CONDITIONAL_CANDIDATE",
                "condition": "Verify the actual payment rail and confirm EcomPay coverage, pricing and settlement terms."}
    return {"candidate": None, "status": "UNKNOWN",
            "condition": "Payment rail is not verified; no VPBank alternative can be assigned."}


def _finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except (OverflowError, ValueError):
        return False


def score_channels(channels: list[dict[str, Any]]) -> dict[str, Any]:
    """Score only candidates with all RULE-23..25 gates and metrics.

    Required explicit gates: payment_method_fit, coverage_verified, consent_valid,
    evidence_integration_verified, tco_vnd_month. Required metrics are four
    weighted values. Missing/unknown means unranked, never zero.
    """
    if not isinstance(channels, list):
        raise TypeError("channels must be a list")
    eligible, excluded = [], []
    seen_candidates=set()
    for row in channels:
        if not isinstance(row, dict):
            excluded.append({"channel": None, "reason": "INVALID_RECORD"})
            continue
        name = row.get("channel")
        candidate_id=row.get("candidate_id")
        identity=(row.get("merchant_id"), row.get("period_start"), row.get("period_end"),
                  row.get("use_case"), candidate_id if isinstance(candidate_id,str) and candidate_id else name)
        if identity in seen_candidates:
            excluded.append({"channel":name,"reason":"DUPLICATE_CHANNEL_CANDIDATE"})
            continue
        seen_candidates.add(identity)
        rail=row.get("payment_rail")
        allowed_rails={"VIETQR_TRANSFER","POS_CARD","WEB_CARD","EWALLET","QR_GATEWAY","BANK_TRANSFER","COD","CASH","MARKETPLACE_ESCROW"}
        rail_valid=isinstance(rail,str) and rail in allowed_rails
        required_gates = ("payment_method_fit", "payment_rail_verified", "coverage_verified", "consent_valid",
                          "evidence_integration_verified")
        missing_gates = [g for g in required_gates if row.get(g) is not True]
        if not rail_valid: missing_gates.append("valid_payment_rail")
        missing_metrics = [k for k in (*WEIGHTS.keys(), "tco_vnd_month", "monthly_volume_vnd")
                           if not _finite_number(row.get(k))]
        missing_context = [k for k in ("merchant_id","period_start","period_end","use_case")
                           if not isinstance(row.get(k),str) or not row.get(k)]
        from datetime import date
        for key in ("period_start","period_end"):
            try: date.fromisoformat(row.get(key,""))
            except (TypeError,ValueError):
                if key not in missing_context: missing_context.append(key+"_invalid")
        if isinstance(row.get("period_start"),str) and isinstance(row.get("period_end"),str):
            try:
                if date.fromisoformat(row["period_start"])>date.fromisoformat(row["period_end"]):
                    missing_context.append("period_order_invalid")
            except (TypeError,ValueError): pass
        if missing_gates or missing_metrics or missing_context:
            excluded.append({"channel": name, "reason": "INSUFFICIENT_DATA_GATE_OR_METRICS_OR_COHORT",
                             "missing_gates": missing_gates, "missing_metrics": missing_metrics,
                             "missing_context": missing_context,
                             "vpbank_alternative": vpbank_alternative(row)})
            continue
        if not (0 <= row["effective_fee_pct"] <= 100 and
                0 <= row["exception_loss_rate_pct"] <= 100 and
                0 <= row["settlement_speed_business_days"] <= 365 and
                row["automation_score"] in {0, 50, 100} and row["tco_vnd_month"] >= 0 and row["monthly_volume_vnd"] >= 0):
            excluded.append({"channel": name, "reason": "METRIC_OUT_OF_RANGE"})
            continue
        eligible.append(row)

    if eligible:
        cohort_keys=("merchant_id","period_start","period_end","monthly_volume_vnd","use_case")
        cohorts={tuple(row[k] for k in cohort_keys) for row in eligible}
        if len(cohorts)!=1:
            excluded.extend({"channel":row.get("channel"),"reason":"INCOMPARABLE_MERCHANT_PERIOD_VOLUME_OR_USE_CASE"} for row in eligible)
            eligible=[]
    if not eligible:
        return {"status": "NOT_RANKABLE", "ranking": [], "excluded": excluded,
                "weights": dict(WEIGHTS),
                "message": "No channel passed all evidence/data gates with all four scoring metrics and monthly TCO."}

    # Lower is better for fee, speed and exception/loss rate. Ties score 100.
    bounds = {key: (min(r[key] for r in eligible), max(r[key] for r in eligible))
              for key in ("effective_fee_pct", "settlement_speed_business_days", "exception_loss_rate_pct")}
    scored = []
    for row in eligible:
        parts = {}
        for key, (low, high) in bounds.items():
            if high == low:
                parts[key] = 100.0
            else:
                # Divide before multiplying: avoids overflow for finite inputs
                # near float max (e.g. 1e308 versus zero).
                normalized = (high - row[key]) / (high - low)
                parts[key] = 100.0 * normalized
        parts["automation_score"] = float(row["automation_score"])
        score = sum(parts[k] * weight for k, weight in WEIGHTS.items())
        if (not all(math.isfinite(v) and 0.0 <= v <= 100.0 for v in parts.values())
                or not math.isfinite(score) or not 0.0 <= score <= 100.0):
            excluded.append({"channel": row.get("channel"), "reason": "NON_FINITE_OR_OUT_OF_RANGE_SCORE"})
            continue
        scored.append({"channel": row.get("channel"), "score": round(score, 2),
                       "component_scores": {k: round(v, 2) for k, v in parts.items()},
                       "tco_vnd_month": row["tco_vnd_month"],
                       "effective_fee_pct": row["effective_fee_pct"],
                       "settlement_speed_business_days": row["settlement_speed_business_days"],
                       "exception_loss_rate_pct": row["exception_loss_rate_pct"],
                       "automation_score": row["automation_score"],
                       "vpbank_alternative": vpbank_alternative(row),
                       "decision": "REVIEW_KEEP_CHANGE_ADD_DROP_WITH_TCO_AND_COVERAGE"})
    if not scored:
        return {"status": "NOT_RANKABLE", "ranking": [], "excluded": excluded,
                "weights": dict(WEIGHTS), "message": "No channel produced a finite score in the allowed range."}
    scored.sort(key=lambda r: (-r["score"], str(r["channel"])))
    return {"status": "RANKED", "ranking": scored, "excluded": excluded,
            "weights": dict(WEIGHTS),
            "normalization": "Lower fee/speed/exception rate is better; equal values score 100; automation rubric 0/50/100.",
            "caveat": "Score is not a standalone switching decision. Review TCO, coverage, data gates and merchant needs."}
