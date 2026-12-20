"""Structured output contract and strict validation for AI investigation."""
from __future__ import annotations
from typing import Any

ALLOWED_STATUSES={"MATCHED","IN_TRANSIT","OVERDUE","MONEY_AT_RISK","CUSTOMER_MONEY","DUPLICATE_CAPTURE","BOOK_MISMATCH","OPERATIONAL_ALERT","NEEDS_REVIEW"}
ALLOWED_CONFIDENCE={"HIGH","MEDIUM","LOW","UNKNOWN"}
ALLOWED_RISKS={"HIGH","MEDIUM","LOW","NONE","UNKNOWN"}
ALLOWED_ACTIONS={"CLAIM","REFUND","JOURNAL_CORRECTION","PREPARE_DISPUTE_EVIDENCE","REVIEW_CUSTOMER_RECEIVABLE","REVIEW_PROVIDER_HOLD","HOLD_AND_VERIFY","INTERNAL_CASH_REVIEW","NO_ACTION_WAIT","MARK_NO_ACTION","UNKNOWN"}
INVESTIGATION_SCHEMA={"type":"object","required":["order_id","summary","order_status","root_cause_code","root_cause_explanation","root_cause_confidence","evidence_refs","customer_money_risk","recommended_actions","missing_information","investigation_status"],"additionalProperties":False,"properties":{"order_id":{"type":"string"},"summary":{"type":"string"},"order_status":{"type":"string","enum":sorted(ALLOWED_STATUSES)},"root_cause_code":{"type":["string","null"]},"root_cause_explanation":{"type":"string"},"root_cause_confidence":{"type":"string","enum":sorted(ALLOWED_CONFIDENCE)},"evidence_refs":{"type":"array","items":{"type":"string"}},"customer_money_risk":{"type":"string","enum":sorted(ALLOWED_RISKS)},"recommended_actions":{"type":"array","items":{"type":"object","required":["action","reason","evidence_refs"],"additionalProperties":False,"properties":{"action":{"type":"string","enum":sorted(ALLOWED_ACTIONS)},"reason":{"type":"string"},"evidence_refs":{"type":"array","items":{"type":"string"}}}}},"missing_information":{"type":"array","items":{"type":"string"}},"investigation_status":{"type":"string","enum":["COMPLETED","INCOMPLETE","NEEDS_REVIEW"]}}}

def validate_investigation_result(data:dict[str,Any],*,expected_order_id:str|None=None,allowed_evidence_refs:set[str]|None=None)->bool:
 if not isinstance(data,dict):raise ValueError("Investigation result must be an object.")
 required=INVESTIGATION_SCHEMA["required"]; missing=[x for x in required if x not in data]; extra=[x for x in data if x not in INVESTIGATION_SCHEMA["properties"]]
 if missing:raise ValueError(f"Missing required fields: {missing}")
 if extra:raise ValueError(f"Unexpected fields: {extra}")
 for key in ("order_id","summary","root_cause_explanation"):
  if not isinstance(data[key],str) or not data[key].strip():raise ValueError(f"{key} must be a non-empty string.")
 if expected_order_id and data["order_id"]!=expected_order_id:raise ValueError("AI order_id does not match requested order.")
 if data["root_cause_code"] is not None and not isinstance(data["root_cause_code"],str):raise ValueError("root_cause_code must be string or null.")
 for key,allowed in (("order_status",ALLOWED_STATUSES),("root_cause_confidence",ALLOWED_CONFIDENCE),("customer_money_risk",ALLOWED_RISKS),("investigation_status",{"COMPLETED","INCOMPLETE","NEEDS_REVIEW"})):
  if data[key] not in allowed:raise ValueError(f"Invalid {key}: {data[key]}")
 for key in ("evidence_refs","missing_information"):
  if not isinstance(data[key],list) or not all(isinstance(x,str) for x in data[key]):raise ValueError(f"{key} must be a list of strings.")
 if not isinstance(data["recommended_actions"],list):raise ValueError("recommended_actions must be a list.")
 for action in data["recommended_actions"]:
  if not isinstance(action,dict) or set(action)!={"action","reason","evidence_refs"}:raise ValueError("Each recommended action must contain exactly action, reason, evidence_refs.")
  if action["action"] not in ALLOWED_ACTIONS or not isinstance(action["reason"],str) or not action["reason"].strip():raise ValueError("Invalid action/reason.")
  if not isinstance(action["evidence_refs"],list) or not all(isinstance(x,str) for x in action["evidence_refs"]):raise ValueError("Invalid action evidence_refs.")
 cited=set(data["evidence_refs"])
 for action in data["recommended_actions"]:cited.update(action["evidence_refs"])
 if allowed_evidence_refs is not None and cited-allowed_evidence_refs:raise ValueError("AI cited evidence not supplied by application.")
 if data["investigation_status"]=="COMPLETED" and not data["evidence_refs"]:raise ValueError("Completed investigation requires evidence.")
 if data["investigation_status"]=="COMPLETED" and not data["recommended_actions"]:raise ValueError("Completed investigation requires a bounded action or explicit no-action decision.")
 if data["root_cause_confidence"]=="HIGH" and not data["evidence_refs"]:raise ValueError("High-confidence root cause requires evidence.")
 # Bound model-controlled text and collection sizes before anything can be considered
 # for downstream rendering. The Investigator still returns deterministic prose only.
 for key, limit in (("summary", 1200), ("root_cause_explanation", 2000)):
  if len(data[key]) > limit:
   raise ValueError(f"{key} exceeds the output contract length limit.")
 if len(data["evidence_refs"]) > 30 or len(data["missing_information"]) > 20:
  raise ValueError("Investigation output exceeds collection limits.")
 if len(set(data["evidence_refs"])) != len(data["evidence_refs"]):
  raise ValueError("Duplicate evidence references are not allowed.")
 for item in data["missing_information"]:
  if not item.strip() or len(item) > 500:
   raise ValueError("Missing-information entries must be non-empty and bounded.")
 if len(data["recommended_actions"]) > 8:
  raise ValueError("Too many recommended actions.")
 for action in data["recommended_actions"]:
  if len(action["reason"]) > 1000:
   raise ValueError("Action reason exceeds the output contract length limit.")
  if len(action["evidence_refs"]) > 30 or len(set(action["evidence_refs"])) != len(action["evidence_refs"]):
   raise ValueError("Action evidence references are duplicated or exceed the limit.")
 return True
