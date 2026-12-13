from core.channel_recommendations import rank_candidates, monthly_tco, vpbank_options, channel_recommendations, GATES
import pytest


def candidate(**kwargs):
    return dict(candidate_id='A',merchant_id='MCH-X', as_of_date='2026-12-02', comparison_group='same use case',
                payment_rail='CARD', monthly_transactions=100, monthly_volume_vnd=10000000,
                effective_fee_pct=1, median_settlement_business_days=1, exception_loss_rate_pct=2,
                automation_score=100, tco_month_vnd=200000, **{k:True for k in GATES}) | kwargs


def test_weighted_ranking_and_ties():
    a = candidate()
    b = candidate(candidate_id='B',effective_fee_pct=2, median_settlement_business_days=2, exception_loss_rate_pct=4, automation_score=0)
    x,y=rank_candidates([a,b]); assert (x['score'],y['score'])==(100,0) and (x['rank'],y['rank'])==(1,2)
    x,y=rank_candidates([a,candidate(candidate_id='B')]); assert x['score']==y['score']==100 and x['rank']==y['rank']==1
    assert all(r['rank'] is None for r in rank_candidates([a,a]))
    x,y=rank_candidates([a,candidate(candidate_id='B',automation_score=50)]); assert y['score']==92.5


def test_gate_scope_and_comparability():
    for b in (candidate(candidate_id='B',merchant_id='OTHER'),candidate(candidate_id='B',payment_rail='COD'),candidate(candidate_id='B',monthly_volume_vnd=1),candidate(candidate_id='B',as_of_date='2026-11-02'),candidate(candidate_id='B',coverage_verified=False)):
        assert all(r['rank'] is None for r in rank_candidates([candidate(),b]))


def test_unknown_tco_does_not_invent_score_or_recommendation():
    x,y=rank_candidates([candidate(),candidate(candidate_id='B',tco_month_vnd=None)])
    assert x['eligible_for_ranking'] and y['eligible_for_ranking']
    assert not x['eligible_for_recommendation'] and not y['eligible_for_recommendation']
    assert 'tco_month_vnd' in y['missing_inputs']


@pytest.mark.parametrize('bad',[True,float('inf'),float('nan'),1e308,-1,3661])
def test_invalid_metric(bad):
    assert all(r['rank'] is None for r in rank_candidates([candidate(),candidate(candidate_id='B',median_settlement_business_days=bad)]))


def test_tco_decimal_unknown():
    mix=[dict(volume_vnd=10000000,transaction_count=100,percent_bps=100,fixed_fee_vnd=1000,vat_bps=1000)]
    assert monthly_tco(mix,10000,20000,30000)==280000
    assert monthly_tco(mix,None,20000,30000) is None
    assert monthly_tco([dict(mix[0],vat_bps=None)],0,0,0) is None


def test_vpbank_rail_mapping():
    assert vpbank_options('WEB',['COD'])[0]['product'] is None
    assert vpbank_options('COD',['VIETQR'])[0]['product'] is None
    assert vpbank_options('SHOPEE',['CARD'])[0]['product'] is None
    assert vpbank_options('POS',['CARD'])[0]['product']=='POS / SmartPOS / SoftPOS'
    assert vpbank_options('WEB',['EWALLET'])[0]['product']=='EcomPay Gateway'


def test_snapshot_no_invented_ranking():
    report={'channels':[dict(merchant_id='M',channel='WEB',as_of_date='2026-12-02',match_rate_denominator=10,exception_count=2,gross_collection_payment_count=10,fee_evidence_payment_count=9,effective_fee_pct=1,median_settlement_business_days=2)]}
    orders=[dict(merchant_id='M',channel='WEB',payment_method='COD',provider='JNT'),dict(merchant_id='M',channel='WEB',payment_method='CARD',provider='ONEPAY')]
    r=channel_recommendations('M',report,orders)[0]
    assert r['score'] is None and r['rank'] is None and r['recommendation']=='KEEP'
    assert r['observed_exception_rate_pct']==20 and r['exception_loss_rate_pct'] is None
    assert r['provider'] is None and r['vpbank_alternative']['product'] is None
    assert r['vpbank_alternative']['comparison']['tco_month_vnd'] is None
    assert 'complete_fee_evidence' in r['missing_inputs']
    with pytest.raises(ValueError): channel_recommendations('OTHER',report,orders)


@pytest.fixture(scope='module')
def api_env(tmp_path_factory):
    import json
    from datetime import datetime, timedelta, timezone
    from fastapi.testclient import TestClient
    from api.read_api import create_app
    from database.seed import seed_demo_data
    d = tmp_path_factory.mktemp('channel_recommendations')
    db, sessions = d/'app.sqlite', d/'sessions.json'
    seed_demo_data(db)
    expiry = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    sessions.write_text(json.dumps({'A'*43:{'user_id':'USR-001','expires_at':expiry},
                                    'B'*43:{'user_id':'USR-004','expires_at':expiry}}))
    return TestClient(create_app(db,sessions),raise_server_exceptions=False)


def test_api_auth_and_scope(api_env):
    path='/api/v1/merchants/MCH-018/channel-recommendations'
    assert api_env.get(path).status_code==401
    assert api_env.get(path,headers={'Authorization':'Bearer '+'B'*43}).status_code==403
    assert api_env.get(path+'?merchant_id=MCH-011',headers={'Authorization':'Bearer '+'A'*43}).status_code==403


def test_api_demo_merchants(api_env):
    for mid,token,n in [('MCH-018','A'*43,2),('MCH-011','B'*43,3)]:
        r=api_env.get(f'/api/v1/merchants/{mid}/channel-recommendations',headers={'Authorization':'Bearer '+token})
        assert r.status_code==200,r.text
        rows=r.json(); assert len(rows)==n
        assert all(x['merchant_id']==mid and x['rank'] is None and x['score'] is None and x['recommendation']=='KEEP' for x in rows)
        assert all(x['vpbank_alternative']['comparison']['tco_month_vnd'] is None for x in rows)
        for x in rows:
            print(mid,x['channel'],x['effective_fee_pct'],x['median_settlement_business_days'],x['observed_exception_rate_pct'],x['payment_methods'])
