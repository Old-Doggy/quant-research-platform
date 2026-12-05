import json

from fastapi.testclient import TestClient
import pytest

from api.deps import get_run_store
from api.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path / 'state'))
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(tmp_path / 'unused-market-data'))
    with TestClient(app) as session:
        yield session


def test_empty_store_health_and_runs_are_read_only(client):
    health = client.get('/api/health')
    assert health.status_code == 200
    assert health.json()['read_only'] is True
    assert health.json()['web_state_dir'] == str(get_run_store().root)
    assert health.json()['runs'] == 0
    assert client.get('/api/runs').json() == {'items': [], 'next_cursor': None}
    assert client.post('/api/runs', json={}).status_code == 405


def test_health_can_report_local_data_freshness(client, monkeypatch):
    assert 'market_freshness' not in client.get('/api/health').json()
    status = client.get('/api/health?freshness=true')
    assert status.status_code == 200
    assert status.json()['market_freshness']['freshness'] == 'empty'
    assert status.json()['market_freshness']['latest_date'] is None
    assert status.json()['market_freshness']['total_symbols'] == 0
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    assert 'market_freshness' not in client.get('/api/health?freshness=true').json()


def test_one_run_metadata_and_manifest_summary(client):
    store = get_run_store()
    assert store.save('one', kind='strategy', payload={'metrics': {'return': .1}},
                      manifest={'checksum': 'local-hash', 'schema_version': 'run-manifest.v1',
                                'hashes': {'data': 'data-hash'}},
                      context={'dataset_id': 'demo', 'as_of': '2024-01-01', 'source_path': 'D:/secret'})
    listed = client.get('/api/runs').json()
    assert listed['items'][0]['run_id'] == 'one'
    response = client.get('/api/runs/one')
    assert response.status_code == 200
    assert response.json()['manifest']['checksum'] == 'local-hash'
    assert response.headers['cache-control'] == 'private, max-age=3600'
    assert 'source_path' not in response.text
    assert 'result' not in response.json()


def test_filter_and_cursor_pagination(client):
    store = get_run_store()
    for number in range(3):
        assert store.save(f'run-{number}', kind='strategy', payload={})
    assert store.save('factor', kind='factor', payload={})
    first = client.get('/api/runs', params={'kind': 'strategy', 'limit': 2}).json()
    second = client.get('/api/runs', params={'kind': 'strategy', 'limit': 2,
                                           'cursor': first['next_cursor']}).json()
    assert len(first['items']) == 2
    assert len(second['items']) == 1
    assert second['next_cursor'] is None
    assert len({row['run_id'] for row in first['items'] + second['items']}) == 3


def test_missing_corrupt_and_invalid_requests_use_error_contract(client):
    response = client.get('/api/runs/missing')
    assert response.status_code == 404
    assert response.json()['error']['code'] == 'RUN_NOT_FOUND'
    assert response.json()['error']['detail'] == {}
    assert client.get('/api/runs?limit=0').status_code == 422
    cursor = client.get('/api/runs?cursor=invalid')
    assert cursor.status_code == 400
    assert cursor.json()['error']['code'] == 'INVALID_CURSOR'
    store = get_run_store()
    assert store.save('broken', kind='strategy', payload={})
    (store.root / 'broken' / 'manifest.json').write_text('{broken', encoding='utf-8')
    assert client.get('/api/runs/broken').status_code == 404


def test_public_mode_withholds_private_fingerprints_and_params(client, monkeypatch):
    assert get_run_store().save('private', kind='strategy', payload={},
                                manifest={'checksum': 'secret-checksum', 'hashes': {'data': 'secret-data'}},
                                context={'dataset_id': 'demo', 'parameters': {'private_param': 13},
                                         'version': 'data-' + 'f' * 64})
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    for route in ('/api/runs', '/api/runs/private', '/api/health'):
        response = client.get(route)
        assert response.status_code == 200
        assert 'secret-checksum' not in response.text
        assert 'secret-data' not in response.text
        assert 'private_param' not in response.text
        assert 'f' * 64 not in response.text


def test_datasets_read_registry_index_without_scanning_sources(client, tmp_path):
    registry = tmp_path / 'state' / 'dataset_registry'
    registry.mkdir(parents=True)
    index = {'schema_version': 1, 'datasets': [{'dataset_id': 'demo', 'version': 'v001',
             'manifest': {'end_date': '2024-01-01', 'row_count': 12, 'symbol_count': 2,
                          'quality_status': 'ok', 'source_path': 'D:/private'}}]}
    (registry / 'index.json').write_text(json.dumps(index), encoding='utf-8')
    response = client.get('/api/datasets')
    assert response.status_code == 200
    assert response.json()['items'] == [{'id': 'demo', 'version': 'v001', 'as_of': '2024-01-01',
                                         'rows': 12, 'symbols': 2, 'quality': 'ok',
                                         'source': 'registry', 'run_count': 0}]
    assert 'private' not in response.text


def test_cors_only_allows_localhost_origins(client):
    for origin in ('http://localhost:5173', 'http://127.0.0.1:5173'):
        response = client.get('/api/health', headers={'Origin': origin})
        assert response.headers['access-control-allow-origin'] == origin
    response = client.get('/api/health', headers={'Origin': 'https://example.com'})
    assert 'access-control-allow-origin' not in response.headers
