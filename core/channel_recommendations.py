"""Alpha channel diagnostics and conservative ranking (BA RULE-23--26).

Observed sandbox metrics are not verified commercial offers. No automatic
recommendation to change a provider; commercial inputs must be verified.
"""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from numbers import Integral, Real
from datetime import date

WEIGHTS = {'effective_fee_pct': Decimal('0.35'),
           'median_settlement_business_days': Decimal('0.30'),
           'exception_loss_rate_pct': Decimal('0.20'),
           'automation_score': Decimal('0.15')}
NON_DIRECT_CHANNELS = {'GRAB', 'LAZADA', 'SFOOD', 'SHOPEE', 'TIKTOK', 'COD', 'CASH', 'ESCROW', 'MARKETPLACE'}
MAX_VND = 2**63 - 1
GATES = ('coverage_verified', 'rail_verified', 'registration_verified',
         'evidence_verified', 'consent_verified', 'fee_sla_verified')


def _int(v):
    return isinstance(v, Integral) and not isinstance(v, bool) and 0 <= v <= MAX_VND


def _metric(v, ceiling):
    if isinstance(v, bool) or not isinstance(v, (Real, Decimal)):
        return None
    try:
        d = Decimal(str(v))
        return d if d.is_finite() and 0 <= d <= ceiling else None
    except (InvalidOperation, ValueError, OverflowError):
        return None


def monthly_tco(mix, rental_vnd, allocated_integration_vnd, ops_vnd):
    """Estimated monthly service TCO. Each mix row specifies gross volume,
    transaction count, percent/fixed service fees and VAT bps on those fees.
    All money inputs integer VND; round the monthly estimate once, half-up.
    Unknown inputs -> None; never impute missing fee/VAT as zero.
    """
    if not isinstance(mix, list) or not mix or not all(_int(v) for v in
            (rental_vnd, allocated_integration_vnd, ops_vnd)):
        return None
    total = Decimal(int(rental_vnd) + int(allocated_integration_vnd) + int(ops_vnd))
    for row in mix:
        keys = ('volume_vnd', 'transaction_count', 'percent_bps', 'fixed_fee_vnd', 'vat_bps')
        if not isinstance(row, dict) or not all(_int(row.get(k)) for k in keys):
            return None
        v, n, b, f, vat = (int(row[k]) for k in keys)
        if b > 10000 or vat > 10000 or (n == 0 and v != 0):
            return None
        fee = Decimal(v) * b / 10000 + Decimal(n) * f
        total += fee * (1 + Decimal(vat) / 10000)
    return int(total.quantize(Decimal('1'), rounding=ROUND_HALF_UP)) if total <= MAX_VND else None


def rank_candidates(candidates):
    """Rank only explicitly verified comparable cohorts, not raw sandbox rows.
    Separate TCO eligibility from four-metric ranking. A singleton is not a
    comparison. Equal scores share a rank; no automatic CHANGE decision.
    """
    result = []
    groups = defaultdict(list)
    for row in candidates:
        r = dict(row, eligible_for_ranking=False, eligible_for_recommendation=False,
                 score=None, rank=None)
        missing = set(row.get('missing_inputs') or [])
        for k in GATES:
            if row.get(k) is not True:
                missing.add(k)
        group_keys = ('merchant_id', 'as_of_date', 'comparison_group', 'payment_rail')
        for k in (*group_keys, 'candidate_id'):
            if not isinstance(row.get(k), str) or not row[k].strip():
                missing.add(k)
        for k in ('monthly_transactions', 'monthly_volume_vnd'):
            if not _int(row.get(k)) or row[k] == 0:
                missing.add(k)
        try:
            date.fromisoformat(row['as_of_date'])
        except (KeyError, TypeError, ValueError):
            missing.add('as_of_date')
        metrics = {k: _metric(row.get(k), Decimal(3660 if k == 'median_settlement_business_days' else 100)) for k in WEIGHTS}
        if metrics['automation_score'] not in (Decimal(0), Decimal(50), Decimal(100)):
            metrics['automation_score'] = None
        for k, v in metrics.items():
            if v is None:
                missing.add(k)
        # Missing TCO is not a fifth ranking metric. It blocks comparative
        # recommendations, and is reported even when ranking is possible.
        rank_missing = missing - {'tco_month_vnd'}
        if not rank_missing:
            key = tuple(row[k] for k in (*group_keys, 'monthly_transactions', 'monthly_volume_vnd'))
            groups[key].append((r, metrics))
        if not _int(row.get('tco_month_vnd')):
            missing.add('tco_month_vnd')
        r['missing_inputs'] = sorted(missing)
        result.append(r)
    for group in groups.values():
        if len({r['candidate_id'] for r, _ in group}) != len(group):
            for r, _ in group:
                r['missing_inputs'] = sorted(set(r['missing_inputs']) | {'duplicate_candidate_id'})
            continue
        if len(group) < 2:
            for r, _ in group:
                r['missing_inputs'] = sorted(set(r['missing_inputs']) | {'comparable_candidate'})
            continue
        for r, metrics in group:
            score = Decimal(0)
            for k, weight in WEIGHTS.items():
                vals = [m[k] for _, m in group]
                lo, hi = min(vals), max(vals)
                component = (metrics[k] if k == 'automation_score' else
                             Decimal(100) if lo == hi else (hi - metrics[k]) / (hi - lo) * 100)
                score += weight * component
            r['score'] = float(score.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP))
            r['eligible_for_ranking'] = True
            # This flag means TCO comparison input available, not an approval
            # to switch; actual decision still requires evidence and user need.
            r['eligible_for_recommendation'] = all(_int(x.get('tco_month_vnd')) for x, _ in group)
        for r, _ in group:
            r['rank'] = 1 + sum(x['score'] > r['score'] for x, _ in group)
    return result


def vpbank_options(channel, methods):
    """Mapping only from BTC VPBank snapshot, read 2026-12-07. Not an offer."""
    options = []
    for method in sorted(set(methods)):
        product = None
        if channel not in NON_DIRECT_CHANNELS and method not in {'COD', 'ESCROW', 'CASH'}:
            if method in {'VIETQR', 'TRANSFER'}:
                product = 'MerchantQR / QR Payment'
            elif channel == 'POS' and method == 'CARD':
                product = 'POS / SmartPOS / SoftPOS'
            elif channel == 'WEB' and method in {'CARD', 'EWALLET', 'QR_GATEWAY'}:
                product = 'EcomPay Gateway'
        options.append(dict(payment_method=method, product=product,
            source_date='2026-12-07', source_url=None, assumption=True,
            condition_to_win=('Xác minh rail, điều kiện đăng ký, phí, SLA, dữ liệu đối soát và TCO cùng nhu cầu.'
                              if product else 'Không có phương án thay thế trực tiếp được xác minh trong snapshot BTC.')))
    return options


def channel_recommendations(merchant_id, report, orders):
    """Read-only scoped Alpha recommendation view. No verified commercial
    cohort / automation evidence supplied by BTC; fail closed on rank.
    """
    channels = report['channels']
    if any(r['merchant_id'] != merchant_id for r in [*channels, *orders]):
        raise ValueError('Mixed merchant input')
    result = []
    for m in channels:
        ch = m['channel']
        rows = [r for r in orders if r['channel'] == ch]
        methods = sorted({r['payment_method'] for r in rows if r.get('payment_method')})
        providers = sorted({r['provider'] for r in rows if r.get('provider')})
        options = vpbank_options(ch, methods)
        products = {o['product'] for o in options if o['product']}
        n, exc = m.get('match_rate_denominator'), m.get('exception_count')
        observed = float((Decimal(int(exc)) * 100 / Decimal(int(n))).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)) if _int(n) and n and _int(exc) and exc <= n else None
        gross_n, fee_n = m.get('gross_collection_payment_count'), m.get('fee_evidence_payment_count')
        missing = ['verified_comparison_cohort', 'verified_payment_rail_coverage', 'verified_automation_score',
                   'verified_commercial_fee_sla', 'verified_registration_conditions', 'verified_reconciliation_evidence',
                   'verified_consent_scope', 'tco_month_vnd', 'exception_loss_rate_definition']
        if not _int(gross_n) or not gross_n or fee_n != gross_n:
            missing.append('complete_fee_evidence')
        if m.get('effective_fee_pct') is None: missing.append('effective_fee_pct')
        if m.get('median_settlement_business_days') is None: missing.append('median_settlement_business_days')
        result.append(dict(merchant_id=merchant_id, channel=ch, provider=providers[0] if len(providers)==1 else None,
            as_of_date=m['as_of_date'], eligible_for_ranking=False, eligible_for_recommendation=False, score=None, rank=None,
            effective_fee_pct=m.get('effective_fee_pct'), median_settlement_business_days=m.get('median_settlement_business_days'),
            exception_loss_rate_pct=None, observed_exception_rate_pct=observed,
            observed_exception_rate_basis='EXCEPTIONS_OVER_MATCH_ELIGIBLE_ORDERS_EXCLUDING_CASH_ANCHORS',
            automation_score=None, tco_month_vnd=None, recommendation='KEEP',
            rationale='Giữ kênh hiện tại có điều kiện; chưa đủ dữ liệu so sánh để xếp hạng hoặc đề xuất chuyển kênh.',
            missing_inputs=sorted(missing), payment_methods=methods, payment_method_basis='UNAMBIGUOUS_OBSERVED_ORDER_METHODS',
            fee_metric_basis=m.get('fee_metric_basis'), gross_collection_payment_count=gross_n,
            fee_evidence_payment_count=fee_n, settlement_speed_sample_count=m.get('settlement_speed_sample_count'),
            vpbank_alternative=dict(product=next(iter(products)) if len(products)==1 and all(o['product'] for o in options) else None,
                source_url=None, source_date='2026-12-07', assumption=True,
                condition_to_win='Chỉ xem xét thay đổi khi rail, coverage, SLA, TCO và dữ liệu đối soát được xác minh tốt hơn hiện tại.',
                comparison=dict(options=options, fee_pct=None, settlement_business_days=None, tco_month_vnd=None,
                    source_document='BTC docs/vpbank-merchant-services-snapshot.md'))))
    return result
