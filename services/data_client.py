"""Read-only NICHE Data Client aligned to Dev1 API captures Phase 9.1."""
from __future__ import annotations
import json, os
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import quote
import requests

class DataClientError(RuntimeError):
    def __init__(self,message,error_code=None,payload=None):
        super().__init__(message)
        self.error_code=error_code
        self.payload=payload
class DataNotFoundError(DataClientError): pass
class DataAuthenticationError(DataClientError): pass
class DataAccessDeniedError(DataClientError): pass
class DataConflictError(DataClientError): pass
class DataValidationError(DataClientError): pass
class DataAPIError(DataClientError): pass

class DataClient:
    MOCK_FILES = {
        "merchants": ("merchants.json",),
        "summary": ("merchant_summaries.json","merchant_summary.json","merchant_summaries.json"),
        "channels": ("channels.json",),
        "orders": ("orders.json",),
        "exceptions": ("exceptions.json",),
        "watchlist": ("watchlist.json",),
        "manual_review": ("manual_review.json",),
        "cash_alerts": ("cash_alerts.json",),
        "proposals": ("proposals.json",),
        "order": ("order_details.json","order_detail.json"),
        "evidence": ("order_evidence.json",),
    }
    def __init__(self, mode=None, mock_dir=None, base_url=None, timeout=30.0,
                 allowed_merchant_ids: Iterable[str]|None=None, bearer_token=None, session=None):
        mode=(mode or os.getenv("DATA_MODE","mock")).strip().lower()
        if mode in {"live","real","real_api"}: mode="api"
        if mode not in {"mock","api"}: raise ValueError("mode must be 'mock' or 'api'.")
        if timeout<=0: raise ValueError("timeout must be greater than zero.")
        self.mode=mode
        self.mock_dir=Path(mock_dir or os.getenv("MOCK_DATA_DIR","mocks"))
        self.base_url=(base_url or os.getenv("API_BASE_URL","http://127.0.0.1:8000")).rstrip("/")
        self.timeout=float(timeout)
        self.allowed_merchant_ids=set(allowed_merchant_ids) if allowed_merchant_ids is not None else None
        self.bearer_token=bearer_token or os.getenv("API_BEARER_TOKEN")
        if mode=="api" and not self.bearer_token:
            raise DataAuthenticationError("API_BEARER_TOKEN is required in Live mode.")
        self.session=session or requests.Session()
        self.actor_context=None
    @classmethod
    def from_env(cls, **kwargs): return cls(**kwargs)
    def _check_merchant_access(self, merchant_id):
        import re
        if not isinstance(merchant_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", merchant_id):
            raise DataValidationError("merchant_id must be a valid identifier (1-64 letters, digits, '_' or '-').")
        if self.allowed_merchant_ids is not None and merchant_id not in self.allowed_merchant_ids:
            raise DataAccessDeniedError("Merchant is not included in the authenticated session scope.")
    @staticmethod
    def _path_id(value, field):
        if not isinstance(value,str) or not value: raise ValueError(f"{field} must be non-empty.")
        return quote(value,safe="")
    @staticmethod
    def _unwrap(payload):
        # API Specification v2.1: responses are direct objects/arrays, never a data envelope.
        return payload
    @classmethod
    def _records(cls,payload,resource):
        payload=cls._unwrap(payload)
        if isinstance(payload,dict) and set(payload).issubset({"data"}) and "data" in payload:
            raise DataClientError(f"{resource} must use the direct API response shape, not a data envelope.")
        if isinstance(payload,list):
            if not all(isinstance(x,dict) for x in payload): raise DataClientError(f"{resource} must be objects.")
            return payload
        if isinstance(payload,dict):
            for k in ("items","results","records"):
                if isinstance(payload.get(k),list): return cls._records(payload[k],resource)
            return [payload]
        raise DataClientError(f"Invalid {resource} response shape.")
    @classmethod
    def _api_records(cls,payload,resource):
        # v2.1 list endpoints return a direct JSON array, never an envelope or singleton object.
        if not isinstance(payload,list):
            raise DataClientError(f"{resource} API response must be a direct JSON array.")
        return cls._records(payload,resource)
    @classmethod
    def _object(cls,payload,resource):
        payload=cls._unwrap(payload)
        if isinstance(payload,dict) and set(payload).issubset({"data"}) and "data" in payload:
            raise DataClientError(f"{resource} must use the direct API response shape, not a data envelope.")
        if not isinstance(payload,dict): raise DataClientError(f"{resource} must be an object.")
        return payload
    def _read_mock(self,resource,required=True):
        for name in self.MOCK_FILES[resource]:
            path=self.mock_dir/name
            if path.is_file():
                try: return json.loads(path.read_text(encoding="utf-8"))
                except json.JSONDecodeError as e: raise DataClientError(f"Invalid JSON in {path}: {e}") from e
        if required: raise DataNotFoundError(f"No business data was generated: mock resource '{resource}' is missing.")
        return None
    def _request(self,method,endpoint,params=None,json_body=None):
        headers={"Accept":"application/json"}
        if self.bearer_token: headers["Authorization"]=f"Bearer {self.bearer_token}"
        try:
            request_method = getattr(self.session, method.lower(), None)
            if request_method is None:
                request_method = self.session.request
            response=request_method(f"{self.base_url}{endpoint}",params=params,json=json_body,
                                    headers=headers,timeout=self.timeout)
        except requests.Timeout as e: raise DataAPIError(f"API request timed out after {self.timeout:g}s: {endpoint}") from e
        except requests.RequestException as e: raise DataAPIError(f"API request failed: {endpoint}: {e}") from e
        status=response.status_code
        try:
            error_payload=response.json() if status>=400 else None
        except Exception:
            error_payload=None
        error_code=None
        if isinstance(error_payload,dict):
            err=error_payload.get("error")
            if isinstance(err,dict): error_code=err.get("code")
            if error_code is None: error_code=error_payload.get("error_code") or error_payload.get("code")
        suffix=f" (error.code={error_code})" if error_code else ""
        if status==401: raise DataAuthenticationError("HTTP 401: session is missing, expired or invalid."+suffix,error_code,error_payload)
        if status==403: raise DataAccessDeniedError("HTTP 403: authenticated actor is not authorized."+suffix,error_code,error_payload)
        if status==404: raise DataNotFoundError(f"HTTP 404: {endpoint}{suffix}",error_code,error_payload)
        if status==409: raise DataConflictError(f"HTTP 409: state/version conflict at {endpoint}{suffix}",error_code,error_payload)
        if status==422: raise DataValidationError(f"HTTP 422: request validation failed at {endpoint}{suffix}",error_code,error_payload)
        try: response.raise_for_status()
        except requests.HTTPError as e: raise DataAPIError(f"HTTP {status} at {endpoint}.") from e
        try: return self._unwrap(response.json())
        except (ValueError,requests.exceptions.JSONDecodeError) as e: raise DataAPIError("API returned invalid JSON.") from e
    def _request_file(self,method,endpoint,params=None,json_body=None):
        """Return a verified attachment without assuming the response is JSON."""
        headers={"Accept":"application/json, text/csv, application/octet-stream"}
        if self.bearer_token: headers["Authorization"]=f"Bearer {self.bearer_token}"
        try:
            request_method=getattr(self.session,method.lower(),None) or self.session.request
            response=request_method(f"{self.base_url}{endpoint}",params=params,json=json_body,
                                    headers=headers,timeout=self.timeout)
        except requests.Timeout as e: raise DataAPIError(f"API request timed out after {self.timeout:g}s: {endpoint}") from e
        except requests.RequestException as e: raise DataAPIError(f"API request failed: {endpoint}: {e}") from e
        status=response.status_code
        if status>=400:
            try: payload=response.json()
            except Exception: payload=None
            code=None
            if isinstance(payload,dict):
                err=payload.get("error")
                code=err.get("code") if isinstance(err,dict) else payload.get("error_code") or payload.get("code")
            suffix=f" (error.code={code})" if code else ""
            if status==401: raise DataAuthenticationError("HTTP 401: session is missing, expired or invalid."+suffix,code,payload)
            if status==403: raise DataAccessDeniedError("HTTP 403: authenticated actor is not authorized."+suffix,code,payload)
            if status==404: raise DataNotFoundError(f"HTTP 404: {endpoint}{suffix}",code,payload)
            if status==409: raise DataConflictError(f"HTTP 409: state/version conflict at {endpoint}{suffix}",code,payload)
            if status==422: raise DataValidationError(f"HTTP 422: request validation failed at {endpoint}{suffix}",code,payload)
            raise DataAPIError(f"HTTP {status} at {endpoint}.",code,payload)
        content=bytes(getattr(response,"content",b"") or b"")
        content_type=(getattr(response,"headers",{}) or {}).get("Content-Type","")
        disposition=(getattr(response,"headers",{}) or {}).get("Content-Disposition","")
        filename=None
        import re
        match=re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)',disposition,re.I)
        if match: filename=match.group(1).strip()
        if "json" in content_type.lower():
            try: return {"kind":"json","data":response.json(),"content_type":content_type,"filename":filename}
            except Exception as e: raise DataAPIError("Export API returned invalid JSON.") from e
        if not content: raise DataAPIError("Export API returned an empty attachment.")
        if "csv" in content_type.lower() and not content.startswith(b"\xef\xbb\xbf"):
            raise DataAPIError("CSV export is missing the required UTF-8 BOM.")
        if filename:
            from pathlib import PurePosixPath, PureWindowsPath
            filename=PureWindowsPath(filename).name
            filename=PurePosixPath(filename).name
        return {"kind":"file","content":content,"content_type":content_type or "application/octet-stream","filename":filename}

    def _mock_scoped_rows(self,resource,merchant_id):
        raw=self._read_mock(resource)
        if resource in {"channels","orders","exceptions","watchlist","manual_review","cash_alerts","proposals"}:
            if isinstance(raw,list) and raw and "items" in raw[0]:
                found=[x.get("items",[]) for x in raw if x.get("merchant_id")==merchant_id]
                if not found: return []
                return self._records(found[0],resource)
        rows=self._records(raw,resource)
        return [r for r in rows if r.get("merchant_id")==merchant_id]
    def authenticate_context(self):
        """Live-only: derive actor and tenant grants from backend, never browser claims."""
        if self.mode!="api":
            merchants=self.list_merchants()
            return {"user_id":"MOCK-USER","display_name":"Mock Preview","role":"MOCK_PREVIEW",
                    "merchants":merchants,"mode":"mock"}
        me=self._object(self._request("GET","/api/v1/me"),"session context")
        role=str(me.get("role") or "").upper()
        if role in {"RM","VPBANK_RM"}:
            # RM is a separate read-only diagnostics context, not a merchant member.
            self.allowed_merchant_ids=set()
            me["merchants"]=[]
            me["mode"]="api"
            me["context_type"]="RM_READ_ONLY"
            self.actor_context=me
            return me
        # API v2.1 /me is the authenticated source of actor identity and merchant grants.
        # Do not replace these grants with a separately fetched merchant catalogue.
        allowed=me.get("merchants")
        if not isinstance(allowed,list):
            raise DataAccessDeniedError("Authenticated /me response has no merchant grants.")
        allowed=[m for m in allowed if isinstance(m,dict) and isinstance(m.get("merchant_id"),str)]
        ids={m["merchant_id"] for m in allowed}
        if not ids: raise DataAccessDeniedError("Authenticated session has no merchant access.")
        self.allowed_merchant_ids=ids
        me["merchants"]=allowed
        me["mode"]="api"
        me["context_type"]="MERCHANT_MEMBER"
        self.actor_context=me
        return me
    def list_merchants(self):
        if self.mode=="api": rows=self._api_records(self._request("GET","/api/v1/merchants"),"merchants")
        else:
            payload=self._read_mock("merchants",required=False)
            if payload is not None: rows=self._records(payload,"merchants")
            else:
                summaries=self._records(self._read_mock("summary"),"merchant summaries")
                rows=[{k:r[k] for k in ("merchant_id","merchant_name","name") if k in r}
                      for r in summaries if r.get("merchant_id")]
        if self.allowed_merchant_ids is not None: rows=[r for r in rows if r.get("merchant_id") in self.allowed_merchant_ids]
        return rows
    def _get_list(self,resource,merchant_id,path,params=None):
        self._check_merchant_access(merchant_id)
        rows=self._api_records(self._request("GET",path,params=params),resource) if self.mode=="api" else self._mock_scoped_rows(resource,merchant_id)
        if any(r.get("merchant_id") not in (None,merchant_id) for r in rows):
            raise DataAccessDeniedError(f"{resource} response crosses merchant scope.")
        # The merchant-specific authorized route scopes records even if Phase 9.1
        # omitted the redundant outer merchant_id on some nested resource rows.
        rows=[({**r,"merchant_id":merchant_id} if r.get("merchant_id") is None else r) for r in rows]
        if params:
            if params.get("channel"): rows=[r for r in rows if r.get("channel")==params["channel"]]
            if params.get("root_cause_code"): rows=[r for r in rows if r.get("root_cause_code")==params["root_cause_code"]]
        return rows
    def _get_object(self,resource,merchant_id,path):
        self._check_merchant_access(merchant_id)
        if self.mode=="api": result=self._object(self._request("GET",path),resource)
        else:
            rows=self._records(self._read_mock(resource),resource)
            rows=[r for r in rows if r.get("merchant_id")==merchant_id]
            if not rows: raise DataNotFoundError(f"No {resource} for {merchant_id}.")
            if len(rows)>1: raise DataClientError(f"Multiple {resource} records found for {merchant_id}.")
            result=rows[0]
        if result.get("merchant_id")!=merchant_id: raise DataAccessDeniedError(f"{resource} response scope mismatch.")
        return result
    def get_merchant_summary(self,merchant_id):
        return self._get_object("summary",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/summary")
    def get_merchant_channels(self,merchant_id):
        return self._get_list("channels",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/channels")
    def get_channel_recommendations(self,merchant_id):
        self._check_merchant_access(merchant_id)
        if self.mode!="api":
            raise DataAPIError("Channel Recommendation is unavailable in Mock Preview; no mock fallback is provided.")
        rows=self._api_records(self._request("GET",f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/channel-recommendations"),"channel recommendations")
        for row in rows:
            if row.get("merchant_id")!=merchant_id:
                raise DataAccessDeniedError("Channel Recommendation response crosses merchant scope.")
        return rows

    def get_rm_diagnostics(self,merchant_id,scope):
        if self.mode!="api": raise DataAPIError("RM diagnostics require Live API mode.")
        actor=self.actor_context or {}
        if str(actor.get("role") or "").upper() not in {"RM","VPBANK_RM"}:
            raise DataAccessDeniedError("RM diagnostics are available only to an authenticated RM session.")
        if scope not in {"VERIFIED_REVENUE","CHANNEL_DIAGNOSTICS"}:
            raise DataValidationError("Unsupported RM diagnostics scope.")
        path=f"/api/v1/rm/merchants/{self._path_id(merchant_id,'merchant_id')}/diagnostics"
        return self._object(self._request("GET",path,params={"scope":scope}),"RM diagnostics")

    def export_orders_csv(self,merchant_id):
        self._check_merchant_access(merchant_id)
        if self.mode!="api": raise DataAPIError("Order CSV export is unavailable in Mock Preview.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/exports/orders"
        return self._request_file("POST",path,json_body={})

    def export_evidence_pack(self,merchant_id,proposal_id,expected_version,format="json"):
        self._check_merchant_access(merchant_id)
        if self.mode!="api": raise DataAPIError("Evidence Pack export is unavailable in Mock Preview.")
        if format not in {"json","csv"}: raise DataValidationError("Evidence Pack format must be json or csv.")
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version<1:
            raise DataValidationError("expected_version must be a positive integer.")
        proposal=self.get_proposal(merchant_id,proposal_id)
        if proposal.get("can_export_evidence") is not True:
            raise DataAccessDeniedError("Backend proposal capability can_export_evidence is not true.")
        path=(f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}"
              f"/proposals/{self._path_id(proposal_id,'proposal_id')}/evidence-pack")
        return self._request_file("POST",path,json_body={"expected_version":expected_version,"format":format})
    def _live_write(self, merchant_id, endpoint, body=None):
        self._check_merchant_access(merchant_id)
        if self.mode != "api":
            raise DataAPIError("Governance writes are unavailable in Mock Preview; no local state mutation is simulated.")
        return self._object(self._request("POST", endpoint, json_body=body or {}), "governance response")

    def create_investigation(self, merchant_id, order_id):
        self._check_merchant_access(merchant_id)
        if self.mode != "api": raise DataAPIError("Investigation persistence is Live API only.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/orders/{self._path_id(order_id,'order_id')}/investigations"
        result=self._object(self._request("POST",path,json_body={}),"investigation")
        if result.get("merchant_id")!=merchant_id or result.get("order_id")!=order_id:
            raise DataAccessDeniedError("Investigation response crosses merchant/order scope.")
        if result.get("validation_status")!="FALLBACK" or result.get("model_version")!="NONE":
            raise DataAPIError("Alpha investigation must be Backend-generated FALLBACK with model_version NONE; model output is not accepted.")
        if not isinstance(result.get("summary"),str) or not isinstance(result.get("explanation"),str):
            raise DataAPIError("Backend deterministic investigation summary/explanation is missing.")
        cited=result.get("cited_ids")
        if not isinstance(cited,list) or any(not isinstance(x,str) or not x for x in cited):
            raise DataAPIError("Backend investigation cited_ids must be a string array.")
        # Return only the documented deterministic investigation fields to the UI bridge.
        allowed={"investigation_id","merchant_id","order_id","created_at","summary","explanation",
                 "applied_rule","cited_ids","action_type","action_amount_vnd","confidence_level",
                 "missing_information","prompt_version","model_version","validation_status",
                 "root_cause_code","order_status","as_of_date","open_exposure_vnd","impacts_books",
                 "approval_levels","approval_allowed"}
        return {k:v for k,v in result.items() if k in allowed}

    def list_investigations(self, merchant_id, order_id):
        self._check_merchant_access(merchant_id)
        if self.mode != "api": raise DataAPIError("Investigation persistence is Live API only.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/orders/{self._path_id(order_id,'order_id')}/investigations"
        rows=self._api_records(self._request("GET",path),"investigations")
        if any(x.get("merchant_id")!=merchant_id or x.get("order_id")!=order_id for x in rows):
            raise DataAccessDeniedError("Investigation list crosses merchant/order scope.")
        return rows

    def create_proposal(self, merchant_id, order_id, intent="RULE_ACTION", investigation_id=None, reason=None):
        if intent not in {"RULE_ACTION","MARK_NO_ACTION"}:
            raise DataValidationError("intent must be RULE_ACTION or MARK_NO_ACTION.")
        if intent=="RULE_ACTION" and reason is not None:
            raise DataValidationError("RULE_ACTION does not accept a caller-authored reason.")
        if intent=="MARK_NO_ACTION" and reason not in {"Reviewed and no external action needed","Resolution verified outside NICHE"}:
            raise DataValidationError("MARK_NO_ACTION requires an API Specification v2.1 canonical reason.")
        body={"order_id":order_id,"intent":intent}
        if investigation_id: body["investigation_id"]=investigation_id
        if reason: body["reason"]=reason
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/proposals"
        result=self._live_write(merchant_id,path,body)
        if result.get("merchant_id")!=merchant_id or result.get("order_id")!=order_id:
            raise DataAccessDeniedError("Created proposal crosses merchant/order scope.")
        return result

    def proposal_command(self, merchant_id, proposal_id, command, expected_version, **fields):
        allowed={"submit","approvals","reject","return-for-revision","revise","confirm-owner","manual-execution"}
        if command not in allowed: raise DataValidationError("Unsupported governance command.")
        if isinstance(expected_version,bool) or not isinstance(expected_version,int) or expected_version<1:
            raise DataValidationError("expected_version must be a positive integer.")
        schemas={
            "submit":set(), "approvals":{"approval_level"},
            "reject":{"reason"}, "return-for-revision":{"reason"},
            "revise":{"reason"}, "confirm-owner":set(),
            "manual-execution":{"external_ref","executed_at"},
        }
        if set(fields)-schemas[command]:
            raise DataValidationError(f"Unsupported fields for {command}: {sorted(set(fields)-schemas[command])}")
        if command=="approvals" and (isinstance(fields.get("approval_level"),bool) or fields.get("approval_level") not in (1,2)):
            raise DataValidationError("approval_level must be integer 1 or 2.")
        reason_allowlist={
            "reject":{"Incorrect proposed action"},
            "return-for-revision":{"Evidence needs verification","Additional review required"},
            "revise":{"Rechecked source evidence"},
        }
        if command in reason_allowlist and fields.get("reason") not in reason_allowlist[command]:
            raise DataValidationError(f"Reason for {command} must use an API Specification v2.1 canonical value.")
        if command=="manual-execution":
            import re
            from datetime import datetime
            external_ref=fields.get("external_ref")
            executed_at=fields.get("executed_at")
            if not isinstance(external_ref,str) or not re.fullmatch(r"EXT-[0-9a-fA-F]{32}",external_ref):
                raise DataValidationError("external_ref must match EXT- followed by 32 hexadecimal characters.")
            if not isinstance(executed_at,str):
                raise DataValidationError("executed_at must be an ISO timestamp with timezone offset.")
            try: parsed=datetime.fromisoformat(executed_at.replace("Z","+00:00"))
            except ValueError as exc: raise DataValidationError("executed_at must be a valid ISO timestamp.") from exc
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise DataValidationError("executed_at must include a timezone offset.")
        body={"expected_version":expected_version,**fields}
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/proposals/{self._path_id(proposal_id,'proposal_id')}/{command}"
        result=self._live_write(merchant_id,path,body)
        if result.get("merchant_id") not in (None,merchant_id) or result.get("proposal_id")!=proposal_id:
            raise DataAccessDeniedError("Governance response crosses merchant/proposal scope.")
        return result

    def grant_consent(self, merchant_id, *, consent_text_version, data_scope, expiry, consent_purpose="REVENUE_DIAGNOSTICS"):
        from datetime import datetime, timezone
        if consent_purpose!="REVENUE_DIAGNOSTICS": raise DataValidationError("consent_purpose must be REVENUE_DIAGNOSTICS.")
        if not isinstance(consent_text_version,str) or not consent_text_version.strip():
            raise DataValidationError("consent_text_version must be non-empty.")
        allowed_scopes={"VERIFIED_REVENUE","CHANNEL_DIAGNOSTICS"}
        if (not isinstance(data_scope,list) or not data_scope or
                any(scope not in allowed_scopes for scope in data_scope) or len(set(data_scope))!=len(data_scope)):
            raise DataValidationError("data_scope must contain unique supported scopes.")
        if not isinstance(expiry,str): raise DataValidationError("expiry must be an ISO timestamp with timezone offset.")
        try: parsed_expiry=datetime.fromisoformat(expiry.replace("Z","+00:00"))
        except ValueError as exc: raise DataValidationError("expiry must be a valid ISO timestamp.") from exc
        if parsed_expiry.tzinfo is None or parsed_expiry.utcoffset() is None:
            raise DataValidationError("expiry must include a timezone offset.")
        if parsed_expiry <= datetime.now(timezone.utc):
            raise DataValidationError("expiry must be in the future.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/consents"
        result=self._live_write(merchant_id,path,{"opt_in":True,"consent_purpose":consent_purpose,"consent_text_version":consent_text_version,"data_scope":data_scope,"expiry":expiry})
        if result.get("merchant_id")!=merchant_id: raise DataAccessDeniedError("Consent response crosses merchant scope.")
        return result

    def withdraw_consent(self, merchant_id, consent_id):
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/consents/{self._path_id(consent_id,'consent_id')}/withdraw"
        result=self._live_write(merchant_id,path,{})
        if result.get("merchant_id")!=merchant_id or result.get("consent_id")!=consent_id:
            raise DataAccessDeniedError("Consent withdrawal response crosses scope.")
        return result

    def list_orders(self,merchant_id,channel=None,root_cause_code=None):
        params={k:v for k,v in {"channel":channel,"root_cause_code":root_cause_code}.items() if v}
        return self._get_list("orders",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/orders",params)
    def list_exceptions(self,merchant_id,channel=None,root_cause_code=None):
        params={k:v for k,v in {"channel":channel,"root_cause_code":root_cause_code}.items() if v}
        return self._get_list("exceptions",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/exceptions",params)
    def list_watchlist(self,merchant_id,channel=None,root_cause_code=None):
        params={k:v for k,v in {"channel":channel,"root_cause_code":root_cause_code}.items() if v}
        return self._get_list("watchlist",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/watchlist",params)
    def list_manual_review(self,merchant_id,channel=None,root_cause_code=None):
        params={k:v for k,v in {"channel":channel,"root_cause_code":root_cause_code}.items() if v}
        return self._get_list("manual_review",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/manual-review",params)
    def list_cash_alerts(self,merchant_id):
        return self._get_list("cash_alerts",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/cash-alerts")
    def list_proposals(self,merchant_id):
        return self._get_list("proposals",merchant_id,f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/proposals")
    def list_consents(self,merchant_id):
        self._check_merchant_access(merchant_id)
        if self.mode!="api": raise DataAPIError("Consent records are unavailable in Mock Preview; no live fallback is provided.")
        rows=self._api_records(self._request("GET",f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/consents"),"consents")
        if any(r.get("merchant_id") not in (None,merchant_id) for r in rows):
            raise DataAccessDeniedError("Consent response crosses merchant scope.")
        return rows

    EXTERNAL_AI_PURPOSE = "AI_ASSISTED_INVESTIGATION"
    EXTERNAL_AI_SCOPE = ["EXTERNAL_AI_PROCESSING"]
    EXTERNAL_AI_TERMS = "external-ai-v1-2026-12-20"
    EXTERNAL_AI_PROVIDER = "TokenHarbor"
    EXTERNAL_AI_MODEL = "claude-fable-5.2"
    EXTERNAL_AI_BASE_URL = "https://tokenharbor.ai/v1/chat/completions"

    def list_external_ai_consents(self, merchant_id):
        self._check_merchant_access(merchant_id)
        if self.mode != "api":
            raise DataAPIError("External AI Consent is unavailable in Mock Preview.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/external-ai-consents"
        rows=self._api_records(self._request("GET",path),"external AI consents")
        if any(r.get("merchant_id") != merchant_id for r in rows):
            raise DataAccessDeniedError("External AI consent response is missing exact merchant scope or crosses merchant scope.")
        return rows

    def grant_external_ai_consent(self, merchant_id, *, expiry):
        from datetime import datetime, timezone
        self._check_merchant_access(merchant_id)
        if self.mode != "api": raise DataAPIError("External AI Consent is unavailable in Mock Preview.")
        if not isinstance(expiry,str): raise DataValidationError("expiry must be timezone-aware ISO timestamp.")
        try: parsed=datetime.fromisoformat(expiry.replace("Z","+00:00"))
        except ValueError as exc: raise DataValidationError("expiry must be a valid ISO timestamp.") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None or parsed <= datetime.now(timezone.utc):
            raise DataValidationError("expiry must be future and include timezone offset.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/external-ai-consents"
        body={"opt_in":True,"consent_purpose":self.EXTERNAL_AI_PURPOSE,
              "consent_text_version":self.EXTERNAL_AI_TERMS,"data_scope":self.EXTERNAL_AI_SCOPE,
              "expiry":expiry,"provider":self.EXTERNAL_AI_PROVIDER,"model":self.EXTERNAL_AI_MODEL,
              "base_url":self.EXTERNAL_AI_BASE_URL}
        row=self._object(self._request("POST",path,json_body=body),"external AI consent")
        if row.get("merchant_id") != merchant_id or row.get("consent_purpose") != self.EXTERNAL_AI_PURPOSE:
            raise DataAccessDeniedError("External AI consent grant response scope/purpose mismatch.")
        return row

    def withdraw_external_ai_consent(self, merchant_id, consent_id, reason="Consent withdrawn by Owner"):
        self._check_merchant_access(merchant_id)
        if self.mode != "api": raise DataAPIError("External AI Consent is unavailable in Mock Preview.")
        path=(f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/external-ai-consents/"
              f"{self._path_id(consent_id,'consent_id')}/withdraw")
        row=self._object(self._request("POST",path,json_body={"reason":reason}),"external AI withdrawal")
        if row.get("merchant_id") != merchant_id or row.get("consent_id") != consent_id or row.get("status") != "WITHDRAWN":
            raise DataAccessDeniedError("External AI consent withdrawal response scope mismatch.")
        return row

    def authorize_external_ai(self, merchant_id, order_id):
        """Fresh Backend preflight for exactly one imminent TokenHarbor request."""
        from datetime import datetime, timezone
        self._check_merchant_access(merchant_id)
        if self.mode != "api": raise DataAPIError("External AI authorization is unavailable in Mock Preview.")
        if not isinstance(order_id, str) or not order_id.strip() or order_id != order_id.strip():
            raise DataValidationError("order_id must be a non-empty identifier without surrounding whitespace.")
        path=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/external-ai-consents/authorize"
        body={"order_id":order_id,"provider":self.EXTERNAL_AI_PROVIDER,
              "model":self.EXTERNAL_AI_MODEL,"base_url":self.EXTERNAL_AI_BASE_URL}
        result=self._object(self._request("POST",path,json_body=body),"external AI authorization")
        expected={"merchant_id":merchant_id,"order_id":order_id,
                  "consent_purpose":self.EXTERNAL_AI_PURPOSE,
                  "consent_text_version":self.EXTERNAL_AI_TERMS,
                  "provider":self.EXTERNAL_AI_PROVIDER,"model":self.EXTERNAL_AI_MODEL,
                  "base_url":self.EXTERNAL_AI_BASE_URL}
        if result.get("authorized") is not True or any(result.get(k)!=v for k,v in expected.items()):
            raise DataAccessDeniedError("External AI authorization is missing or has mismatched merchant/order/policy/recipient bindings.")
        scope=result.get("data_scope")
        if scope != self.EXTERNAL_AI_SCOPE:
            raise DataAccessDeniedError("External AI authorization data scope mismatch.")
        for field in ("consent_id", "authorization_id"):
            value = result.get(field)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                raise DataAccessDeniedError("External AI authorization identifiers are missing or invalid.")
        expiry_value = result.get("expiry")
        if not isinstance(expiry_value, str):
            raise DataAccessDeniedError("External AI authorization expiry is invalid.")
        try: expiry=datetime.fromisoformat(expiry_value.replace("Z","+00:00"))
        except ValueError as exc: raise DataAccessDeniedError("External AI authorization expiry is invalid.") from exc
        if expiry.tzinfo is None or expiry.utcoffset() is None or expiry <= datetime.now(timezone.utc):
            raise DataAccessDeniedError("External AI authorization is expired or timezone-naive.")
        return result

    def list_audit(self,merchant_id):
        self._check_merchant_access(merchant_id)
        if self.mode!="api": raise DataAPIError("Audit records are unavailable in Mock Preview; no live fallback is provided.")
        rows=self._api_records(self._request("GET",f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/audit"),"audit records")
        if any(r.get("merchant_id") not in (None,merchant_id) for r in rows):
            raise DataAccessDeniedError("Audit response crosses merchant scope.")
        return rows
    def get_proposal(self,merchant_id,proposal_id):
        self._check_merchant_access(merchant_id)
        if self.mode=="api":
            result=self._object(self._request("GET",f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/proposals/{self._path_id(proposal_id,'proposal_id')}"),"proposal")
        else:
            rows=self._mock_scoped_rows("proposals",merchant_id)
            matches=[r for r in rows if r.get("proposal_id")==proposal_id]
            if not matches: raise DataNotFoundError(f"Proposal {proposal_id} not found for {merchant_id}.")
            result=matches[0]
        if result.get("merchant_id") not in (None,merchant_id):
            raise DataAccessDeniedError("Proposal response is outside requested merchant scope.")
        return result
    def get_order(self,merchant_id,order_id):
        self._check_merchant_access(merchant_id)
        if self.mode=="api":
            result=self._object(self._request("GET",f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/orders/{self._path_id(order_id,'order_id')}"),"order")
        else:
            # Prefer the captured detail fixture; fall back to the matching list row.
            raw=self._read_mock("order",required=False)
            rows=self._records(raw,"orders") if raw is not None else []
            matches=[r for r in rows if r.get("merchant_id")==merchant_id and r.get("order_id")==order_id]
            if not matches:
                rows=self._records(self._read_mock("orders"),"orders")
                matches=[r for r in rows if r.get("merchant_id")==merchant_id and r.get("order_id")==order_id]
            if not matches: raise DataNotFoundError(f"Order {order_id} not found for {merchant_id}.")
            result=matches[0]
        if result.get("merchant_id")!=merchant_id or result.get("order_id")!=order_id:
            raise DataAccessDeniedError("Order detail does not match requested merchant/order.")
        return result

    def get_order_evidence(self,merchant_id,order_id):
        order=self.get_order(merchant_id,order_id)
        endpoint=f"/api/v1/merchants/{self._path_id(merchant_id,'merchant_id')}/orders/{self._path_id(order_id,'order_id')}/evidence"
        if self.mode=="api":
            rows=self._api_records(self._request("GET",endpoint),"evidence")
            # Live Phase 9.4+: every record must carry exact scope. Never repair it.
            for item in rows:
                if item.get("merchant_id")!=merchant_id or item.get("order_id")!=order_id:
                    raise DataAccessDeniedError("Live evidence is missing or outside exact merchant/order scope.")
            return rows
        raw=self._read_mock("evidence",required=False)
        rows=[]
        if raw is not None:
            wrappers=[x for x in raw if isinstance(x,dict) and x.get("merchant_id")==merchant_id and x.get("order_id")==order_id]
            if wrappers:
                rows=self._records(wrappers[0].get("items",[]),"evidence")
                # An exact wrapper with an empty items array means the fixture
                # explicitly records zero evidence. No wrapper means coverage unknown.
                for item in rows:
                    if item.get("merchant_id") not in (None,merchant_id) or item.get("order_id") not in (None,order_id):
                        raise DataAccessDeniedError("Mock evidence record conflicts with its exact wrapper scope.")
                return [{**item,"merchant_id":merchant_id,"order_id":order_id} for item in rows]
            raise DataNotFoundError("Mock evidence coverage is unavailable for this order; this is not proof of missing business evidence.")
        nested=order.get("evidence")
        if isinstance(nested,list):
            # Legacy mock-only adapter: exact order was fetched from the scoped mock
            # detail record. Only source_found=true entries can be returned as evidence.
            return [{**item,"merchant_id":merchant_id,"order_id":order_id} for item in nested if isinstance(item,dict) and item.get("source_found") is True]
        raise DataNotFoundError("Mock evidence source is absent; not treated as proof of no evidence.")
