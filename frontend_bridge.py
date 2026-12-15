"""Untrusted browser event validation and context helpers for NICHE."""
from __future__ import annotations
import re
from typing import Any

BRIDGE_VERSION="1.0"
ALLOWED_EVENTS={"select_order","merchant_changed","session_changed","refresh_view","investigate_order","draft_state_changed",
                "export_orders_csv","export_evidence_pack","governance_action","grant_consent","withdraw_consent"}
_MERCHANT_RE=re.compile(r"^MCH-[0-9]{3}$")
_ORDER_RE=re.compile(r"^[A-Z0-9][A-Z0-9-]{2,63}$")

def normalize_bridge_event(value: Any) -> dict[str, Any] | None:
    """Validate shape only. Never treat browser-supplied identity/role as auth."""
    if not isinstance(value,dict): return None
    event_type=value.get("event_type")
    if not isinstance(event_type,str) or event_type not in ALLOWED_EVENTS: return None
    event_id=value.get("event_id")
    if not isinstance(event_id,str) or not (1<=len(event_id)<=100): return None
    if value.get("bridge_version")!=BRIDGE_VERSION: return None
    cv=value.get("context_version")
    if isinstance(cv,bool) or not isinstance(cv,int) or cv<0: return None
    result={"event_type":event_type,"event_id":event_id,"bridge_version":BRIDGE_VERSION,
            "context_version":cv}
    if event_type in {"select_order","merchant_changed","investigate_order","draft_state_changed"}:
        mid=value.get("merchant_id")
        if not isinstance(mid,str) or not _MERCHANT_RE.fullmatch(mid): return None
        result["merchant_id"]=mid
    if event_type in {"select_order","investigate_order","export_evidence_pack"}:
        oid=value.get("order_id")
        if not isinstance(oid,str) or not _ORDER_RE.fullmatch(oid): return None
        result["order_id"]=oid
    if event_type=="session_changed":
        # Session changes are initiated/validated by Python login, not browser role claims.
        return None
    if event_type in {"governance_action","grant_consent","withdraw_consent"}:
        mid=value.get("merchant_id")
        if not isinstance(mid,str) or not _MERCHANT_RE.fullmatch(mid): return None
        result["merchant_id"]=mid
        if event_type=="governance_action":
            action=value.get("action")
            if action not in {"create_proposal","submit","approve_l1","approve_l2","reject","return_revision","revise","confirm_owner","record_execution","mark_no_action"}: return None
            result["action"]=action
            for key in ("proposal_id","order_id","reason","external_ref","investigation_id"):
                val=value.get(key)
                if val is not None:
                    if not isinstance(val,str) or not val or len(val)>200: return None
                    result[key]=val
            version=value.get("expected_version")
            if version is not None:
                if isinstance(version,bool) or not isinstance(version,int) or version<1: return None
                result["expected_version"]=version
        elif event_type=="withdraw_consent":
            cid=value.get("consent_id")
            if not isinstance(cid,str) or not cid or len(cid)>200: return None
            result["consent_id"]=cid
        else:
            for key in ("consent_text_version","expiry"):
                val=value.get(key)
                if not isinstance(val,str) or not val or len(val)>100: return None
                result[key]=val
            scope=value.get("data_scope")
            if not isinstance(scope,list) or not scope or any(x not in {"VERIFIED_REVENUE","CHANNEL_DIAGNOSTICS","PAIN_POINTS"} for x in scope): return None
            result["data_scope"]=scope
    if event_type=="export_evidence_pack":
        fmt=value.get("format","json")
        if fmt not in {"json","csv"}: return None
        result["format"]=fmt
    if event_type=="draft_state_changed":
        value=value.get("has_unsaved_draft")
        if not isinstance(value,bool): return None
        result["has_unsaved_draft"]=value
    return result

def event_matches_context(event:dict[str,Any], *, merchant_id:str, context_version:int)->bool:
    return (event.get("context_version")==context_version and
            event.get("merchant_id",merchant_id)==merchant_id)
