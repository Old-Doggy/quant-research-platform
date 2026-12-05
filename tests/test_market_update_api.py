from threading import Event
from time import monotonic, sleep

import pandas as pd
from fastapi.testclient import TestClient

from api.main import app
from api.routers.market_update import local_updater
from portfolio_app.market_update.service import MarketUpdater
from portfolio_app.market_update.storage import MarketStorage


def test_local_job_progress_cancel_and_resume(tmp_path, monkeypatch):
    entered, release = Event(), Event()
    symbol = '000001.SZ'

    class FixtureProvider:
        capabilities = frozenset({'symbol_qfq'})

        def symbol_history(self, code, start, end, adjust):
            entered.set()
            if not release.wait(5):
                raise RuntimeError('fixture timed out')
            return pd.DataFrame([{
                'ts_code': code, 'trade_date': '20240102', 'open': 10, 'high': 11, 'low': 9,
                'close': 10, 'pre_close': 10, 'change': 0, 'pct_chg': 0, 'vol': 100, 'amount': 1,
            }])

    storage = MarketStorage(tmp_path / 'market', tmp_path / 'runtime')
    updater = MarketUpdater(storage, tmp_path / 'watchlist', {'akshare': FixtureProvider})
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(storage.data_root))
    app.dependency_overrides[local_updater] = lambda: updater
    path = '/api/market/update'
    args = {'source': 'akshare', 'symbol': symbol, 'end': '20240102'}

    def wait_for(client, url, state):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            result = client.get(url).json()
            if result['state'] == state:
                return result
            sleep(.02)
        raise AssertionError(result)

    try:
        with TestClient(app, base_url='http://127.0.0.1') as client:
            assert client.get(path + '/status').json()['latest'] is None
            assert client.post(path, json=args, headers={'Origin': 'https://example.test'}).status_code == 403
            assert client.post(path, json={**args, 'end': '20240230'}).status_code == 422
            for invalid_workers in (0, 9, 1.5):
                assert client.post(path, json={**args, 'workers': invalid_workers}).status_code == 422
            response = client.post(path, json={**args, 'workers': 6})
            assert response.status_code == 202
            assert response.json()['request']['workers'] == 6
            job_id = response.json()['job_id']
            url = path + '/' + job_id
            assert entered.wait(5)
            running = client.get(url).json()
            assert (running['skipped'], running['failed']) == (0, 0)
            assert (running['state'], running['done'], running['total'], running['current_symbol']) == (
                'running', 0, 1, symbol,
            )
            assert client.post(path, json=args).status_code == 409
            assert client.post(url + '/cancel', json={}).status_code == 202
            release.set()
            assert wait_for(client, url, 'cancelled')['updated_symbols'] == 0
            assert not storage.path('qfq', symbol).exists()
            resumed = client.post(path, json=args)
            assert resumed.status_code == 202 and resumed.json()['job_id'] == job_id
            assert resumed.json()['request']['workers'] == 1
            assert wait_for(client, url, 'succeeded')['done'] == 1
            overview = client.get(path + '/status').json()
            assert (overview['latest_date'], overview['coverage']) == ('20240102', 1)
            assert overview['last_success']['job_id'] == job_id
            assert (overview['daily_coverage']['latest_date'], overview['daily_coverage']['latest_count'],
                    overview['daily_coverage']['coverage_ratio']) == ('20240102', 1, 1)
            assert (overview['last_success']['skipped'], overview['last_success']['failed']) == (0, 0)
            assert overview['schema_excluded'] == []
            assert client.get(path + '/' + 'a' * 32).status_code == 404
            monkeypatch.setenv('PORTFOLIO_MODE', 'public')
            assert client.get(path + '/status').status_code == 404
            assert client.post(path, json=args).status_code == 404
    finally:
        release.set()
        app.dependency_overrides.pop(local_updater, None)
