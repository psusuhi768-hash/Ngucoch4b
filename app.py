"""NICHE Dev2 Streamlit host: authenticated context + PO HTML bridge."""
from __future__ import annotations
import logging
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from frontend_bridge import normalize_bridge_event, event_matches_context
from agent.investigator import investigate_order
from agent.pii_masking import mask_text
from services.authorization import list_consents_for_authenticated_role, is_authenticated_owner
from services.data_client import (
    DataClient, DataClientError, DataAuthenticationError, DataAccessDeniedError,
    DataNotFoundError, DataValidationError
)

log=logging.getLogger("niche")
ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/".env")
component=components.declare_component("niche_po_frontend",path=str(ROOT/"frontend"))

st.set_page_config(page_title="NICHE — Revenue Assurance",page_icon="🏦",layout="wide",
                   initial_sidebar_state="expanded")
st.markdown("""<style>
[data-testid="stToolbar"],[data-testid="stDecoration"],footer{display:none}
.block-container{padding:4rem 1rem 1rem!important;max-width:100%!important}
iframe{border:0}
</style>""",unsafe_allow_html=True)

def reset_context():
    old_ids=st.session_state.get("niche_processed_event_ids",[])
    stale_ids=st.session_state.get("niche_stale_event_ids",[])
    st.session_state.niche_stale_event_ids=(stale_ids+old_ids)[-1000:]
    keys=("niche_selected_order","niche_order_data","niche_evidence","niche_ai_result",
          "niche_proposal_selection","niche_dashboard","niche_filters","niche_consent",
          "niche_pending_request_ids","niche_last_event_id","niche_event_ack_cache","niche_export_artifact","niche_rm_diagnostics",
          "niche_ai_chat","niche_ai_context","niche_proposal_data","niche_consent_data")
    for key in keys:
        st.session_state.pop(key,None)
    # Remove all tenant/order-scoped Action Drafts and previews on every context/session reset.
    for draft_key in [k for k in list(st.session_state.keys()) if str(k).startswith("niche_action_draft_")]:
        st.session_state.pop(draft_key,None)
    st.session_state.pop("niche_show_draft_preview",None)
    st.session_state.niche_export_artifact=None
    # Recreate keys consumed downstream after a context reset.
    for key in ("niche_dashboard", "niche_selected_order", "niche_order_data", "niche_evidence", "niche_ai_result"):
        st.session_state[key] = None
    st.session_state.niche_processed_event_ids=[]
    st.session_state.niche_event_ack_cache={}
    st.session_state.niche_has_unsaved_draft=False
    st.session_state.niche_bridge_ack=None
    st.session_state.niche_context_version=int(st.session_state.get("niche_context_version",0))+1

def invalidate_protected_context(exc, *, revalidate_membership=True):
    """Clear tenant-bound state consistently after auth/authorization failures."""
    code=getattr(exc,"error_code",None)
    consent_denial=code in {"CONSENT_REQUIRED","CONSENT_EXPIRED","CONSENT_WITHDRAWN"}
    client=st.session_state.get("niche_data_client")
    reset_context()  # also advances context_version so old browser events are stale
    st.session_state.niche_dashboard=None
    st.session_state.niche_order_data=None
    st.session_state.niche_evidence=None
    st.session_state.niche_ai_result=None
    st.session_state.niche_selected_order=None
    if isinstance(exc,DataAuthenticationError):
        st.session_state.niche_context=None
        st.session_state.niche_data_client=None
        st.session_state.niche_active_merchant=None
        st.session_state.niche_auth_error="Phiên đăng nhập đã hết hạn hoặc không hợp lệ. Hãy xác thực lại."
        return
    if consent_denial:
        # Consent denial is not proof that merchant membership was revoked.
        st.session_state.niche_auth_error="Backend từ chối truy cập do Consent chưa hợp lệ; dữ liệu được bảo vệ đã bị xóa khỏi giao diện."
        return
    if revalidate_membership and client is not None and st.session_state.get("niche_mode")=="api":
        try:
            fresh=client.authenticate_context()
            grants={m.get("merchant_id") for m in fresh.get("merchants",[]) if m.get("merchant_id")}
            st.session_state.niche_context=fresh
            if st.session_state.get("niche_active_merchant") not in grants:
                st.session_state.niche_active_merchant=None
                st.session_state.niche_auth_error="Quyền truy cập merchant đã thay đổi. Hãy chọn merchant được cấp quyền mới."
            else:
                st.session_state.niche_auth_error="Backend từ chối request (403). Quyền đã được xác minh lại; dữ liệu cũ đã bị xóa."
        except DataClientError:
            st.session_state.niche_context=None
            st.session_state.niche_data_client=None
            st.session_state.niche_active_merchant=None
            st.session_state.niche_auth_error="Không thể xác minh lại quyền truy cập. Hãy kết nối lại session."

for key,default in {
    "niche_mode":"mock","niche_token":"","niche_context":None,"niche_active_merchant":None,
    "niche_context_version":1,"niche_bridge_ack":None,"niche_last_event_id":None,
    "niche_processed_event_ids":[],"niche_stale_event_ids":[],"niche_event_ack_cache":{},"niche_order_data":None,"niche_evidence":None,
    "niche_selected_order":None,"niche_dashboard":None,"niche_data_client":None,
    "niche_auth_error":None,"niche_has_unsaved_draft":False
}.items():
    if key not in st.session_state: st.session_state[key]=default

with st.expander("NICHE - Integration Controls", expanded=True):
    st.title("NICHE · Integration")
    mode=st.radio("Data mode",["mock","api"],index=0 if st.session_state.niche_mode=="mock" else 1,
                  format_func=lambda x:"Mock Preview" if x=="mock" else "Live API")
    if mode!=st.session_state.niche_mode and st.session_state.niche_has_unsaved_draft:
        st.warning("Có bản nháp chưa lưu. Hãy lưu hoặc hủy bản nháp trước khi đổi Mock/Live mode.")
        mode=st.session_state.niche_mode
    if mode!=st.session_state.niche_mode:
        st.session_state.niche_mode=mode
        st.session_state.niche_context=None
        st.session_state.niche_active_merchant=None
        st.session_state.niche_data_client=None
        reset_context()
    if mode=="api":
        token=st.text_input("Backend Bearer token",type="password",
                            value=st.session_state.niche_token,
                            help="Stored in Streamlit server session only; never sent to the HTML component.")
        if token!=st.session_state.niche_token and st.session_state.niche_has_unsaved_draft:
            st.warning("Có bản nháp chưa lưu. Hãy lưu hoặc hủy bản nháp trước khi đổi session.")
            token=st.session_state.niche_token
        if token!=st.session_state.niche_token:
            st.session_state.niche_token=token
            st.session_state.niche_context=None
            st.session_state.niche_active_merchant=None
            st.session_state.niche_data_client=None
            reset_context()
    else:
        st.caption("Mock Preview uses only the captured synthetic fixtures. It does not authenticate a real user.")
    connect=st.button("Connect / refresh session",use_container_width=True)
    if connect and st.session_state.niche_has_unsaved_draft:
        st.warning("Có bản nháp chưa lưu. Hãy lưu hoặc hủy bản nháp trước khi refresh session.")
        connect=False
    if connect and st.session_state.niche_context is not None:
        # Explicit session refresh invalidates every prior tenant-bound UI artifact.
        st.session_state.niche_context=None
        st.session_state.niche_active_merchant=None
        reset_context()
    if connect or st.session_state.niche_context is None:
        try:
            if mode=="api" and not st.session_state.niche_token:
                st.session_state.niche_auth_error="Enter a backend Bearer token to establish a Live session."
            else:
                client=DataClient(mode=mode,bearer_token=st.session_state.niche_token or None,
                                  timeout=float(__import__("os").getenv("API_TIMEOUT_SECONDS","20")))
                context=client.authenticate_context()
                st.session_state.niche_data_client=client
                st.session_state.niche_context=context
                grants=context.get("merchants",[])
                allowed=[m.get("merchant_id") for m in grants if m.get("merchant_id")]
                if st.session_state.niche_active_merchant not in allowed:
                    # Mock Preview fixtures and the demo frontend are scoped to MCH-018.
                    # Keep Live API selection strictly grant-driven; only choose this
                    # deterministic demo tenant in Mock mode when it is available.
                    preferred_mock_merchant="MCH-018"
                    if mode=="mock" and preferred_mock_merchant in allowed:
                        st.session_state.niche_active_merchant=preferred_mock_merchant
                    else:
                        st.session_state.niche_active_merchant=allowed[0] if allowed else None
                    reset_context()
                st.session_state.niche_auth_error=None
        except Exception as exc:
            st.session_state.niche_context=None
            st.session_state.niche_data_client=None
            st.session_state.niche_auth_error=f"{type(exc).__name__}: {exc}"
    if st.session_state.niche_auth_error:
        st.error(st.session_state.niche_auth_error)
    context=st.session_state.niche_context
    if context:
        st.success("Mock session ready" if mode=="mock" else "Live session authenticated")
        st.write("Actor:",context.get("display_name") or context.get("user_id"))
        grants=context.get("merchants",[])
        ids=[m.get("merchant_id") for m in grants if m.get("merchant_id")]
        if ids:
            labels={m.get("merchant_id"):f'{m.get("merchant_name",m.get("merchant_id"))} · {m.get("merchant_id")}' for m in grants}
            selected=st.selectbox("Authorized merchant",ids,
                                  index=ids.index(st.session_state.niche_active_merchant) if st.session_state.niche_active_merchant in ids else 0,
                                  format_func=lambda x:labels.get(x,x))
            if selected!=st.session_state.niche_active_merchant:
                if st.session_state.niche_has_unsaved_draft:
                    st.warning("Có bản nháp chưa lưu. Hãy lưu hoặc hủy bản nháp trước khi đổi merchant.")
                else:
                    st.session_state.niche_active_merchant=selected
                    reset_context()
                    st.session_state.niche_order_data=None
                    st.session_state.niche_evidence=None
                    st.rerun()
            st.caption("Role is derived from authenticated merchant grant; browser role switcher is disabled.")
        elif context.get("context_type")=="RM_READ_ONLY":
            st.info("RM read-only context: no merchant membership is assigned. Only Backend-authorized diagnostics are available.")
            rm_mid=st.text_input("Merchant scope for diagnostics",value="MCH-018",key="niche_rm_target_merchant")
            rm_scope=st.selectbox("Diagnostics scope",["VERIFIED_REVENUE","CHANNEL_DIAGNOSTICS"],key="niche_rm_scope")
            if st.button("Load RM diagnostics",use_container_width=True):
                try:
                    st.session_state.niche_rm_diagnostics=st.session_state.niche_data_client.get_rm_diagnostics(rm_mid.strip(),rm_scope)
                    st.session_state.niche_auth_error=None
                except DataClientError as exc:
                    st.session_state.niche_rm_diagnostics=None
                    st.session_state.niche_auth_error=f"RM diagnostics blocked: {type(exc).__name__}: {exc}"
            if st.session_state.get("niche_rm_diagnostics") is not None:
                st.json(st.session_state.niche_rm_diagnostics)
    # External AI Consent is a separate owner-only control. It is hidden by
    # default and appears only after PO/privacy/security approval enables the UI.
    import os
    if (mode == "api" and context and is_authenticated_owner(context, st.session_state.get("niche_active_merchant"))
            and os.getenv("NICHE_EXTERNAL_AI_CONSENT_UI_ENABLED", "false").strip().lower() in {"1", "true", "yes"}):
        from datetime import datetime, date, time, timedelta, timezone
        mid=st.session_state.get("niche_active_merchant")
        client=st.session_state.get("niche_data_client")
        with st.expander("External AI Processing Consent · OWNER", expanded=False):
            st.warning("Separate opt-in for AI-assisted investigation. This is not RM Consent. Provider: TokenHarbor · Model: claude-fable-5.2 · Recipient: https://tokenharbor.ai/v1/chat/completions")
            st.caption("Purpose: AI_ASSISTED_INVESTIGATION · Scope: EXTERNAL_AI_PROCESSING · Terms: external-ai-v1-2026-12-20")
            try:
                rows=client.list_external_ai_consents(mid)
                st.write("Backend External AI Consent records")
                st.json(rows)
            except DataClientError as exc:
                st.error(f"Could not load External AI Consent: {exc}")
                rows=[]
            with st.form("niche_external_ai_consent_grant"):
                explicit_opt_in=st.checkbox("I explicitly opt in to sending minimized, masked investigation data to the stated provider/model/recipient under the displayed terms.")
                expiry_day=st.date_input("Consent expiry date",value=date.today()+timedelta(days=1),min_value=date.today())
                expiry_clock=st.time_input("Consent expiry time",value=time(18,0))
                grant_clicked=st.form_submit_button("Grant External AI Consent")
            if grant_clicked:
                if not explicit_opt_in:
                    st.error("Explicit opt-in is required; no consent was sent.")
                else:
                    expiry_value=datetime.combine(expiry_day,expiry_clock).replace(tzinfo=timezone(timedelta(hours=7))).isoformat()
                    try:
                        client.grant_external_ai_consent(mid,expiry=expiry_value)
                        st.success("External AI Consent grant recorded by Backend.")
                        st.rerun()
                    except DataClientError as exc:
                        st.error(f"Backend refused External AI Consent grant: {exc}")
            active_rows=[r for r in rows if isinstance(r,dict) and r.get("status")=="GRANTED" and r.get("consent_id")]
            if active_rows:
                consent_id=st.selectbox("Granted External AI Consent to withdraw",[r["consent_id"] for r in active_rows])
                if st.button("Withdraw External AI Consent",key="niche_external_ai_withdraw"):
                    try:
                        client.withdraw_external_ai_consent(mid,consent_id)
                        st.success("External AI Consent withdrawn.")
                        st.rerun()
                    except DataClientError as exc:
                        st.error(f"Consent withdrawal failed: {exc}")
    st.divider()
    st.caption("Bearer token remains server-side. Live errors never fall back to Mock.")

def mode_is_live(client):
    return getattr(client,"mode",None)=="api"

def live_llm_allowed_for_merchant(merchant_id: str, order_id: str) -> bool:
    """Check local fail-closed switches and authenticated merchant ownership.

    Backend authorization requires the exact EXTERNAL_AI_PROCESSING data scope.

    Backend /authorize is deliberately not cached here; it runs inside the
    provider callback immediately before each actual LLM request.
    """
    import os
    if st.session_state.get("niche_mode") != "api": return False
    if os.getenv("ENABLE_LIVE_LLM", "false").strip().lower() not in {"1", "true", "yes"}: return False
    if os.getenv("LLM_DATA_PROCESSING_CONSENT", "false").strip().lower() not in {"1", "true", "yes"}: return False
    context = st.session_state.get("niche_context") or {}
    client = st.session_state.get("niche_data_client")
    return bool(order_id and client is not None and is_authenticated_owner(context, merchant_id))


def authorized_external_ai_call(merchant_id: str, order_id: str):
    """Return a provider callback that performs a fresh order-scoped preflight."""
    from agent.llm_experiment import call_llm
    client = st.session_state.get("niche_data_client")
    def _call(prompt: str) -> str:
        # Re-check current session, merchant grant and local switches immediately before every provider call.
        if st.session_state.get("niche_mode") != "api":
            raise RuntimeError("External AI is unavailable outside Live API mode.")
        if st.session_state.get("niche_active_merchant") != merchant_id:
            raise RuntimeError("External AI merchant context changed; provider call blocked.")
        if not live_llm_allowed_for_merchant(merchant_id, order_id):
            raise RuntimeError("External AI local consent gate is closed.")
        # Backend authorization is fresh and order-scoped; no prompt leaves before it passes.
        from agent.provider_boundary import invoke_authorized_provider
        return invoke_authorized_provider(
            merchant_id=merchant_id, order_id=order_id,
            current_merchant=st.session_state.get("niche_active_merchant"),
            local_gate=live_llm_allowed_for_merchant(merchant_id, order_id),
            authorize=lambda mid, oid: client.authorize_external_ai(mid, oid),
            provider=lambda text, _authorization: call_llm(text, _authorization=_authorization), prompt=prompt)

    return _call


def invalidate_ai_artifacts(*, keep_order=False):
    """Invalidate every derived AI/draft/export artifact after failed refresh or validation."""
    from agent.artifact_lifecycle import invalidate_ai_artifacts as invalidate
    invalidate(st.session_state, keep_order=keep_order)


def process_event(raw):
    event=normalize_bridge_event(raw)
    if event is None:
        raw_id=raw.get("event_id") if isinstance(raw,dict) else None
        return {"event_id":raw_id if isinstance(raw_id,str) else "invalid",
                "status":"ERROR","message":"Malformed or unsupported bridge event."}
    if event["event_id"] in st.session_state.niche_stale_event_ids:
        current_ack=st.session_state.niche_bridge_ack
        if current_ack and current_ack.get("event_id")==event["event_id"]:
            return current_ack
        return {"event_id":event["event_id"],"status":"RECEIVED",
                "message":"Previously handled event from an older context was ignored."}
    if event["context_version"]!=st.session_state.niche_context_version:
        return {"event_id":event["event_id"],"status":"ERROR","message":"Stale event rejected; context has changed."}
    processed=st.session_state.niche_processed_event_ids
    if event["event_id"] in processed:
        return st.session_state.niche_event_ack_cache.get(
            event["event_id"],
            {"event_id":event["event_id"],"status":"RECEIVED","message":"Duplicate event ignored."}
        )
    # Keep a bounded idempotency cache per active context.
    st.session_state.niche_processed_event_ids=(processed+[event["event_id"]])[-500:]
    if not st.session_state.niche_context or not st.session_state.niche_data_client:
        return {"event_id":event["event_id"],"status":"ERROR","message":"No authenticated application context."}
    active=st.session_state.niche_active_merchant
    if event["event_type"]=="draft_state_changed":
        if event.get("merchant_id")!=active:
            return {"event_id":event["event_id"],"status":"ERROR","message":"Draft event merchant does not match active context."}
        st.session_state.niche_has_unsaved_draft=event["has_unsaved_draft"]
        return {"event_id":event["event_id"],"status":"SUCCESS","message":"Draft state updated."}
    if event["event_type"]=="merchant_changed":
        if st.session_state.niche_has_unsaved_draft:
            return {"event_id":event["event_id"],"status":"ERROR","message":"Unsaved draft detected. Save or cancel it before switching merchant."}
        granted={m.get("merchant_id") for m in st.session_state.niche_context.get("merchants",[])}
        if event["merchant_id"] not in granted:
            return {"event_id":event["event_id"],"status":"ERROR","message":"Merchant is not granted to this session."}
        st.session_state.niche_active_merchant=event["merchant_id"]
        reset_context()
        return {"event_id":event["event_id"],"status":"SUCCESS","message":"Merchant context changed; prior tenant data cleared."}
    if not event_matches_context(event,merchant_id=active,context_version=st.session_state.niche_context_version):
        return {"event_id":event["event_id"],"status":"ERROR","message":"Event merchant/context does not match active session."}
    client=st.session_state.niche_data_client
    try:
        if event["event_type"]=="select_order":
            # Clear prior-order material before any fetch; failures cannot leave stale AI/evidence visible.
            for key in ("niche_ai_result","niche_evidence","niche_order_data","niche_proposal_selection"):
                st.session_state[key]=None
            for draft_key in [k for k in list(st.session_state.keys()) if str(k).startswith("niche_action_draft_")]:
                st.session_state.pop(draft_key,None)
            st.session_state.pop("niche_show_draft_preview",None)
            st.session_state.niche_has_unsaved_draft=False
            # Invalidate every prior Action Draft and any preview/export state before fetching a new order.
            for draft_key in [k for k in list(st.session_state.keys()) if str(k).startswith("niche_action_draft_")]:
                st.session_state.pop(draft_key,None)
            st.session_state.pop("niche_show_draft_preview",None)
            st.session_state.niche_has_unsaved_draft=False
            st.session_state.niche_selected_order={"merchant_id":active,"order_id":event["order_id"]}
            order=client.get_order(active,event["order_id"])
            evidence=client.get_order_evidence(active,event["order_id"])
            st.session_state.niche_selected_order={"merchant_id":active,"order_id":event["order_id"]}
            st.session_state.niche_order_data=order
            st.session_state.niche_evidence=evidence
            return {"event_id":event["event_id"],"status":"SUCCESS","message":f"Fetched {event['order_id']} and {len(evidence)} evidence records."}
        if event["event_type"]=="refresh_view":
            # A refresh invalidates all derived AI artifacts before network I/O.
            invalidate_ai_artifacts(keep_order=False)
            st.session_state.niche_dashboard=None
            st.session_state.niche_dashboard={
                "summary":client.get_merchant_summary(active),
                "channels":client.get_merchant_channels(active),
                "orders":client.list_orders(active),
                "exceptions":client.list_exceptions(active),
                "watchlist":client.list_watchlist(active),
                "manual_review":client.list_manual_review(active),
                "cash_alerts":client.list_cash_alerts(active),
                "channel_recommendations":client.get_channel_recommendations(active) if mode_is_live(client) else [],
                "proposals":client.list_proposals(active),
                "consents":list_consents_for_authenticated_role(client, mode=st.session_state.niche_mode, context=st.session_state.niche_context, merchant_id=active),
                "audit":client.list_audit(active) if mode_is_live(client) else [],
            }
            return {"event_id":event["event_id"],"status":"SUCCESS","message":"Read views refreshed from selected data mode."}
        if event["event_type"]=="investigate_order":
            # A new investigation supersedes every prior order's AI/evidence context.
            for key in ("niche_ai_result","niche_evidence","niche_order_data","niche_proposal_selection"):
                st.session_state[key]=None
            # Invalidate every prior Action Draft and any preview/export state before fetching a new order.
            for draft_key in [k for k in list(st.session_state.keys()) if str(k).startswith("niche_action_draft_")]:
                st.session_state.pop(draft_key,None)
            st.session_state.pop("niche_show_draft_preview",None)
            st.session_state.niche_has_unsaved_draft=False
            st.session_state.niche_selected_order={"merchant_id":active,"order_id":event["order_id"]}
            order=client.get_order(active,event["order_id"])
            evidence=client.get_order_evidence(active,event["order_id"])
            # Backend remains authoritative for persisted investigation identity.
            # The local Agent only drafts a validated explanation; it cannot change
            # Backend facts/actions or execute a financial operation.
            backend_investigation = client.create_investigation(active,event["order_id"]) if mode_is_live(client) else {}
            llm_approved = live_llm_allowed_for_merchant(active, event["order_id"])
            if llm_approved:
                result=investigate_order(order,evidence,llm_call=authorized_external_ai_call(active,event["order_id"]))
            else:
                from agent.llm_experiment import LLMError
                result=investigate_order(order,evidence,llm_call=lambda _prompt: (_ for _ in ()).throw(
                    LLMError("Live LLM is disabled or external-processing consent is not approved.")
                ))
            if backend_investigation:
                result["investigation_id"]=backend_investigation.get("investigation_id")
                result["backend_investigation_status"]=backend_investigation.get("status")
            st.session_state.niche_selected_order={"merchant_id":active,"order_id":event["order_id"]}
            st.session_state.niche_order_data=order
            st.session_state.niche_evidence=evidence
            st.session_state.niche_ai_result=result
            return {"event_id":event["event_id"],"status":"SUCCESS",
                    "message":f"Investigation completed with status {result.get('investigation_status','UNKNOWN')}."}
        if event["event_type"]=="governance_action":
            if not mode_is_live(client): raise DataValidationError("Governance actions are disabled in Mock Preview.")
            action=event["action"]
            if action=="create_proposal":
                order_id=event.get("order_id")
                prior=st.session_state.get("niche_ai_result") or {}
                if prior.get("order_id")==order_id and prior.get("investigation_id"):
                    investigation_id=prior["investigation_id"]
                else:
                    inv=client.create_investigation(active,order_id)
                    investigation_id=inv.get("investigation_id")
                result=client.create_proposal(active,order_id,"RULE_ACTION",investigation_id)
            elif action=="mark_no_action":
                result=client.create_proposal(active,event["order_id"],"MARK_NO_ACTION",reason=event.get("reason"))
            else:
                proposal_id=event.get("proposal_id")
                if not proposal_id: raise DataValidationError("A selected Backend proposal_id is required.")
                version=event.get("expected_version")
                if action=="submit": result=client.proposal_command(active,proposal_id,"submit",version)
                elif action in {"approve_l1","approve_l2"}: result=client.proposal_command(active,proposal_id,"approvals",version,approval_level=1 if action=="approve_l1" else 2)
                elif action=="reject": result=client.proposal_command(active,proposal_id,"reject",version,reason=event.get("reason") or "Rejected by authorized reviewer")
                elif action=="return_revision": result=client.proposal_command(active,proposal_id,"return-for-revision",version,reason=event.get("reason") or "Returned for additional review")
                elif action=="revise": result=client.proposal_command(active,proposal_id,"revise",version,reason=event.get("reason") or "Revised after evidence review")
                elif action=="confirm_owner": result=client.proposal_command(active,proposal_id,"confirm-owner",version)
                elif action=="record_execution":
                    external_ref=event.get("external_ref")
                    if not external_ref: raise DataValidationError("Manual execution requires an externally recorded reference; no payment is initiated by NICHE.")
                    from datetime import datetime, timezone
                    result=client.proposal_command(active,proposal_id,"manual-execution",version,external_ref=external_ref,executed_at=datetime.now(timezone.utc).isoformat())
                else: raise DataValidationError("Unsupported Governance action.")
            # Refresh server-owned proposal, consent and audit state after every write.
            st.session_state.niche_dashboard["proposals"]=client.list_proposals(active)
            st.session_state.niche_dashboard["audit"]=client.list_audit(active)
            return {"event_id":event["event_id"],"status":"SUCCESS","message":f"Backend accepted {action}; proposal state and audit refreshed."}
        if event["event_type"]=="grant_consent":
            if not mode_is_live(client): raise DataValidationError("Consent writes are disabled in Mock Preview.")
            if not is_authenticated_owner(st.session_state.niche_context, active):
                return {"event_id":event["event_id"],"status":"ERROR","message":"Consent grant requires an authenticated OWNER merchant grant."}
            result=client.grant_consent(active,consent_text_version=event["consent_text_version"],data_scope=event["data_scope"],expiry=event["expiry"])
            st.session_state.niche_dashboard["consents"]=client.list_consents(active)
            st.session_state.niche_dashboard["audit"]=client.list_audit(active)
            return {"event_id":event["event_id"],"status":"SUCCESS","message":"Backend consent grant recorded; consent and audit refreshed."}
        if event["event_type"]=="withdraw_consent":
            if not mode_is_live(client): raise DataValidationError("Consent writes are disabled in Mock Preview.")
            if not is_authenticated_owner(st.session_state.niche_context, active):
                return {"event_id":event["event_id"],"status":"ERROR","message":"Consent withdrawal requires an authenticated OWNER merchant grant."}
            client.withdraw_consent(active,event["consent_id"])
            st.session_state.niche_dashboard["consents"]=client.list_consents(active)
            st.session_state.niche_dashboard["audit"]=client.list_audit(active)
            return {"event_id":event["event_id"],"status":"SUCCESS","message":"Backend consent withdrawal recorded; consent and audit refreshed."}
        if event["event_type"]=="export_orders_csv":
            artifact=client.export_orders_csv(active)
            if artifact.get("kind")=="json":
                import json
                content=json.dumps(artifact.get("data"),ensure_ascii=False,indent=2).encode("utf-8")
                filename=artifact.get("filename") or f"{active}_orders_export.json"
                mime="application/json"
            else:
                content=artifact["content"]
                filename=artifact.get("filename") or f"{active}_orders_export.csv"
                mime=artifact.get("content_type") or "text/csv"
            st.session_state.niche_export_artifact={"content":content,"filename":filename,"mime":mime,
                                                    "label":"Order CSV export"}
            return {"event_id":event["event_id"],"status":"SUCCESS","message":"Export created by Backend. Use the download control in Streamlit."}
        if event["event_type"]=="export_evidence_pack":
            order_id=event["order_id"]
            proposals=client.list_proposals(active)
            proposal=next((p for p in proposals if p.get("order_id")==order_id),None)
            if not proposal:
                raise DataNotFoundError(f"No Backend proposal exists for order {order_id}; Evidence Pack is unavailable.")
            if proposal.get("can_export_evidence") is not True:
                raise DataAccessDeniedError("Backend proposal capability can_export_evidence is not true.")
            version=proposal.get("proposal_version")
            if not isinstance(version,int) or isinstance(version,bool):
                raise DataValidationError("Proposal version is unavailable; Evidence Pack export is blocked.")
            artifact=client.export_evidence_pack(active,proposal.get("proposal_id"),version,event.get("format","json"))
            if artifact.get("kind")=="json":
                import json
                content=json.dumps(artifact.get("data"),ensure_ascii=False,indent=2).encode("utf-8")
                filename=artifact.get("filename") or f"{order_id}_evidence_pack.json"
                mime="application/json"
            else:
                content=artifact["content"]
                filename=artifact.get("filename") or f"{order_id}_evidence_pack.csv"
                mime=artifact.get("content_type") or "text/csv"
            st.session_state.niche_export_artifact={"content":content,"filename":filename,"mime":mime,
                                                    "label":"Evidence Pack export"}
            return {"event_id":event["event_id"],"status":"SUCCESS","message":"Evidence Pack created by Backend. Use the download control in Streamlit."}
    except Exception as exc:
        if event.get("event_type") in {"refresh_view", "investigate_order", "select_order"}:
            invalidate_ai_artifacts(keep_order=False)
            st.session_state.niche_dashboard = None if event.get("event_type") == "refresh_view" else st.session_state.get("niche_dashboard")
        if isinstance(exc,DataClientError) and isinstance(exc,(DataAuthenticationError,DataAccessDeniedError)):
            invalidate_protected_context(exc)
        return {"event_id":event["event_id"],"status":"ERROR","message":f"{type(exc).__name__}: {exc}"}
    return {"event_id":event["event_id"],"status":"ERROR","message":"Event has no handler."}

# Initial read snapshot; explicit, no mode fallback.
if st.session_state.niche_context and st.session_state.niche_active_merchant and st.session_state.niche_dashboard is None:
    try:
        c=st.session_state.niche_data_client
        mid=st.session_state.niche_active_merchant
        st.session_state.niche_dashboard={
            "summary":c.get_merchant_summary(mid),"channels":c.get_merchant_channels(mid),
            "orders":c.list_orders(mid),"exceptions":c.list_exceptions(mid),
            "watchlist":c.list_watchlist(mid),"manual_review":c.list_manual_review(mid),
            "cash_alerts":c.list_cash_alerts(mid),
            "channel_recommendations":c.get_channel_recommendations(mid) if mode_is_live(c) else [],
            "proposals":c.list_proposals(mid),
            "consents":list_consents_for_authenticated_role(c, mode=st.session_state.niche_mode, context=st.session_state.niche_context, merchant_id=mid),
            "audit":c.list_audit(mid) if mode_is_live(c) else [],
        }
    except DataClientError as exc:
        st.session_state.niche_auth_error=f"Read API error: {type(exc).__name__}: {exc}"
        if isinstance(exc,(DataAuthenticationError,DataAccessDeniedError)):
            invalidate_protected_context(exc)

def _safe_ui_record(value):
    """Remove known identity/account fields and mask obvious contact data before browser transfer."""
    blocked={"buyer_display","buyer","customer","customer_name","buyer_name","full_name","recipient_name",
             "contact_name","buyer_email","customer_email","email","email_address","buyer_phone",
             "customer_phone","phone","phone_number","mobile","buyer_address","customer_address",
             "address","shipping_address","billing_address","delivery_address","raw_buyer_pii",
             "account_name","account_number","account_id","bank_account_id","card_number",
             "national_id","tax_id"}
    if isinstance(value,dict):
        return {k:_safe_ui_record(v) for k,v in value.items() if str(k).strip().lower().replace("-","_").replace(" ","_") not in blocked}
    if isinstance(value,list): return [_safe_ui_record(v) for v in value]
    if isinstance(value,str): return mask_text(value)
    return value

ui_payload={"mode":st.session_state.niche_mode,
            "merchant_id":st.session_state.niche_active_merchant,
            "dashboard":_safe_ui_record(st.session_state.niche_dashboard),
            "order":_safe_ui_record(st.session_state.niche_order_data),
            "evidence":_safe_ui_record(st.session_state.niche_evidence),
            "investigation":_safe_ui_record(st.session_state.get("niche_ai_result"))}

ctx=st.session_state.niche_context or {}
grants=ctx.get("merchants",[])
grant=next((m for m in grants if m.get("merchant_id")==st.session_state.niche_active_merchant),{})
component_value=component(
    bridge_config={
        "mode":st.session_state.niche_mode,
        "context_version":st.session_state.niche_context_version,
        "merchant_id":st.session_state.niche_active_merchant,
        "role":grant.get("role") or ctx.get("role"),
        "actor_user_id":ctx.get("user_id"),
        "actor_display_name":ctx.get("display_name"),
        "merchant_name":grant.get("merchant_name"),
        "ui_payload":ui_payload,
        "snapshot_label":(
            "Mock Preview · synthetic captured fixtures loaded from Data Client; no live authorization"
            if st.session_state.niche_mode=="mock" else
            ("Live API mode — NOT AUTHENTICATED; protected values are unavailable" if not st.session_state.niche_context
             else "Live API session authenticated · backend data is authoritative")
        ),
    },
    bridge_ack=st.session_state.niche_bridge_ack,
    key="niche-po-frontend",
)
if component_value is not None:
    previous_ack=st.session_state.niche_bridge_ack
    ack=process_event(component_value)
    ack["context_version"]=st.session_state.niche_context_version
    st.session_state.niche_event_ack_cache[ack["event_id"]]=ack
    # Keep the acknowledgement cache bounded alongside processed event IDs.
    if len(st.session_state.niche_event_ack_cache)>500:
        oldest=list(st.session_state.niche_event_ack_cache)[:-500]
        for event_id in oldest: st.session_state.niche_event_ack_cache.pop(event_id,None)
    st.session_state.niche_bridge_ack=ack
    # Rerun only when the acknowledgement/context changed; persistent component
    # values are deduplicated without causing an infinite rerun loop.
    if ack!=previous_ack:
        st.rerun()

# Human-in-the-Loop explanation and Action Draft. This is a local review artifact only:
# it never submits a claim/refund/journal entry or changes Backend-authoritative action fields.
if st.session_state.get("niche_ai_result"):
    import json
    from datetime import datetime, timezone
    ai_result=st.session_state.niche_ai_result
    order=st.session_state.get("niche_order_data") or {}
    st.divider()
    st.subheader("AI explanation & Human-in-the-Loop Action Draft")
    source=ai_result.get("explanation_source","STANDARD_RULE_EXPLANATION_VERIFIED_FALLBACK")
    if source=="LIVE_LLM_VALIDATED_EXPLANATION":
        st.success("Validated Live LLM explanation · Backend facts and action remain authoritative.")
    else:
        st.info("Deterministic explanation · Live LLM disabled, not approved, or safely fell back.")
    st.write("**Summary**")
    st.write(ai_result.get("summary",""))
    st.write("**Root cause explanation**")
    st.write(ai_result.get("root_cause_explanation",""))
    st.write("**Backend action (read-only)**")
    actions=ai_result.get("recommended_actions",[])
    if actions:
        for item in actions:
            st.write(f"- **{item.get('action')}** — {item.get('reason')}")
    else:
        st.warning("No action is available. Human review is required.")
    st.caption("AI cannot execute transactions. Editing this draft does not change Backend status, amount, root cause, evidence or action.")
    if str(order.get("payment_method") or order.get("channel") or "").upper() == "CASH" or order.get("actual_received_vnd") is not None:
        st.markdown("**CASH Order Detail**")
        st.write("Review reason:", order.get("review_reason") or "N/A")
        st.write("Confidence reason:", order.get("confidence_reason") or "N/A")
        st.write("Actual received (VND):", order.get("actual_received_vnd") if order.get("actual_received_vnd") is not None else "N/A")
        st.write("Payout date:", order.get("payout_date") or "N/A (cash orders do not have a bank payout date)")
    if str(order.get("action_type") or "").upper() == "NO_ACTION_WAIT":
        st.info("NO_ACTION_WAIT — no financial Action Draft is created or exportable for this order.")
    else:
      draft_key=f"niche_action_draft_{st.session_state.get('niche_context_version',0)}_{ai_result.get('order_id','')}"
      draft=st.session_state.get(draft_key)
      if not isinstance(draft,dict):
          draft={
              "merchant_id":st.session_state.get("niche_active_merchant"),
              "order_id":ai_result.get("order_id"),
              "summary":__import__("agent.action_draft",fromlist=["canonical_explanation"]).canonical_explanation(order)[0],
              "root_cause_explanation":__import__("agent.action_draft",fromlist=["canonical_explanation"]).canonical_explanation(order)[1],
              "draft_type":"AI_ACTION_DRAFT",
              "backend_action":actions[0].get("action") if actions else None,
              "action_reason":__import__("agent.action_draft",fromlist=["canonical_action_reason"]).canonical_action_reason(order),
              "action_amount_vnd":order.get("action_amount_vnd"),
              "currency":"VND",
              "confidence_level":order.get("confidence_level"),
              "root_cause_code":order.get("root_cause_code"),
              "backend_status":order.get("status"),
              "approval_allowed":order.get("approval_allowed"),
              "insufficient_data":order.get("insufficient_data"),
              "kpi_excluded":order.get("kpi_excluded",False),
              "evidence_refs":list(ai_result.get("evidence_refs",[])),
              "draft_status":"DRAFT",
              "created_at":datetime.now(timezone.utc).isoformat()
          }
          st.session_state[draft_key]=draft
      with st.form("niche_action_draft_editor",clear_on_submit=False):
          edited_summary=st.text_area("Edit explanation",value=draft.get("summary",""),max_chars=1200)
          edited_root=st.text_area("Edit root-cause explanation",value=draft.get("root_cause_explanation",""),max_chars=2000)
          submitted=st.form_submit_button("Save draft edits")
      if submitted:
          from agent.action_draft import validate_human_draft
          candidate={**draft,"summary":edited_summary,"root_cause_explanation":edited_root}
          try:
              validate_human_draft(candidate,order,st.session_state.get("niche_evidence") or [])
              candidate.update({"draft_status":"EDITED","edited_at":datetime.now(timezone.utc).isoformat()})
              draft=candidate
              st.session_state[draft_key]=draft
              st.session_state.niche_has_unsaved_draft=True
              st.success("Draft edits validated and saved locally. Backend facts and action were not changed.")
          except ValueError as exc:
              invalidate_ai_artifacts(keep_order=True)
              st.error(f"Draft validation blocked; all prior AI/draft/export artifacts invalidated: {exc}")
      c1,c2,c3=st.columns(3)
      with c1:
          if st.button("Preview draft",key="niche_preview_draft"):
              st.session_state["niche_show_draft_preview"]=True
      with c2:
          if st.button("Regenerate explanation",key="niche_regenerate_explanation"):
              try:
                  if live_llm_allowed_for_merchant(st.session_state.get("niche_active_merchant"), order.get("order_id")):
                      regenerated=investigate_order(order,st.session_state.get("niche_evidence") or [],
                          llm_call=authorized_external_ai_call(st.session_state.get("niche_active_merchant"),order.get("order_id")))
                  else:
                      from agent.llm_experiment import LLMError
                      regenerated=investigate_order(order,st.session_state.get("niche_evidence") or [],
                          llm_call=lambda _prompt: (_ for _ in ()).throw(LLMError("Merchant-specific AI processing consent is not active.")))
                  st.session_state.niche_ai_result=regenerated
                  st.session_state[draft_key]=None
                  st.session_state.niche_has_unsaved_draft=False
                  st.rerun()
              except Exception as exc:
                  st.error(f"Regeneration failed safely: {type(exc).__name__}: {exc}")
      with c3:
          if st.button("Reject draft",key="niche_reject_draft"):
              st.session_state[draft_key]={"merchant_id":draft.get("merchant_id"),"order_id":draft.get("order_id"),
                  "draft_status":"REJECTED","rejected_at":datetime.now(timezone.utc).isoformat()}
              st.session_state.niche_has_unsaved_draft=False
              st.info("Draft rejected locally. No Backend proposal or financial action was created.")
      if st.session_state.get("niche_show_draft_preview"):
          st.json(st.session_state.get(draft_key))
      current_draft=st.session_state.get(draft_key) or {}
      if current_draft.get("draft_status") not in {"REJECTED"}:
          from agent.action_draft import validate_human_draft
          try:
              validate_human_draft(current_draft,order,st.session_state.get("niche_evidence") or [])
              draft_export_valid=True
          except ValueError as exc:
              draft_export_valid=False
              st.warning(f"Export blocked until draft validation passes: {exc}")
          if draft_export_valid:
              st.download_button(
                  "Export Action Draft (JSON)",
                  data=json.dumps(current_draft,ensure_ascii=False,indent=2).encode("utf-8"),
                  file_name=f"{current_draft.get('order_id','order')}_action_draft.json",
                  mime="application/json",
                  key="niche_action_draft_export",
                  help="Exports a human-review draft only; it does not execute or submit a transaction."
              )
      if st.button("Discard local draft",key="niche_discard_action_draft"):
          st.session_state.pop(draft_key,None)
          st.session_state.niche_has_unsaved_draft=False
          st.rerun()
# Backend-generated files are downloaded by Streamlit, not fabricated in browser JavaScript.
_export=st.session_state.get("niche_export_artifact")
if _export:
    st.download_button(label=f"Download {_export.get('label','Backend export')}",
        data=_export["content"],file_name=_export["filename"],mime=_export["mime"],
        key="niche-backend-export-download",use_container_width=True)

# Debug/integration observability outside the PO canvas; never exposes credentials.
with st.expander("Integration diagnostics",expanded=False):
    st.write("Mode:",st.session_state.niche_mode)
    st.write("Context version:",st.session_state.niche_context_version)
    st.write("Active merchant:",st.session_state.niche_active_merchant)
    st.write("Selected order:",st.session_state.niche_selected_order)
    if st.session_state.niche_order_data:
        st.write("Order detail fetched by Python:")
        st.json({k:v for k,v in st.session_state.niche_order_data.items() if k!="buyer_display"})
        st.write("Evidence records:",len(st.session_state.niche_evidence or []))
    if st.session_state.niche_dashboard:
        st.write("Dashboard/read resources fetched:",list(st.session_state.niche_dashboard.keys()))
