import json
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from api.privacy import buyer_display, mask_name, mask_phone
from api.read_api import create_app
from database.seed import seed_demo_data

@pytest.mark.parametrize('value', ['0901234567','090***123','090****123'])
def test_phone_masks(value):
    expected = '090****567' if value=='0901234567' else '090****123'
    assert mask_phone(value)==expected

def test_invalid_pii_omitted():
    assert buyer_display('name@example.com','+84 123456789','123 Private Street') is None
    assert mask_name('Nguyễn Văn An')=='N*** V*** A***'
    assert mask_name('Anonymous') is None

def test_scoped_evidence_and_ui(tmp_path):
    db=tmp_path/'state.sqlite'; sessions=tmp_path/'sessions.json'; seed_demo_data(db)
    token='a'*43
    sessions.write_text(json.dumps({token:{'user_id':'USR-001','expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}}))
    c=TestClient(create_app(db,sessions),raise_server_exceptions=False)
    h={'Authorization':'Bearer '+token}; p='/api/v1/merchants/MCH-018/orders/ORD-00047'
    r=c.get(p,headers=h); assert r.status_code==200,r.text
    order=r.json(); ev=c.get(p+'/evidence',headers=h).json()
    assert ev and order['evidence']==ev
    assert all(x['merchant_id']=='MCH-018' and x['order_id']=='ORD-00047' for x in ev)
    assert all('buyer_display' not in x for x in ev)
    assert order['buyer_display'] is not None
    assert all(w.endswith('***') for w in order['buyer_display']['name'].split())
    assert '****' in order['buyer_display']['phone']
    assert c.get(p.replace('MCH-018','MCH-011'),headers=h).status_code==403
    assert c.get(p.replace('ORD-00047','ORD-00373')+'/evidence',headers=h).status_code==404
    assert not any(x in json.dumps(order) for x in ['customer_name','customer_phone_masked','ship_city'])
