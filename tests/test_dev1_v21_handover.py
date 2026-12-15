import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_bundled_dev1_handover_is_the_official_phase_113_source():
    samples=json.loads((ROOT/'handover'/'api_samples_2c69a74.json').read_text(encoding='utf-8'))
    assert samples['source_commit']=='2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af'
    assert len(samples['captures'])==71
    assert (ROOT/'handover'/'api_contract_v2.1.md').is_file()
    assert (ROOT/'handover'/'openapi.generated_2c69a74.json').is_file()


def test_api_contract_uses_v21_proposal_and_us06_names():
    contract=(ROOT/'docs'/'api_contract.md').read_text(encoding='utf-8')
    assert 'API Specification v2.1' in contract
    assert '`proposal_version` in response vs `expected_version` in request' in contract
    for field in ('display_status','l2_checker_available','eligible_l2_checker_count','can_approve_l2'):
        assert field in contract
    assert '2c69a74b596cf7f1e6de9dd2ccf0ded55b1e15af' in contract
