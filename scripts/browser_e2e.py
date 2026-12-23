"""Browser smoke for a running NICHE Streamlit + PO component.

Start Backend and Streamlit first. If NICHE_API_TOKEN is set, the script selects Live API,
connects the token through the Streamlit server-side input, and checks authenticated rendering.
It never prints or stores the token and does not perform Governance writes.

Run: python scripts/browser_e2e.py --url http://127.0.0.1:8501
Requires: pip install playwright && playwright install chromium
"""
from __future__ import annotations
import argparse, os, sys
from playwright.sync_api import sync_playwright



def _send_bridge_config(page, config):
    page.locator('iframe[title="app.niche_po_frontend"]').evaluate("""(iframe, config) => {
      if (!iframe.contentWindow) throw new Error('NICHE PO iframe window is unavailable.');
      iframe.contentWindow.postMessage({
        isStreamlitMessage: true,
        type: 'streamlit:render',
        args: { bridge_config: config }
      }, '*');
    }""", config)


def _snapshot(merchant_id, total_orders, order_id):
    return {
        'mode': 'api',
        'merchant_id': merchant_id,
        'merchant_name': 'E2E scoped merchant',
        'dashboard': {
            'summary': {
                'merchant_id': merchant_id,
                'as_of_date': '2026-12-23',
                'total_orders': total_orders,
                'matched_orders': 0,
                'match_rate_pct': 0,
                'expected_revenue_vnd': 0,
                'actual_received_vnd': 0,
                'open_exposure_vnd': 0,
            },
            'orders': ([{'merchant_id': merchant_id, 'order_id': order_id, 'status': 'NEEDS_REVIEW'}] if order_id else []),
            'exceptions': [], 'watchlist': [], 'proposals': [], 'channels': [],
            'channel_recommendations': [], 'consents': [], 'audit': [],
            'cash_alerts': [{'merchant_id': merchant_id, 'alert_type': 'CASH_TEST', 'difference_vnd': 0}],
        },
        'evidence': [],
    }


def run_context_reset_scenarios(page, frame):
    # Establish tenant A, switch context to tenant B, then exercise null/mismatched
    # snapshots at the same context version and finally recover with a valid snapshot.
    cfg = {'mode': 'api', 'role': 'ACCOUNTANT', 'context_version': 710,
           'merchant_id': 'MCH-018', 'ui_payload': _snapshot('MCH-018', 17, 'E2E-OLD-018')}
    _send_bridge_config(page, cfg)
    frame.locator('#niche-verified-backend-panel').get_by_text('17', exact=True).wait_for(timeout=10000)

    cfg = {'mode': 'api', 'role': 'ACCOUNTANT', 'context_version': 711,
           'merchant_id': 'MCH-011', 'ui_payload': _snapshot('MCH-011', 3, 'E2E-NEW-011')}
    _send_bridge_config(page, cfg)
    frame.locator('#niche-verified-backend-panel').get_by_text('3', exact=True).wait_for(timeout=10000)
    if frame.locator('#main-content').get_by_text('E2E-OLD-018', exact=False).count():
        raise RuntimeError('Tenant isolation failed: previous merchant order remains visible.')
    print('PASS browser scenario (synthetic bridge): context reset + tenant isolation')

    # Same context version: null snapshot must still clear the prior tenant state.
    cfg = {'mode': 'api', 'role': 'ACCOUNTANT', 'context_version': 711,
           'merchant_id': 'MCH-011', 'ui_payload': None}
    _send_bridge_config(page, cfg)
    frame.get_by_text('Live API snapshot is missing, null, or mismatched.', exact=False).wait_for(timeout=10000)
    if frame.locator('#main-content').get_by_text('E2E-NEW-011', exact=False).count() or frame.get_by_text('3', exact=True).count():
        raise RuntimeError('Fail-closed failed: stale tenant data remained after null snapshot.')
    print('PASS browser scenario (synthetic bridge): missing/null snapshot at unchanged context version')

    # A payload for another merchant must be rejected even if bridge merchant_id differs.
    cfg = {'mode': 'api', 'role': 'ACCOUNTANT', 'context_version': 711,
           'merchant_id': 'MCH-018', 'ui_payload': _snapshot('MCH-011', 99, 'E2E-MISMATCH')}
    _send_bridge_config(page, cfg)
    frame.get_by_text('Live API snapshot is missing, null, or mismatched.', exact=False).wait_for(timeout=10000)
    if frame.locator('#main-content').get_by_text('E2E-MISMATCH', exact=False).count() or frame.get_by_text('99', exact=True).count():
        raise RuntimeError('Fail-closed failed: mismatched merchant snapshot was rendered.')
    print('PASS browser scenario (synthetic bridge): mismatched merchant snapshot rejected')

    # Valid recovery without changing context_version must render the new verified snapshot.
    cfg = {'mode': 'api', 'role': 'ACCOUNTANT', 'context_version': 711,
           'merchant_id': 'MCH-018', 'ui_payload': _snapshot('MCH-018', 5, 'E2E-RECOVER-018')}
    _send_bridge_config(page, cfg)
    frame.locator('#niche-verified-backend-panel').get_by_text('5', exact=True).wait_for(timeout=10000)
    if frame.locator('#main-content').get_by_text('E2E-RECOVER-018', exact=False).count() == 0:
        # The queue may render the order only in its view; verified panel should still identify merchant.
        frame.get_by_text('MCH-018', exact=True).wait_for(timeout=5000)
    print('PASS browser scenario (synthetic bridge): valid snapshot recovery')

    # Same envelope but a foreign summary: do not render its financial values.
    foreign = _snapshot('MCH-018', 88, 'E2E-FOREIGN')
    foreign['dashboard']['summary']['merchant_id'] = 'MCH-011'
    cfg = {'mode': 'api', 'role': 'ACCOUNTANT', 'context_version': 711,
           'merchant_id': 'MCH-018', 'ui_payload': foreign}
    _send_bridge_config(page, cfg)
    frame.get_by_text('Live API snapshot is missing, null, or mismatched.', exact=False).wait_for(timeout=10000)
    if frame.locator('#niche-verified-backend-panel').count():
        raise RuntimeError('Foreign summary was rendered.')
    print('PASS browser scenario (synthetic bridge): foreign summary blocked')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:8501')
    parser.add_argument('--headed',action='store_true')
    args=parser.parse_args()
    errors=[]
    token=os.getenv('NICHE_API_TOKEN')
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=not args.headed)
        page=browser.new_page(viewport={'width':1440,'height':1000})
        page.on('pageerror',lambda err: errors.append(str(err)))
        response=page.goto(args.url,wait_until='domcontentloaded',timeout=60000)
        if response is not None and response.status>=400:
            raise RuntimeError(f'Streamlit returned HTTP {response.status}')
        page.get_by_text('NICHE · Integration',exact=True).wait_for(timeout=30000)
        if token:
            page.get_by_text('Live API',exact=True).click()
            page.get_by_label('Backend Bearer token', exact=True).fill(token)
            page.get_by_role('button',name='Connect / refresh session').click()
            page.get_by_text('Live session authenticated',exact=True).wait_for(timeout=30000)
            print('PASS: Live API session authenticated in Streamlit (token not printed).')
        else:
            print('NOTE: NICHE_API_TOKEN not set; checking shell/iframe rendering only.')
        page.frame_locator('iframe[title="app.niche_po_frontend"]').locator('#main-content').wait_for(state='attached', timeout=180000)
        frame=None
        for candidate in page.frames:
            try:
                if candidate.locator('#main-content').count():
                    frame=candidate
                    break
            except Exception:
                pass
        if frame is None:
            sidebar_error=page.locator('[data-testid="stAlert"]')
            detail=sidebar_error.first.inner_text(timeout=2000) if sidebar_error.count() else 'No PO iframe found.'
            raise RuntimeError(f'PO frontend iframe did not render #main-content. {detail}')
        frame.locator('#main-content').wait_for(state='attached',timeout=15000)
        if token:
            panel = frame.locator('#niche-verified-backend-panel')
            panel.get_by_text('Verified backend data · LIVE API', exact=True).wait_for(timeout=180000)
            expected_merchant = os.getenv('NICHE_EXPECTED_MERCHANT')
            if expected_merchant:
                panel.get_by_text(expected_merchant, exact=True).wait_for(timeout=10000)
                print('PASS: actual Live API merchant scope', expected_merchant)
        # Exercise every top-level, read-only PO view; no Governance/Consent writes are sent.
        for nav_id in ('dashboard','queue','pending','channels','consent'):
            button=frame.locator(f'[data-nav="{nav_id}"]')
            button.wait_for(state='visible',timeout=10000)
            button.click()
            frame.locator('#main-content').wait_for(state='visible',timeout=5000)
            page.wait_for_timeout(150)
            print(f'PASS browser navigation: {nav_id}')
        if errors:
            raise RuntimeError('Browser JavaScript errors: '+' | '.join(errors))
        print('PASS: Streamlit page and PO read-only views rendered without JavaScript errors.')
        if token:
            # A Live integration must render the real merchant context, not silently fall back to fixtures.
            if page.get_by_text('Live session authenticated',exact=True).count()!=1:
                raise RuntimeError('Live session indicator missing after connect.')
            run_context_reset_scenarios(page, frame)
            if errors:
                raise RuntimeError('Browser JavaScript errors after all scenarios: '+' | '.join(errors))
        browser.close()

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('FAIL:',type(exc).__name__,str(exc)); sys.exit(1)
