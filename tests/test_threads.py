import copy

from fastapi.testclient import TestClient
from api.main import app
from datetime import datetime, timedelta, timezone
import json

from api.services.threads import build_thread_view, list_threads
from api.services.run_store import RunStore
from web_fixtures import seed_factor_store, seed_portfolio_store, seed_store


def test_threads_include_three_contexts_without_cross_dataset_merge(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    store = seed_factor_store(tmp_path, monkeypatch)
    seed_portfolio_store(tmp_path, monkeypatch)
    strategy = seed_store(tmp_path, monkeypatch).get('run-full-demo')
    views = list_threads(store)
    assert len(views) >= 3
    assert all(view['dataset']['dataset_id'] == 'seeded-demo' for view in views)
    assert {node['stage'] for view in views for node in view['nodes'] if node['run_id']} >= {'factor', 'portfolio', 'strategy'}
    assert all(view['thread_id'].startswith('th-run-') for view in views)
    assert all(view['scope']['symbols'] for view in views)


def test_explicit_parent_links_only_same_context(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    factor = store.get('run-factor-demo')
    payload = copy.deepcopy(factor['result'])
    payload['source_factor_run_id'] = 'run-factor-demo'
    assert store.save('factor-child', kind='factor', payload=payload,
                      context=factor['context'])
    view = build_thread_view(store, 'th-run-factor-demo')
    assert view is not None
    assert any(edge['from'] == 'factor:run-factor-demo' and edge['to'] == 'factor:factor-child'
               for edge in view['edges'])


def test_threads_ignore_corrupt_and_expired_runs(tmp_path, monkeypatch):
    store = RunStore(tmp_path / 'runs')
    assert list_threads(store) == []
    corrupt = tmp_path / 'runs' / 'corrupt'
    corrupt.mkdir(parents=True)
    (corrupt / 'run.json').write_text('{}', encoding='utf-8')
    assert list_threads(store) == []
    seed_factor_store(tmp_path, monkeypatch)
    assert [item['thread_id'] for item in list_threads(store)] == ['th-run-factor-demo']


def test_thread_windows_and_dataset_cutoffs(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    store = RunStore()
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    context = {'dataset_id': 'example', 'as_of': '2024-01-01', 'symbols': ['B', 'A']}
    def save(run_id, hours, **changes):
        assert store.save(run_id, kind='strategy', payload={
            'strategy_id': 'trend', 'parent_run_id': changes.pop('parent', None),
        }, context={**context, **changes})
        path = store.root / run_id / 'run.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        data['created_at'] = (start + timedelta(hours=hours)).isoformat()
        path.write_text(json.dumps(data), encoding='utf-8')

    save('first', 0)
    save('second', 24, symbols=['A', 'B'])
    save('later', 25)
    save('other-date', 1, as_of='2024-01-02', parent='first')
    save('other-dataset', 1, dataset_id='other', parent='first')
    save('stale-run', 26, symbols=['C'], stale_reason='草案已更新')
    view = build_thread_view(store, 'th-first')
    assert [run['run_id'] for run in view['runs']] == ['second', 'first']
    assert view['edges'] == []
    assert build_thread_view(store, 'th-later')['runs'][0]['run_id'] == 'later'
    assert build_thread_view(store, 'th-other-date')['edges'] == []
    assert build_thread_view(store, 'th-other-dataset')['edges'] == []
    stale = build_thread_view(store, 'th-stale-run')
    assert stale['nodes'][2]['status'] == 'stale'
    assert stale['next_action']['label'] == '重跑'
    with TestClient(app) as client:
        response = client.get('/api/threads', params={'dataset_id': 'example', 'limit': 2})
        assert response.status_code == 200 and len(response.json()['items']) == 2
        assert client.get('/api/threads/th-first').json()['schema'] == 'thread-view.v1'
        unknown = client.get('/api/threads/th-missing')
        assert unknown.status_code == 404
        assert unknown.json()['error']['code'] == 'THREAD_NOT_FOUND'
