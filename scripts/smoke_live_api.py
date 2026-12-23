"""Actual HTTP smoke test for Dev1 latest Alpha integration commit 38e4b53 (functional baseline 2c69a74, Phase 11.3).

Never prints the bearer token. Run with one local merchant token at a time.
PowerShell:
  $env:NICHE_API_TOKEN = '<local token>'
  $env:NICHE_API_BASE_URL = 'http://127.0.0.1:8000'
  python scripts/smoke_live_api.py --merchant MCH-018 --cross-merchant MCH-011
"""
from __future__ import annotations
import argparse, os, sys
import requests

CASES={
    "ORD-00047": {"merchant":"MCH-018","status":"OVERDUE","action":"CLAIM","amount":418460,"exposure":418460,"approval_levels":1,"impacts_books":False,"evidence":4},
    "ORD-00373": {"merchant":"MCH-011","status":"DUPLICATE_CAPTURE","action":"REFUND","amount":931000,"exposure":-922807,"approval_levels":2,"impacts_books":True,"evidence":11},
    "ORD-02186": {"merchant":"MCH-018","status":"IN_TRANSIT","action":"NO_ACTION_WAIT","amount":None,"exposure":0,"approval_levels":0,"impacts_books":False,"expected_net":120990,"evidence":4},
    "ORD-01255": {"merchant":"MCH-011","status":"BOOK_MISMATCH","action":"JOURNAL_CORRECTION","amount":2940,"exposure":0,"approval_levels":2,"impacts_books":True,"evidence":10},
}

def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--merchant",default="MCH-018")
    parser.add_argument("--cross-merchant",default="MCH-011")
    parser.add_argument("--timeout",type=float,default=float(os.getenv("NICHE_API_TIMEOUT","30")))
    args=parser.parse_args()
    token=os.getenv("NICHE_API_TOKEN")
    base=os.getenv("NICHE_API_BASE_URL","http://127.0.0.1:8000").rstrip("/")
    if not token:
        print("BLOCKED: NICHE_API_TOKEN is not set. Token was not read from disk or printed.")
        return 2
    s=requests.Session(); s.headers.update({"Authorization":f"Bearer {token}","Accept":"application/json"})
    failures=[]
    def request(method,path,**kwargs):
        try: return s.request(method,base+path,timeout=args.timeout,**kwargs)
        except requests.RequestException as exc:
            failures.append(f"{method} {path}: request failed ({type(exc).__name__})")
            return None
    def expect_status(method,path,expected,**kwargs):
        r=request(method,path,**kwargs)
        if r is None:return None
        if r.status_code!=expected: failures.append(f"{method} {path}: expected HTTP {expected}, got {r.status_code}")
        else: print(f"PASS HTTP {expected} {method} {path}")
        return r
    health=expect_status("GET","/health",200)
    if health is not None and health.status_code==200:
        try: health_body=health.json()
        except ValueError: failures.append("/health: invalid JSON")
        else:
            if health_body.get("contract_version")!="2.0": failures.append(f"/health contract_version expected 2.0, got {health_body.get('contract_version')!r}")
            else: print("PASS health: contract_version 2.0 (API documentation revision is v2.1)")
    me=expect_status("GET","/api/v1/me",200)
    if me is not None and me.status_code==200: print(f"PASS session identity: {me.json().get('user_id')} / {me.json().get('role')}")
    grants=expect_status("GET","/api/v1/merchants",200)
    if grants is not None and grants.status_code==200:
        rows=grants.json(); ids={x.get("merchant_id") for x in rows if isinstance(x,dict)}
        if args.merchant not in ids: failures.append(f"{args.merchant} not present in authenticated grants")
        print(f"PASS grants: {len(ids)} merchant(s)")
    mid=args.merchant
    for resource,path in (("summary",f"/api/v1/merchants/{mid}/summary"),
                          ("channels",f"/api/v1/merchants/{mid}/channels"),
                          ("orders",f"/api/v1/merchants/{mid}/orders"),
                          ("exceptions",f"/api/v1/merchants/{mid}/exceptions"),
                          ("watchlist",f"/api/v1/merchants/{mid}/watchlist"),
                          ("manual-review",f"/api/v1/merchants/{mid}/manual-review"),
                          ("cash-alerts",f"/api/v1/merchants/{mid}/cash-alerts"),
                          ("channel-recommendations",f"/api/v1/merchants/{mid}/channel-recommendations")):
        r=expect_status("GET",path,200)
        if r is not None and r.status_code==200:
            try: body=r.json()
            except ValueError: failures.append(f"{resource}: invalid JSON")
            else:
                if resource not in {"summary"} and not isinstance(body,list): failures.append(f"{resource}: expected direct JSON array")
                print(f"PASS {resource}: response received")
    for oid,expected in CASES.items():
        if expected["merchant"]!=mid: continue
        detail=expect_status("GET",f"/api/v1/merchants/{mid}/orders/{oid}",200)
        if detail is None or detail.status_code!=200: continue
        try: body=detail.json()
        except ValueError: failures.append(f"{oid}: invalid detail JSON"); continue
        checks={"merchant_id":mid,"order_id":oid,"status":expected["status"],"action_type":expected["action"],
                "action_amount_vnd":expected["amount"],"open_exposure_vnd":expected["exposure"]}
        for key,value in checks.items():
            if body.get(key)!=value: failures.append(f"{oid} {key}: expected {value!r}, got {body.get(key)!r}")
        if "approval_levels" in body and body.get("approval_levels")!=expected["approval_levels"]:
            failures.append(f"{oid} approval_levels mismatch")
        if "impacts_books" in body and body.get("impacts_books") is not expected["impacts_books"]:
            failures.append(f"{oid} impacts_books mismatch")
        if "expected_net" in expected and body.get("expected_net_vnd")!=expected["expected_net"]:
            failures.append(f"{oid} expected_net_vnd mismatch")
        ev=expect_status("GET",f"/api/v1/merchants/{mid}/orders/{oid}/evidence",200)
        if ev is None or ev.status_code!=200: continue
        try: evidence=ev.json()
        except ValueError: failures.append(f"{oid}: invalid evidence JSON"); continue
        if not isinstance(evidence,list): failures.append(f"{oid}: evidence must be direct JSON array"); continue
        if len(evidence)!=expected["evidence"]: failures.append(f"{oid}: expected {expected['evidence']} evidence records, got {len(evidence)}")
        for item in evidence:
            if item.get("merchant_id")!=mid or item.get("order_id")!=oid: failures.append(f"{oid}: evidence scope mismatch")
            if item.get("source_found") is not True: failures.append(f"{oid}: unverified evidence included")
            if not item.get("evidence_ref") or item.get("evidence_ref")!=f"{item.get('source_table')}:{item.get('record_id')}":
                failures.append(f"{oid}: evidence_ref/source identity mismatch")
        print(f"PASS {oid}: authoritative fields + {len(evidence)} evidence records")
    # Cross-merchant reads must be rejected for summary, detail and evidence.
    cross=expect_status("GET",f"/api/v1/merchants/{args.cross_merchant}/summary",403)
    sample=next((oid for oid,c in CASES.items() if c["merchant"]==args.cross_merchant),"ORD-00047")
    expect_status("GET",f"/api/v1/merchants/{args.cross_merchant}/orders/{sample}",403)
    expect_status("GET",f"/api/v1/merchants/{args.cross_merchant}/orders/{sample}/evidence",403)
    expect_status("GET",f"/api/v1/merchants/{mid}/orders/ORD-DOES-NOT-EXIST",404)
    # A missing token must not be accepted.
    unauth=requests.get(base+f"/api/v1/merchants/{mid}/summary",timeout=args.timeout)
    if unauth.status_code!=401: failures.append(f"Unauthenticated summary expected 401, got {unauth.status_code}")
    else: print("PASS unauthenticated access: HTTP 401")
    if failures:
        print("FAILURES:")
        for item in failures: print("-",item)
        return 1
    print("PASS: all selected-merchant HTTP checks completed. Browser E2E is not covered by this script.")
    return 0

if __name__=="__main__": sys.exit(main())
