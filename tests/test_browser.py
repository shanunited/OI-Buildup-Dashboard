"""Run the real frontend with mock API responses, without broker credentials."""
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
URL = 'http://127.0.0.1:18501'
EXPIRY = '2026-12-29'
points = [
    {'timestamp': '2026-12-23T09:15:00+05:30', 'spot_price': 24000, 'futures_price': 24020, 'futures_daily_change_oi_lots': 100, 'daily_change_oi_lots': 100},
    {'timestamp': '2026-12-23T09:20:00+05:30', 'spot_price': 24050, 'futures_price': 24070, 'futures_daily_change_oi_lots': 150, 'daily_change_oi_lots': 120},
]
responses = {
    '/api/instruments': {'items': [{'symbol': 'NIFTY 50', 'name': 'NIFTY 50'}]},
    '/api/expiries': {'expiries': [EXPIRY]},
    '/api/market/overview': {
        'instrument': {'symbol': 'NIFTY 50', 'name': 'NIFTY 50'}, 'expiry': EXPIRY,
        'spot': 24000, 'atm': 24000, 'market_open': True,
        'oi_trading_date': '2026-12-23', 'as_of': points[-1]['timestamp'],
        'rows': [{'strike_price': 24000, 'call_oi_lots': 1500, 'put_oi_lots': 2000,
                  'call_daily_change_oi_lots': 250, 'put_daily_change_oi_lots': -100}],
    },
    '/api/history': {'symbol': 'NIFTY 50', 'expiry': EXPIRY, 'trading_date': '2026-12-23',
                     'futures': points, 'options': {'CE': {'24000': points}, 'PE': {}}},
}


def main():
    server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'api.server:app',
                               '--host', '127.0.0.1', '--port', '18501'], cwd=ROOT)
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError('Test server exited')
            try:
                with urllib.request.urlopen(URL, timeout=1):
                    break
            except OSError:
                time.sleep(.2)
        else:
            raise RuntimeError('Test server failed to start')
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv('PLAYWRIGHT_CHROMIUM_PATH') or None)
            page = browser.new_page(viewport={'width': 1440, 'height': 950})
            errors = []
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.route('**/api/**', lambda route: route.fulfill(json=responses[urllib.parse.urlsplit(route.request.url).path]))
            page.goto(URL)
            page.locator('#login-view [data-theme-toggle]').click()
            assert page.locator('html').get_attribute('data-theme') == 'light'
            page.reload()
            assert page.locator('html').get_attribute('data-theme') == 'light'
            page.locator('#username').fill('test')
            page.locator('#password').fill('test')
            page.locator('#login-form button[type=submit]').click()
            page.locator('#dashboard').wait_for(state='visible')
            page.wait_for_function("document.querySelector('#price-chart canvas') !== null")
            page.locator('#analysis-archive summary').click()
            page.wait_for_function("document.querySelector('#change-profile-chart canvas') !== null")
            chart = "echarts.getInstanceByDom(document.querySelector('#price-chart .chart-canvas'))"
            def option():
                return page.evaluate(f'() => {chart}.getOption()')
            assert option()['series'][0]['lineStyle']['color'] == '#195caf'
            assert option()['xAxis'][0]['axisLabel']['color'] == '#506075'
            page.evaluate(f"{chart}.dispatchAction({{type:'dataZoom',start:20,end:80}})")
            page.locator('#dashboard [data-theme-toggle]').click()
            assert option()['series'][0]['lineStyle']['color'] == '#58a6ff'
            assert option()['dataZoom'][1]['start'] == 20
            page.locator('#dashboard [data-theme-toggle]').click()
            page.locator('#price-chart .chart-expand').click()
            assert page.locator('dialog[open]').evaluate('(el) => getComputedStyle(el).backgroundColor') == 'rgb(245, 247, 250)'
            page.keyboard.press('Escape')
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.locator('#dashboard [data-theme-toggle]').is_visible()
            assert not errors, errors
            browser.close()
        print('Browser regression test: PASS')
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__ == '__main__':
    main()
