import copy

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.services.experiments import compare_strategies
from api.services.strategy_demo import save_strategy_alt
from web_fixtures import seed_factor_store, seed_portfolio_store, seed_store


@pytest.fixture(scope='module')
def demo(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        store = seed_store(tmp_path_factory.mktemp('comparison'), patch)
        save_strategy_alt(store)
        yield store, TestClient(app)


def test_comparable_strategy_parameters_and_curves(demo):
    store, client = demo
    result = client.get('/api/experiments/compare', params={'runs': 'run-full-demo,run-strategy-alt'})
    assert result.status_code == 200
    view = result.json()
    assert view['comparability'] == {'ranking_allowed': True, 'differences': []}
    old, new = (store.get(run_id)['manifest']['hashes']['parameters']
                for run_id in ('run-full-demo', 'run-strategy-alt'))
    assert old != new
    assert view['params_diff'] == [
        {'key': 'fast_window', 'values': [20, 10]}, {'key': 'slow_window', 'values': [60, 40]}]
    assert len(view['metrics']) == 6
    first, second = view['curves']
    assert [point['x'] for point in first['points']] == [point['x'] for point in second['points']]
    assert len(first['points']) == 300


def test_comparison_reports_unverified_archives_and_request_errors(demo):
    store, client = demo
    assert store.save('unverified', kind='strategy', payload={})
    assert store.save('not-strategy', kind='portfolio', payload={})
    def request(runs):
        return client.get('/api/experiments/compare', params={'runs': runs})
    value = request('run-full-demo,unverified').json()
    assert value['comparability']['ranking_allowed'] is False
    assert value['comparability']['differences'][0]['field'] == 'manifest'
    assert request('run-full-demo,missing').status_code == 404
    for ids in ('run-full-demo', 'run-full-demo,run-full-demo', 'run-full-demo,not-strategy', 'a,b,c,d,e'):
        assert request(ids).status_code == 422


def test_alignment_preserves_null_gaps_and_shared_limit(demo):
    store, _ = demo
    first = copy.deepcopy(store.get('run-full-demo'))
    second = copy.deepcopy(store.get('run-strategy-alt'))
    base = first['result']['result_payload']['performance']['curve']
    other = second['result']['result_payload']['performance']['curve']
    other.pop(1)
    result = compare_strategies([first, second])
    assert result['curves'][1]['points'][1] == {'x': base[1]['date'], 'y': None}

    base[:] = [{'date': f'{i:04}', 'nav': 1.0} for i in range(2100)]
    other[:] = base[::2]
    left, right = compare_strategies([first, second])['curves']
    assert left['downsample'] and right['downsample']
    assert len(left['points']) == len(right['points']) == 2000
    assert right['points'][-1] == {'x': '2099', 'y': None}


@pytest.mark.parametrize(('seed', 'kind', 'run_id', 'axis', 'metric'), [
    (seed_factor_store, 'factor', 'run-factor-demo', 'Rank IC', 'ic_mean'),
    (seed_portfolio_store, 'portfolio', 'run-portfolio-demo', '净值', 'total_return'),
])
def test_same_kind_comparison(tmp_path, monkeypatch, seed, kind, run_id, axis, metric):
    store = seed(tmp_path, monkeypatch)
    source = store.get(run_id)
    assert store.save('second', kind=kind, payload=source['result'], manifest=source['manifest'],
                      context=source['context'])
    assert store.save('unverified', kind=kind, payload={})
    client = TestClient(app)
    base = '/api/experiments/compare'
    response = client.get(base, params={'kind': kind, 'runs': f'{run_id},second'})
    assert response.status_code == 200
    view = response.json()
    assert view['comparability']['ranking_allowed'] is True
    assert view['params_diff'] == []
    assert len(view['metrics']) == 6
    values = next(item['values'] for item in view['metrics'] if item['key'] == metric)
    assert values[0] is not None and values[0] == values[1]
    assert view['curves'][0]['points'] == view['curves'][1]['points']
    assert any(point['y'] is not None for point in view['curves'][0]['points'])
    assert view['figure']['layout']['yaxis']['title']['text'] == axis
    assert client.get(base, params={'kind': kind, 'runs': f'{run_id},unverified'}).json()[
        'comparability']['ranking_allowed'] is False
    assert client.get(base, params={'runs': f'{run_id},second'}).status_code == 422
