"""Integer-VND comparison policy (BA RULE-15 / US-10).

Rounding tolerance is not a general money tolerance. The optional proof inputs
are internal, verified contract/line inputs, not API or LLM parameters. Where
sources cannot prove the rounding basis, keep the raw discrepancy unresolved.
"""
from numbers import Integral

ROUNDABLE = frozenset({'payment_fee', 'commission', 'withholding', 'vat'})


def compare_vnd(expected_vnd, observed_vnd, component, scope='order', *,
                verified_bases=None, verified_bps=None):
    """Compare exact VND, accepting only reproducible split-vs-total rounding.

    verified_bases and verified_bps must be independently established by the
    caller from the applicable contract and the same underlying source records.
    No rounding proof is inferred from a small delta alone. Supports a limited
    proof of percentage half-up / VAT floor, not fixed-fee or rail mismatches.
    """
    if any(not isinstance(v, Integral) or isinstance(v, bool)
           for v in (expected_vnd, observed_vnd)):
        raise ValueError('Money must be integer VND')
    if scope not in {'order', 'batch'}:
        raise ValueError('Invalid comparison scope')
    raw = int(observed_vnd) - int(expected_vnd)
    limit = (1 if scope == 'order' else 5) if component in ROUNDABLE else 0
    candidate = 0 < abs(raw) <= limit
    out = dict(raw_difference_vnd=raw, tolerance_limit_vnd=limit,
               rounding_candidate=candidate, rounding_verified=False,
               effective_difference_vnd=raw, reason='EXACT_MATCH' if raw == 0 else 'UNRESOLVED_DIFFERENCE')
    if not candidate or verified_bases is None or verified_bps is None:
        return out
    bases = tuple(verified_bases)
    if (not isinstance(verified_bps, Integral) or isinstance(verified_bps, bool)
            or not 0 <= verified_bps <= 10000 or len(bases) < 2
            or any(not isinstance(v, Integral) or isinstance(v, bool) or v < 0 for v in bases)):
        raise ValueError('Invalid verified rounding inputs')
    bps = int(verified_bps)
    def calc(amount):
        if component == 'vat':
            return (int(amount) * bps) // (10000 + bps)
        return (int(amount) * bps + 5000) // 10000
    total = calc(sum(int(x) for x in bases))
    split = sum(calc(x) for x in bases)
    # Contractual aggregate must agree with expected, and the alternate documented
    # calculation must reproduce the observed amount exactly.
    if int(expected_vnd) == total and int(observed_vnd) == split:
        out.update(rounding_verified=True, effective_difference_vnd=0,
                   reason='VERIFIED_SPLIT_VS_AGGREGATE_ROUNDING')
    return out
