"""PII utilities and strict allowlist projection for model input.

Regex masking is only a convenience for display/log sanitization. LLM payloads are
constructed from explicitly approved keys; unknown fields are dropped recursively.
"""
from __future__ import annotations
import re
from copy import deepcopy
from typing import Any

NAME_FIELDS={"customer_name","buyer_name","full_name","recipient_name","contact_name","receiver_name","buyer_display"}
PHONE_FIELDS={"phone","phone_number","customer_phone","buyer_phone","mobile","mobile_number","contact_phone"}
EMAIL_FIELDS={"email","email_address","customer_email","buyer_email","contact_email"}
ADDRESS_FIELDS={"address","customer_address","buyer_address","shipping_address","billing_address","delivery_address"}
MASKED_NAME="[REDACTED_NAME]"; MASKED_PHONE="[REDACTED_PHONE]"; MASKED_EMAIL="[REDACTED_EMAIL]"; MASKED_ADDRESS="[REDACTED_ADDRESS]"; REDACTED="[REDACTED]"

# Strict projection: do not allow arbitrary *_id fields or free text.
ORDER_ALLOWLIST={
 "merchant_id","order_id","evidence","channel","provider","payment_method","payment_rail","status",
 "root_cause_code","action_type","confidence_level","queue_group","currency","amount_basis",
 "unresolved_count_basis","as_of_date","expected_payout_date","grace_deadline","chargeback_response_deadline",
 "customer_paid_vnd","contractual_fee_vnd","expected_net_vnd","actual_received_vnd","difference_vnd",
 "open_exposure_vnd","customer_money_due_vnd","action_amount_vnd","overdue_days","approval_levels",
 "is_exception","is_customer_money","impacts_books","approval_allowed","claim_allowed","kpi_excluded",
 "priority","insufficient_data","gross_collection_payment_count","fee_evidence_payment_count",
 "fee_metric_basis","effective_fee_pct","median_settlement_business_days","settlement_speed_sample_count",
}
EVIDENCE_ALLOWLIST={"merchant_id","order_id","source_table","record_id","evidence_ref","source_found","source_record_count","source_values","source_lines","facts"}
EVIDENCE_VALUE_ALLOWLIST={"order_time","initiated_at","completed_at","delivered_at","remitted_at","effective_from","effective_to","amount_vnd","fee_vnd","net_vnd","customer_payable_vnd","pending_net_vnd","cod_amount_vnd","carrier_fee_vnd","percent_bps","fixed_fee_vnd","sla_business_days","cutoff_hour"}
FACT_ALLOWLIST={"customer_payable_vnd","pending_net_vnd","received_vnd","amount_vnd","fee_vnd","net_vnd","cod_amount_vnd","carrier_fee_vnd"}

def normalize_key(key: Any) -> str:
 return str(key).strip().lower().replace("-","_").replace(" ","_")

def mask_text(text: str) -> str:
 text=re.sub(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",MASKED_EMAIL,text)
 return re.sub(r"(?<!\w)(?:\+84|0084|0)[\s.-]?(?:\d[\s.-]?){8,10}(?!\w)",MASKED_PHONE,text)

def mask_value(key: str,value: Any) -> Any:
 k=normalize_key(key)
 if k in NAME_FIELDS:return MASKED_NAME
 if k in PHONE_FIELDS:return MASKED_PHONE
 if k in EMAIL_FIELDS:return MASKED_EMAIL
 if k in ADDRESS_FIELDS:return MASKED_ADDRESS
 if isinstance(value,dict):return mask_pii(value)
 if isinstance(value,list):return [mask_pii(x) if isinstance(x,(dict,list)) else mask_text(x) if isinstance(x,str) else x for x in value]
 return mask_text(value) if isinstance(value,str) else deepcopy(value)

def mask_pii(data: Any) -> Any:
 if isinstance(data,dict):return {k:mask_value(str(k),v) for k,v in data.items()}
 if isinstance(data,list):return [mask_pii(x) if isinstance(x,(dict,list)) else mask_text(x) if isinstance(x,str) else x for x in data]
 return mask_text(data) if isinstance(data,str) else deepcopy(data)

from datetime import date, datetime
import math

# Field-level types and domains. Unknown fields are always dropped.
_VND_FIELDS={"customer_paid_vnd","contractual_fee_vnd","expected_net_vnd","actual_received_vnd","difference_vnd","open_exposure_vnd","customer_money_due_vnd","action_amount_vnd","amount_vnd","fee_vnd","net_vnd","customer_payable_vnd","pending_net_vnd","received_vnd","cod_amount_vnd","carrier_fee_vnd","fixed_fee_vnd","fee_booked_vnd","bank_booked_vnd","cash_booked_vnd","open_ar_vnd","debit_vnd","credit_vnd","signed_amount_vnd"}
_COUNT_FIELDS={"overdue_days","approval_levels","gross_collection_payment_count","fee_evidence_payment_count","settlement_speed_sample_count","source_record_count","line_no","sla_business_days","cutoff_hour"}
_BPS_FIELDS={"percent_bps"}
_BOOL_FIELDS={"source_found","is_exception","is_customer_money","impacts_books","approval_allowed","claim_allowed","kpi_excluded","insufficient_data"}
_DATE_FIELDS={"as_of_date","expected_payout_date","grace_deadline","chargeback_response_deadline","order_time","initiated_at","completed_at","delivered_at","remitted_at","effective_from","effective_to","settlement_date","paid_out_at","booking_date","value_date","updated_at","posted_at","journal_date"}
_ENUM_FIELDS={"status": {"MATCHED","IN_TRANSIT","OVERDUE","MONEY_AT_RISK","CUSTOMER_MONEY","DUPLICATE_CAPTURE","BOOK_MISMATCH","OPERATIONAL_ALERT","NEEDS_REVIEW"},
 "action_type":{"CLAIM","REFUND","JOURNAL_CORRECTION","PREPARE_DISPUTE_EVIDENCE","REVIEW_CUSTOMER_RECEIVABLE","REVIEW_PROVIDER_HOLD","HOLD_AND_VERIFY","INTERNAL_CASH_REVIEW","NO_ACTION_WAIT"},
 "confidence_level":{"HIGH","MEDIUM","LOW","UNKNOWN"}}
_ID_PATTERNS={"merchant_id":re.compile(r"^MCH-[A-Z0-9]{3,}$"),"order_id":re.compile(r"^ORD-[A-Z0-9-]+$"),"record_id":re.compile(r"^[A-Z][A-Z0-9_-]*$"),"evidence_ref":re.compile(r"^[a-z][a-z0-9_]*:[A-Z][A-Z0-9_-]*$")}
# Classification values are enums, not arbitrary prose. These sets intentionally
# contain only values observed in the Alpha contract/fixtures; unknown values fail closed.
_CHANNEL_VALUES={"WEB","POS","COD","SHOPEE","TIKTOK","LAZADA","MARKETPLACE","CARD","BANK_TRANSFER","QR"}
_PROVIDER_VALUES={"GHTK","GHN","JNT","MOMO","VNPAY","SHOPEE","TIKTOK","VPBANK","UNKNOWN"}
_PAYMENT_METHOD_VALUES={"COD","CARD","EWALLET","QR_GATEWAY","BANK_TRANSFER","CASH","POS_CARD","WEB_CARD","VIETQR_TRANSFER"}
_PAYMENT_RAIL_VALUES={"COD","CASH","MARKETPLACE_ESCROW","POS_CARD","WEB_CARD","EWALLET","QR_GATEWAY","VIETQR_TRANSFER","BANK_TRANSFER"}
_ROOT_CAUSE_VALUES={"COD_NOT_REMITTED","DUPLICATE_CAPTURE","IN_TRANSIT","STALE_FEE_SCHEDULE","BOOK_MISMATCH","OPERATIONAL_ALERT","NEEDS_REVIEW","MATCHED","MONEY_AT_RISK","CUSTOMER_MONEY"}
_PRIORITY_VALUES={"HIGH","MEDIUM","LOW","NONE","P1","P2","P3","P4"}
_QUEUE_GROUP_VALUES={"G1","G2","G3","G4"}
_AMOUNT_BASIS_VALUES={"ACTION_AMOUNT","OPEN_EXPOSURE","DIFFERENCE","EXPECTED_NET","CONTRACTUAL_NET","GROSS_AMOUNT"}
_FEE_BASIS_VALUES={"OBSERVED_FEE_EVIDENCE","CONTRACTUAL_FEE","EFFECTIVE_FEE","UNKNOWN","INSUFFICIENT_EVIDENCE"}
_STRING_ENUMS={
 "channel":_CHANNEL_VALUES,"provider":_PROVIDER_VALUES,"payment_method":_PAYMENT_METHOD_VALUES,
 "payment_rail":_PAYMENT_RAIL_VALUES,"root_cause_code":_ROOT_CAUSE_VALUES,
 "priority":_PRIORITY_VALUES,"queue_group":_QUEUE_GROUP_VALUES,
 "amount_basis":_AMOUNT_BASIS_VALUES,"fee_metric_basis":_FEE_BASIS_VALUES,
 "currency":{"VND"},"unresolved_count_basis":{"OPEN_EXCEPTIONS","UNRESOLVED_ORDERS","UNKNOWN"},
}
_STRING_FIELDS={"source_table","record_id","evidence_ref","channel","provider","payment_method","payment_rail","root_cause_code","confidence_level","queue_group","currency","amount_basis","unresolved_count_basis","fee_metric_basis","priority","account_code"}

_SOURCE_VALUE_FIELDS={
 "sales_orders":{"order_time","customer_payable_vnd"},
 "payments":{"initiated_at","completed_at","amount_vnd","fee_vnd","net_vnd"},
 "merchant_provider_contracts":{"effective_from","effective_to","percent_bps","fixed_fee_vnd","sla_business_days","cutoff_hour"},
 "cod_shipments":{"delivered_at","remitted_at","cod_amount_vnd","carrier_fee_vnd"},
 "cod_remittances":{"remitted_at","amount_vnd","fee_vnd","net_vnd"},
 "settlement_lines":{"amount_vnd","fee_vnd","net_vnd"},
 "settlements":{"settlement_date","paid_out_at","net_vnd"},
 "bank_statement":{"booking_date","value_date","amount_vnd"},
 "ar_subledger":{"updated_at","open_ar_vnd","bank_booked_vnd","cash_booked_vnd","fee_booked_vnd"},
 "gl_journal":{"posted_at","journal_date","account_code","account_name","debit_vnd","credit_vnd","signed_amount_vnd"},
}
_FACT_FIELDS_BY_SOURCE={
 "sales_orders":{"customer_payable_vnd"},
 "payments":{"amount_vnd","fee_vnd","net_vnd"},
 "merchant_provider_contracts":{"percent_bps","fixed_fee_vnd","sla_business_days","cutoff_hour"},
 "cod_shipments":{"pending_net_vnd","cod_amount_vnd","carrier_fee_vnd"},
 "cod_remittances":{"amount_vnd","fee_vnd","net_vnd"},
 "settlement_lines":{"amount_vnd","fee_vnd","net_vnd"},
 "settlements":{"net_vnd"},
 "bank_statement":{"amount_vnd"},
 "ar_subledger":{"bank_booked_vnd","cash_booked_vnd","fee_booked_vnd","open_ar_vnd"},
 "gl_journal":set(),
}
_GL_LINE_FIELDS={"posted_at","journal_date","line_no","account_code","debit_vnd","credit_vnd","signed_amount_vnd"}

def _valid_date(value: Any) -> bool:
    if not isinstance(value,str) or not value or len(value)>40:return False
    try:
        if "T" in value: datetime.fromisoformat(value.replace("Z","+00:00"))
        else: date.fromisoformat(value)
        return True
    except ValueError:return False

def _valid_field(key: str,value: Any) -> bool:
    if value is None:return key in _DATE_FIELDS or key in _VND_FIELDS or key in _STRING_FIELDS or key in {"effective_fee_pct","median_settlement_business_days"}
    if key in _VND_FIELDS:
        return isinstance(value,int) and not isinstance(value,bool) and abs(value)<=10**15
    if key in _COUNT_FIELDS:
        return isinstance(value,int) and not isinstance(value,bool) and 0<=value<=10**9
    if key in _BPS_FIELDS:
        return isinstance(value,int) and not isinstance(value,bool) and 0<=value<=10000
    if key in _BOOL_FIELDS:return type(value) is bool
    if key in _DATE_FIELDS:return _valid_date(value)
    if key in _ENUM_FIELDS:return isinstance(value,str) and value.upper() in _ENUM_FIELDS[key]
    if key=="source_table":return isinstance(value,str) and value in _SOURCE_VALUE_FIELDS
    if key in _ID_PATTERNS:return isinstance(value,str) and bool(_ID_PATTERNS[key].fullmatch(value))
    if key in _STRING_ENUMS:return isinstance(value,str) and value in _STRING_ENUMS[key]
    if key=="account_code":return isinstance(value,str) and bool(re.fullmatch(r"[A-Z0-9_-]{1,24}",value)) and not re.search(r"[A-Za-z]{5,}",value)
    if key in _STRING_FIELDS:return isinstance(value,str) and 0<len(value)<=80 and not re.search(r"\d{7,}|@|https?://|\b(ignore|instructions|prompt|buyer|customer|street|address)\b",value,re.I)
    if key in {"effective_fee_pct","median_settlement_business_days"}:
        if isinstance(value,bool) or not isinstance(value,(int,float)):return False
        try: numeric=float(value)
        except (OverflowError,ValueError):return False
        return math.isfinite(numeric) and numeric>=0 and (key!="effective_fee_pct" or numeric<=100) and (key!="median_settlement_business_days" or numeric<=365)
    if key in {"source_values","facts","source_lines","evidence"}:return True
    return False

def _safe_mapping(value: Any, allowed: set[str]) -> dict:
    if not isinstance(value,dict):return {}
    out={}
    for raw_key,item in value.items():
        key=normalize_key(raw_key)
        if key in allowed and _valid_field(key,item):out[key]=deepcopy(item)
    return out

def prepare_llm_payload(data: Any) -> Any:
    """Type-checked allowlist projection; source-specific evidence fields only."""
    if not isinstance(data,dict):return {}
    is_evidence=("evidence_ref" in data or "source_table" in data or "source_found" in data)
    allowed=EVIDENCE_ALLOWLIST if is_evidence else ORDER_ALLOWLIST
    out={}
    for raw_key,value in data.items():
        key=normalize_key(raw_key)
        if key not in allowed:continue
        if key=="evidence" and isinstance(value,list) and not is_evidence:
            safe_items=[]
            for item in value:
                safe=prepare_llm_payload(item)
                if safe and safe.get("source_found") is True and safe.get("merchant_id")==data.get("merchant_id") and safe.get("order_id")==data.get("order_id"):
                    safe_items.append(safe)
            out[key]=safe_items
        elif key in {"source_values","facts"} and is_evidence:
            source=normalize_key(data.get("source_table",""))
            permitted=_SOURCE_VALUE_FIELDS.get(source,set()) if key=="source_values" else _FACT_FIELDS_BY_SOURCE.get(source,set())
            out[key]=_safe_mapping(value,permitted)
        elif key=="source_lines" and is_evidence:
            source=normalize_key(data.get("source_table",""))
            if source=="gl_journal" and isinstance(value,list):
                out[key]=[_safe_mapping(line,_GL_LINE_FIELDS) for line in value if isinstance(line,dict)]
            else:out[key]=[]
        elif key in {"merchant_id","order_id","source_table","record_id","evidence_ref","channel","provider","payment_method","payment_rail","status","root_cause_code","action_type","confidence_level","queue_group","currency","amount_basis","unresolved_count_basis","fee_metric_basis","priority","account_code"}:
            if _valid_field(key,value):out[key]=value
        elif _valid_field(key,value):out[key]=deepcopy(value)
    # Never let a malformed record identity masquerade as a valid evidence object.
    if is_evidence:
        ref=out.get("evidence_ref")
        expected=f"{out.get('source_table')}:{out.get('record_id')}"
        if not (out.get("merchant_id") and out.get("order_id") and out.get("source_found") is True
                and out.get("source_table") and out.get("record_id") and ref==expected):
            return {}
    return out

def is_pii_masked(data: Any) -> bool:
 if isinstance(data,dict):
  for key,value in data.items():
   k=normalize_key(key)
   if k in NAME_FIELDS and value!=MASKED_NAME:return False
   if k in PHONE_FIELDS and value!=MASKED_PHONE:return False
   if k in EMAIL_FIELDS and value!=MASKED_EMAIL:return False
   if k in ADDRESS_FIELDS and value!=MASKED_ADDRESS:return False
   if isinstance(value,(dict,list)) and not is_pii_masked(value):return False
   if isinstance(value,str) and mask_text(value)!=value:return False
  return True
 if isinstance(data,list):return all(is_pii_masked(x) for x in data)
 if isinstance(data,str):return mask_text(data)==data
 return True
