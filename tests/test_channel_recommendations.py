import pytest
from agent.channel_recommendations import score_channels, vpbank_alternative


def row(name, **overrides):
    base = {"channel": name, "payment_rail": "POS_CARD", "payment_rail_verified": True, "payment_method_fit": True,
            "coverage_verified": True, "consent_valid": True,
            "evidence_integration_verified": True, "merchant_id":"MCH-018", "period_start":"2026-12-01",
            "period_end":"2026-12-31", "monthly_volume_vnd":10000000, "use_case":"CARD_PRESENT",
            "effective_fee_pct": 1.5,
            "settlement_speed_business_days": 2, "exception_loss_rate_pct": 1.0,
            "automation_score": 100, "tco_vnd_month": 1_000_000}
    base.update(overrides)
    return base


def test_channel_rank_requires_all_metrics_and_gates():
    result = score_channels([row("A"), row("B", effective_fee_pct=2.0)])
    assert result["status"] == "RANKED"
    assert result["ranking"][0]["channel"] == "A"
    assert result["ranking"][0]["score"] == 100


def test_unknown_metrics_are_not_scored_as_zero():
    result = score_channels([row("A", automation_score=None), row("B", consent_valid=False)])
    assert result["status"] == "NOT_RANKABLE"
    assert len(result["excluded"]) == 2


def test_tied_metrics_score_100_and_vpbank_mapping_is_conditional():
    result = score_channels([row("A"), row("B")])
    assert all(x["score"] == 100 for x in result["ranking"])
    assert vpbank_alternative({"channel": "WEB", "payment_rail": None})["status"] == "UNKNOWN"
    assert vpbank_alternative({"channel": "WEB", "payment_rail": "WEB_CARD"})["candidate"] == "EcomPay"
    assert vpbank_alternative({"channel": "SHOPEE"})["candidate"] is None


@pytest.mark.parametrize("bad",[float("nan"),float("inf"),float("-inf"),True,-0.1,101])
def test_invalid_numeric_metrics_are_excluded(bad):
    result=score_channels([row("BAD",effective_fee_pct=bad)])
    assert result["status"]=="NOT_RANKABLE"
    assert result["ranking"]==[]


def test_invalid_speed_automation_and_tco_are_excluded():
    for overrides in ({"settlement_speed_business_days":float("inf")},
                      {"settlement_speed_business_days":-1},
                      {"automation_score":25},
                      {"automation_score":True},
                      {"tco_vnd_month":float("nan")},
                      {"tco_vnd_month":-1}):
        result=score_channels([row("BAD",**overrides)])
        assert result["status"]=="NOT_RANKABLE"
        assert result["ranking"]==[]


def test_unrepresentably_large_integer_is_rejected_without_overflow():
    result=score_channels([row("BAD",effective_fee_pct=10**10000)])
    assert result["status"]=="NOT_RANKABLE"


def test_extreme_finite_settlement_speed_never_produces_infinite_score():
    result=score_channels([row("EXTREME",settlement_speed_business_days=1e308),
                           row("BASE",settlement_speed_business_days=0)])
    assert result["status"]=="RANKED"
    assert [x["channel"] for x in result["ranking"]]==["BASE"]
    assert all(0 <= x["score"] <= 100 for x in result["ranking"])
    assert any(x["reason"]=="METRIC_OUT_OF_RANGE" for x in result["excluded"])


def test_channel_ranking_requires_comparable_merchant_period_volume_and_use_case():
    result=score_channels([row("A"),row("B",merchant_id="MCH-011")])
    assert result["status"]=="NOT_RANKABLE"
    result=score_channels([row("A",payment_rail_verified=False)])
    assert result["status"]=="NOT_RANKABLE"


def test_cod_never_maps_to_pos_even_if_payment_rail_is_mislabeled():
    result=vpbank_alternative({"channel":"COD","payment_rail":"POS_CARD"})
    assert result["candidate"] is None
    assert result["status"]=="NO_DIRECT_EQUIVALENT_IN_SUPPLIED_SNAPSHOT"


def test_invalid_payment_rail_type_fails_closed():
    from agent.channel_recommendations import vpbank_alternative
    result=vpbank_alternative({"channel":"WEB","payment_rail":[]})
    assert result["candidate"] is None
    assert result["status"]=="UNKNOWN"


def test_duplicate_candidates_are_not_ranked_twice():
    from agent.channel_recommendations import score_channels
    row={"merchant_id":"MCH-018","channel":"WEB","candidate_id":"WEB-1",
         "period_start":"2026-11-01","period_end":"2026-11-30","use_case":"ECOM",
         "payment_method_fit":True,"payment_rail_verified":True,"payment_rail":"WEB_CARD",
         "coverage_verified":True,"consent_valid":True,"evidence_integration_verified":True,
         "effective_fee_pct":1.2,"settlement_speed_business_days":2,
         "exception_loss_rate_pct":0.2,"automation_score":50,"tco_vnd_month":1000,
         "monthly_volume_vnd":100000}
    result=score_channels([row,{**row}])
    assert len(result["ranking"])<=1
    assert any(x["reason"]=="DUPLICATE_CHANNEL_CANDIDATE" for x in result["excluded"])


def test_invalid_period_is_not_ranked():
    from agent.channel_recommendations import score_channels
    row={"merchant_id":"MCH-018","channel":"WEB","period_start":"bad","period_end":"2026-11-30",
         "use_case":"ECOM","payment_method_fit":True,"payment_rail_verified":True,"payment_rail":"WEB_CARD",
         "coverage_verified":True,"consent_valid":True,"evidence_integration_verified":True,
         "effective_fee_pct":1.2,"settlement_speed_business_days":2,
         "exception_loss_rate_pct":0.2,"automation_score":50,"tco_vnd_month":1000,"monthly_volume_vnd":100000}
    assert score_channels([row])["status"]=="NOT_RANKABLE"


def test_cod_with_malformed_rail_still_has_no_direct_vpbank_equivalent():
    result=vpbank_alternative({"channel":"COD","payment_rail":[]})
    assert result["status"]=="NO_DIRECT_EQUIVALENT_IN_SUPPLIED_SNAPSHOT"
    assert result["candidate"] is None
