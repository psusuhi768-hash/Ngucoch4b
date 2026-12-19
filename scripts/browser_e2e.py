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
            page.get_by_label('Backend Bearer token').fill(token)
            page.get_by_role('button',name='Connect / refresh session').click()
            page.get_by_text('Live session authenticated',exact=True).wait_for(timeout=30000)
            print('PASS: Live API session authenticated in Streamlit (token not printed).')
        else:
            print('NOTE: NICHE_API_TOKEN not set; checking shell/iframe rendering only.')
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
        browser.close()

if __name__=='__main__':
    try: main()
    except Exception as exc:
        print('FAIL:',type(exc).__name__,str(exc)); sys.exit(1)
