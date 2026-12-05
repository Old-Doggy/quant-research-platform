import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from api.main import app
from api.routers import datasets
from api.services import local_catalog
from portfolio_app.data import read_market_file
from web_fixtures import seed_factor_store, seed_portfolio_store, seed_store


@pytest.fixture(autouse=True)
def isolated_catalog(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(tmp_path / 'data'))
    monkeypatch.setattr(datasets, 'FALLBACK_REGISTRY', tmp_path / 'fallback')


def test_demo_inventory_coverage_and_lineage(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'empty-registry'))
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    store = seed_store(tmp_path, monkeypatch)
    seed_factor_store(tmp_path, monkeypatch)
    seed_portfolio_store(tmp_path, monkeypatch)
    with TestClient(app) as client:
        items = client.get('/api/datasets').json()['items']
        assert len(items) == 2
        assert {row['id'] for row in items} == {'seeded-demo'}
        assert {row['source'] for row in items} == {'derived_from_runs'}
        assert {row['quality'] for row in items} == {'unknown'}
        mixed = next(row for row in items if row['version'] == 'v001')
        assert mixed['scope'] == 'mixed'
        assert mixed['rows'] is None and mixed['symbols'] is None
        assert mixed['rows_range'] == {'min': 300, 'max': 1144}
        assert mixed['symbols_range'] == {'min': 1, 'max': 4}
        factor_version = store.get('run-factor-demo')['context']['version']
        assert {row['version']: row['run_count'] for row in items} == {'v001': 2, factor_version: 1}

        response = client.get('/api/datasets/seeded-demo')
        assert response.status_code == 200
        detail = response.json()
        sample = read_market_file(Path('portfolio_app/sample_data/quant_demo_multi_symbol.csv'))
        assert detail['symbols'] == sorted([*sample.symbol.unique(), 'SYNTH_SINGLE'])
        assert detail['rows'] is None and detail['scope'] == 'mixed'
        assert detail['rows_range'] == mixed['rows_range']
        assert detail['sample_rows'] == len(sample) == 1185
        assert detail['quality_source'] == 'sample'
        assert detail['quality'] == {'status': '通过', 'issues': []}
        assert len(detail['coverage']) == 56
        assert sum(cell['days'] for cell in detail['coverage']) == 1185
        assert client.get('/api/datasets/seeded-demo/coverage').json()['items'] == detail['coverage']
        root = '/api/datasets/seeded-demo/runs'
        assert {run['run_id'] for run in client.get(root).json()['items']} == {
            'run-full-demo', 'run-factor-demo', 'run-portfolio-demo'}
        assert {run['run_id'] for run in client.get(root, params={'version': factor_version}).json()['items']} == {
            'run-factor-demo'}
        monkeypatch.setenv('PORTFOLIO_MODE', 'public')
        public = client.get('/api/datasets').json()['items']
        assert factor_version not in json.dumps(public)
        alias = next(row['version'] for row in public if row['version'] != 'v001')
        assert client.get(root, params={'version': alias}).json()['items'][0]['run_id'] == 'run-factor-demo'


def test_registry_priority_and_manifest_only_coverage(tmp_path, monkeypatch):
    from api.deps import get_run_store

    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    registry = tmp_path / 'state' / 'dataset_registry'
    registry.mkdir(parents=True)
    coverage = {'symbol': 'EXAMPLE', 'month': '2024-01', 'days': 5}
    records = [
        {'dataset_id': 'registered', 'version': 'v001', 'manifest': {
            'row_count': 12, 'quality_status': 'ok', 'coverage': [
                {**coverage, 'source_path': 'D:/private.csv'}], 'source_path': 'D:/private.csv'}},
        {'dataset_id': 'registered', 'version': 'v002', 'manifest': {}},
    ]
    (registry / 'index.json').write_text(json.dumps({'datasets': records}), encoding='utf-8')
    store = get_run_store()
    assert store.save('registered-run', kind='strategy', payload={},
                      context={'dataset_id': 'registered', 'version': 'v001', 'rows': 3})
    assert store.save('unknown-run', kind='strategy', payload={},
                      context={'dataset_id': 'run-only', 'version': None})
    with TestClient(app) as client:
        items = {(row['id'], row['version']): row for row in client.get('/api/datasets').json()['items']}
        assert len(items) == 3
        info = items['registered', 'v001']
        assert (info['source'], info['rows'], info['run_count']) == ('registry', 12, 1)
        run_only = items['run-only', None]
        assert run_only['rows'] is None and run_only['symbols'] is None
        root = '/api/datasets/registered'
        detail = client.get(root + '?version=v001')
        assert detail.json()['coverage'] == [coverage]
        assert 'private' not in detail.text
        assert client.get(root + '/coverage?version=v002').json() == {'items': []}
        assert client.get('/api/datasets/run-only').json()['coverage'] == []


def test_empty_inventory_and_unknown_dataset(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    with TestClient(app) as client:
        assert client.get('/api/datasets').json() == {'items': [], 'next_cursor': None}
        for path in ('/missing', '/missing/coverage', '/missing/runs'):
            response = client.get('/api/datasets' + path)
            assert response.status_code == 404
            assert response.json()['error']['code'] == 'DATASET_NOT_FOUND'


def test_coverage_classification_uses_actual_files_and_deduplicates(tmp_path, monkeypatch):
    import pandas as pd

    from portfolio_app.market_update.coverage import save_audit, scan_coverage
    from portfolio_app.market_update.jobs import local_updater

    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_MARKET_UPDATE_DIR', str(tmp_path / 'update'))
    storage = local_updater().storage
    target = '20240103'
    latest, stale, delisted, absent = ('000001.SZ', '000002.SZ', '000003.SZ', '000004.SZ')
    for symbol, day in ((latest, '20240104'), (stale, '20240102'), (delisted, '20240102')):
        path = storage.path('qfq', symbol)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({'trade_date': [day]}).to_parquet(path)
    listings = {latest: {'status': 'L'}, stale: {'status': 'L'}, delisted: {'status': 'D'}, absent: {'status': 'D'}}
    rows = scan_coverage(storage, target, listings=listings, target_symbols={latest}, historical_missing=[absent])
    save_audit(storage, target, rows)
    with TestClient(app) as client:
        detail = client.get('/api/datasets/local-daily').json()
        assert (detail['latest_date'], detail['target'], detail['current_count'], detail['total']) == ('20240104', target, 1, 3)
        assert (detail['stale'], detail['no_raw_count'], detail['excluded_count'], detail['local_excluded_count']) == (2, 4, 3, 2)
        assert detail['reasons'] == {'delisted': 2, 'no_upstream': 1, 'suspended': 0}
        assert (detail['eligible_current_count'], detail['eligible_count'], detail['universe_count']) == (1, 1, 4)



def test_local_catalog_and_registry_fallback(tmp_path, monkeypatch):
    from api.deps import get_run_store

    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    merged = tmp_path / 'data' / 'daily_qfq_merged'
    merged.mkdir(parents=True)
    expected = [f'{i:06d}.SZ' for i in range(1, 24)]
    for symbol in reversed(expected):
        (merged / f'{symbol}.parquet').touch()
    calls = []
    original = local_catalog.list_local_symbols

    def tracked(root, adjusted):
        calls.append(root)
        return original(root, adjusted=adjusted)

    monkeypatch.setattr(local_catalog, 'list_local_symbols', tracked)
    datasets.FALLBACK_REGISTRY.mkdir()
    acceptance = 'acceptance_20261106_upload'
    registry = {'datasets': [{'dataset_id': acceptance, 'version': 'v001', 'manifest': {
        'source_kind': 'user_import', 'quality_status': 'warning', 'source_path': 'D:/private.csv',
    }}]}
    (datasets.FALLBACK_REGISTRY / 'index.json').write_text(json.dumps(registry), encoding='utf-8')
    store = get_run_store()
    assert store.save('run-local-test', kind='strategy', payload={}, context={
        'dataset_id': 'local-daily', 'version': 'qfq-2024-02-26', 'as_of': '2024-02-26',
        'source': 'local_data', 'symbols': ['000001.SZ'],
    })

    with TestClient(app) as client:
        response = client.get('/api/datasets')
        assert response.status_code == 200
        items = {item['id']: item for item in response.json()['items']}
        assert items['local-daily'] == {
            'id': 'local-daily', 'version': 'qfq', 'as_of': None, 'rows': None, 'symbols': 23,
            'quality': 'unknown', 'source': 'local_data', 'run_count': 1, 'scope': 'catalog',
        }
        assert items[acceptance]['scope'] == 'manifest_only'
        manifest = client.get('/api/datasets/' + acceptance)
        assert manifest.json()['data_available'] is False
        assert manifest.json()['quality']['status'] == 'warning'
        assert manifest.json()['rows'] is None and manifest.json()['coverage'] == []
        assert 'private' not in manifest.text

        local = '/api/datasets/local-daily'
        detail = client.get(local).json()
        assert detail['symbol_count'] == 23
        assert detail['symbols_sample'] == expected[:20]
        assert detail['coverage'] == [] and detail['quality_source'] == 'not_computed'
        assert detail['freshness'] == 'unknown' and detail['unknown_count'] == 23
        assert client.get(local + '/symbols', params={'q': '00000', 'limit': 2}).json() == {'items': expected[:2]}
        assert client.get(local + '/symbols', params={'limit': 101}).status_code == 422
        lineage = client.get(local + '/runs?version=qfq').json()['items']
        assert [(run['run_id'], run['version']) for run in lineage] == [('run-local-test', 'qfq-2024-02-26')]
        assert calls == [merged.parent]

        primary = tmp_path / 'state' / 'dataset_registry'
        primary.mkdir(parents=True)
        (primary / 'index.json').write_text('{"datasets": []}', encoding='utf-8')
        assert {item['id'] for item in client.get('/api/datasets').json()['items']} == {'local-daily'}
        assert calls == [merged.parent]

        monkeypatch.setenv('PORTFOLIO_MODE', 'public')
        assert client.get(local).status_code == 404
        assert client.get(local + '/symbols').status_code == 404


def test_local_date_ignores_failed_and_superseded_updates(tmp_path, monkeypatch):
    import pandas as pd

    from portfolio_app.market_update.jobs import local_updater

    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    monkeypatch.setenv('PORTFOLIO_MARKET_UPDATE_DIR', str(tmp_path / 'update'))
    storage = local_updater().storage
    path = storage.path('qfq', '000001.SZ')
    path.parent.mkdir(parents=True)
    pd.DataFrame({'trade_date': ['20261112', '20261113']}).to_parquet(path)

    def record(key, state, date, **extra):
        storage.save(dict(job_id=key * 32, state=state, data_root=storage.data_root.as_posix(),
                          latest_date=date, errors={}, provider_errors={}, **extra))

    record('a', 'succeeded', '20261125', superseded_at='2026-11-25')
    record('b', 'failed', '20261124')
    with TestClient(app) as client:
        status = client.get('/api/market/update/status').json()
        assert status['local_as_of'] == '20261113'
        assert status['latest'] is None and status['last_success'] is None and status['latest_date'] is None
        card = client.get('/api/datasets').json()['items'][0]
        detail = client.get('/api/datasets/local-daily?version=qfq').json()
        assert card['as_of'] is None
        assert detail['as_of'] == status['local_as_of']
        assert detail['coverage'] == []
        assert detail['symbols_sample'] == ['000001.SZ']
        record('c', 'succeeded', '20261123')
        record('d', 'failed', '20261126')
        status = client.get('/api/market/update/status').json()
        assert status['latest']['job_id'] == status['last_success']['job_id'] == 'c' * 32
        assert status['latest_date'] == '20261123'
        assert status['local_as_of'] == '20261113'
        assert status['daily_coverage']['latest_date'] == '20261113'
        assert client.get('/api/datasets/local-daily').json()['latest_date'] == '20261113'


def test_local_coverage_partial_full_empty_and_cache(tmp_path, monkeypatch):
    import os
    from shutil import copyfile

    import pandas as pd

    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    directory = tmp_path / 'data' / 'daily_qfq_merged'
    directory.mkdir(parents=True)
    fixture = tmp_path / 'session.parquet'
    reading = local_catalog.parquet_latest_date
    reads = []

    def track(path):
        reads.append(path.name)
        return reading(path)

    monkeypatch.setattr(local_catalog, 'parquet_latest_date', track)
    endpoint = '/api/datasets/local-daily'
    count = 5757
    with TestClient(app) as client:
        empty = client.get(endpoint).json()
        assert (empty['freshness'], empty['latest_date'], empty['total_symbols'], empty['coverage_ratio']) == (
            'empty', None, 0, 0.0,
        )
        offset = 0
        for date, size in [('20261124', 3), ('20261113', 5483), ('20261112', 271)]:
            pd.DataFrame({'trade_date': [date]}).to_parquet(fixture)
            for i in range(offset, offset + size):
                copyfile(fixture, directory / f'{i:06d}.SZ.parquet')
            offset += size
        assert client.get('/api/datasets').json()['items'][0]['symbols'] == count
        assert reads == []
        partial = client.get(endpoint).json()
        assert (partial['latest_date'], partial['latest_count'], partial['total_symbols']) == ('20261124', 3, count)
        assert (partial['stale_date'], partial['stale_count'], partial['older_count']) == ('20261113', 5483, 271)
        assert partial['coverage_ratio'] == 3 / count and partial['freshness'] == 'partial'
        assert client.get(endpoint).json() == partial
        assert len(reads) == count

        pd.DataFrame({'trade_date': ['20261124']}).to_parquet(fixture)
        os.replace(fixture, directory / '000003.SZ.parquet')
        changed = client.get(endpoint).json()
        assert changed['latest_count'] == 4 and changed['stale_count'] == 5482
        assert reads[count:] == ['000003.SZ.parquet']

        other = tmp_path / 'full' / 'daily_qfq_merged'
        other.mkdir(parents=True)
        copyfile(directory / '000003.SZ.parquet', other / '000001.SZ.parquet')
        copyfile(directory / '000003.SZ.parquet', other / '000002.SZ.parquet')
        monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(other.parent))
        full = client.get(endpoint).json()
        assert (full['freshness'], full['latest_count'], full['total_symbols'], full['coverage_ratio']) == (
            'full', 2, 2, 1.0,
        )
        assert full['stale_count'] == full['older_count'] == full['unknown_count'] == 0

