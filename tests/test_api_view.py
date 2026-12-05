import json

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.deps import get_run_store
from web_fixtures import seed_factor_store, seed_portfolio_store, seed_store


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = seed_store(tmp_path, monkeypatch)
    app.dependency_overrides[get_run_store] = lambda: store
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_run_store, None)


def test_strategy_view_api_and_public_redaction(monkeypatch, client):
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    response = client.get('/api/runs/run-full-demo/view')
    assert response.status_code == 200
    view = response.json()
    assert view['schema'] == 'result-view.v1'
    provenance = json.dumps(view['provenance'], ensure_ascii=False)
    assert 'sha256' not in provenance
    assert 'params_hash' not in provenance
    assert 'path' not in provenance
    json.dumps(view, allow_nan=False)


def test_missing_run(client):
    response = client.get('/api/runs/run-does-not-exist/view')
    assert response.status_code == 404
    assert response.json()['error']['code'] == 'RUN_NOT_FOUND'


def test_series_and_tables(client, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    series = client.get('/api/runs/run-full-demo/series/nav').json()
    assert len(series['points']) == 300
    assert series['downsample'] is False
    assert client.get('/api/runs/run-full-demo/series/invalid').status_code == 422
    assert client.get('/api/runs/missing/series/nav').json()['error']['code'] == 'RUN_NOT_FOUND'
    first = client.get('/api/runs/run-full-demo/tables/trades?limit=5').json()
    assert len(first['rows']) == 5
    second = client.get('/api/runs/run-full-demo/tables/trades', params={'limit': 5, 'cursor': first['next_cursor']}).json()
    assert len(second['rows']) == 5
    assert first['rows'] != second['rows']
    assert len(client.get('/api/runs/run-full-demo/tables/positions').json()['rows']) == 24
    assert client.get('/api/runs/run-full-demo/tables/trades?limit=201').status_code == 422
    invalid = client.get('/api/runs/run-full-demo/tables/trades?cursor=bad')
    assert invalid.status_code == 400
    assert invalid.json()['error']['code'] == 'INVALID_CURSOR'
    assert client.get('/api/runs/run-full-demo/tables/invalid').status_code == 422
    for value in (series, first, second):
        serialized = json.dumps(value)
        assert 'sha256' not in serialized and 'path' not in serialized and 'parameters' not in serialized


def test_series_downsample_and_empty(client):
    store = app.dependency_overrides[get_run_store]()
    curve = [{'date': str(i), 'nav': float(i)} for i in range(5000)]
    curve[2000]['nav'] = -10000
    curve[3000]['nav'] = 10000
    assert store.save('long', kind='strategy', payload={'result_payload': {'performance': {'curve': curve}}})
    assert store.save('empty', kind='strategy', payload={})
    data = client.get('/api/runs/long/series/nav').json()
    assert data['downsample'] is True
    assert len(data['points']) <= 2000
    assert data['points'][0] == {'x': '0', 'y': 0.0}
    assert data['points'][-1] == {'x': '4999', 'y': 4999.0}
    assert -10000 in [p['y'] for p in data['points']]
    assert 10000 in [p['y'] for p in data['points']]
    assert client.get('/api/runs/empty/series/nav').json() == {'points': [], 'downsample': False}


def test_factor_view_api_and_public_redaction(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    with TestClient(app) as client:
        listed = client.get('/api/runs', params={'kind': 'factor'})
        assert listed.status_code == 200
        assert [item['run_id'] for item in listed.json()['items']] == ['run-factor-demo']
        assert listed.json()['items'][0]['context']['as_of'] == '2024-02-26'
        response = client.get('/api/runs/run-factor-demo/view')
        assert response.status_code == 200
        view = response.json()
        assert view['schema'] == 'result-view.v1'
        assert view['run']['kind'] == 'factor'
        assert len(view['verdict']) == 6
        assert len(view['evidence']) == 5
        assert len(view['tables']['ic']['rows']) == 25
        provenance = json.dumps(view['provenance'], ensure_ascii=False)
        for private in ('sha256', 'params_hash', 'engine_hash', 'path', 'data-'):
            assert private not in provenance
        assert client.get('/api/runs/run-factor-demo/series/nav').status_code == 422
        root = '/api/runs/run-factor-demo/tables/ic'
        assert client.get(root).status_code == 422
        response = client.get(root, params={'date': '2023-01-11', 'limit': 50})
        assert response.status_code == 200
        detail = response.json()
        assert detail['date'] == '2023-01-11'
        assert [column['key'] for column in detail['columns']] == ['symbol', 'factor', 'forward_label', 'rank']
        archived = sorted([row for row in store.get('run-factor-demo')['result']['detail']
                           if row['trade_date'] == detail['date']], key=lambda row: row['factor'])
        assert len(archived) == 4
        assert detail['rows'] == [{key: row[key] for key in ('symbol', 'factor', 'forward_label')} |
                                  {'rank': index} for index, row in enumerate(archived, 1)]
        assert client.get(root, params={'date': detail['date'], 'limit': 2}).json()['rows'] == detail['rows'][:2]
        assert client.get(root + '?date=2022-12-31').json()['rows'] == []
        assert client.get(root + '?date=2024-02-30').status_code == 422
        assert client.get('/api/runs/missing/tables/ic?date=2023-01-11').status_code == 404
    assert store.exists('run-factor-demo')


def test_view_rejects_unsupported_run_kind(client):
    store = app.dependency_overrides[get_run_store]()
    assert store.save('portfolio-demo', kind='portfolio', payload={})
    response = client.get('/api/runs/portfolio-demo/view')
    assert response.status_code == 422
    assert response.json()['error']['code'] == 'INVALID_REQUEST'


def test_portfolio_view_series_tables_and_public_redaction(tmp_path, monkeypatch):
    seed_portfolio_store(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    with TestClient(app) as client:
        root = '/api/runs/run-portfolio-demo'
        listed = client.get('/api/runs', params={'kind': 'portfolio'})
        assert [item['run_id'] for item in listed.json()['items']] == ['run-portfolio-demo']
        response = client.get(root + '/view')
        assert response.status_code == 200
        view = response.json()
        assert view['run']['kind'] == 'portfolio'
        assert view['reconciliation']['status'] == 'ok'
        assert len(view['verdict']) == 6
        assert len(view['evidence']) == 4
        assert 'sha256' not in json.dumps(view['provenance'])
        assert 'params_hash' not in json.dumps(view['provenance'])
        nav = client.get(root + '/series/nav').json()['points']
        assert nav[0]['y'] == 1 and len(nav) == 286
        drawdown = client.get(root + '/series/drawdown').json()['points']
        assert min(point['y'] for point in drawdown) < 0
        assert client.get(root + '/series/benchmark_nav').status_code == 422
        page = client.get(root + '/tables/orders', params={'limit': 2}).json()
        assert len(page['rows']) == 2 and page['next_cursor']
        following = client.get(root + '/tables/orders', params={'limit': 2, 'cursor': page['next_cursor']}).json()
        assert page['rows'] != following['rows']
        assert len(client.get(root + '/tables/positions').json()['rows']) == 2
        assert client.get(root + '/tables/trades').status_code == 422


def test_strategy_proxy_positions_label_nominal_cash_and_normalized_exposure(client):
    response = client.get('/api/runs/run-full-demo/tables/positions')
    assert response.status_code == 200
    positions = response.json()
    assert {column['key']: column['label'] for column in positions['columns']} == {
        'date': '日期', 'symbol': '标的', 'normalized_position': '归一化仓位（0–1）',
        'nominal_cash': '名义现金（代理模型）',
    }
    first = positions['rows'][0]
    assert first['normalized_position'] == 1
    final = next(row for row in positions['rows'] if row['date'] == '2023-12-28')
    assert final['normalized_position'] == 0
    assert final['nominal_cash'] == pytest.approx(100001.515, abs=0.01, rel=0)
    assert 'cash' not in final
