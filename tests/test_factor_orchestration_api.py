from datetime import datetime, timedelta
import json

from fastapi.testclient import TestClient
import pandas as pd

from api.main import app
from api.services.factor_demo import SAMPLE
from portfolio_app.data import load_local_symbol, read_market_file
from portfolio_app.research_result_cache import build_data_fingerprint
from web_fixtures import seed_factor_store


def test_factor_draft_is_pure_and_public_redacted(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    client = TestClient(app)
    endpoint = '/api/factors/run-factor-demo/draft'
    body = {'top_k': 2, 'direction': 'long', 'rebalance_frequency': 'weekly'}
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    local = client.post(endpoint, json=body)
    assert local.status_code == 200
    draft = local.json()
    assert draft['schema_version'] == 'factor-strategy-draft.v1'
    assert draft['source']['factor_run_id'] == 'run-factor-demo'
    assert draft['source']['data_version'] == store.get('run-factor-demo')['result']['config']['data_version']
    assert draft['selection'] == body
    assert draft['backtest'] == {'status': 'not_run', 'result': None}
    assert draft['execution_policy']['status'] == 'requires_confirmation'
    assert not store.list(kind='portfolio')['items']
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    public = client.post(endpoint, json=body).json()
    assert public['disclosure'] == 'public_redacted'
    assert 'data_version' not in public['source'] and 'factor_result_id' not in public['source']
    for changes in ({'top_k': 5}, {'top_k': 0}, {'direction': 'short'}, {'rebalance_frequency': 'yearly'}):
        assert client.post(endpoint, json=body | changes).status_code == 422
    assert client.post('/api/factors/missing/draft', json=body).status_code == 404


def test_factor_strategy_archive_and_version_guard(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    client = TestClient(app)
    body = dict(top_k=2, frequency='weekly', cost_bps=10, slippage_bps=0, cash_weight=.1, policy='next_close')
    endpoint = '/api/factors/run-factor-demo/strategy-run'
    response = client.post(endpoint, json=body)
    assert response.status_code == 201, response.text
    run_id = response.json()['run_id']
    assert client.post(endpoint, json=body).json()['run_id'] == run_id
    assert len(store.list(kind='portfolio')['items']) == 1
    saved = store.get(run_id)
    assert saved['context']['source_factor_run_id'] == 'run-factor-demo'
    assert saved['result']['baseline']['orders']
    view = client.get(f'/api/runs/{run_id}/view').json()
    assert len(view['verdict']) == 6 and len(view['evidence']) == 4
    assert view['reconciliation']['status'] == 'ok'
    thread = client.get('/api/threads/th-run-factor-demo').json()
    assert thread['edges'] == [{'from': 'factor:run-factor-demo', 'to': f'strategy:{run_id}', 'kind': 'derived_from'}]
    assert next(node for node in thread['nodes'] if node['stage'] == 'strategy')['run_id'] == run_id
    original = store.get('run-factor-demo')
    original['result']['config']['data_version'] = 'data-mismatch'
    assert store.save('wrong-version', kind='factor', payload=original['result'], context=original['context'])
    rejected = client.post('/api/factors/wrong-version/strategy-run', json=body)
    assert rejected.status_code == 422
    assert rejected.json()['error']['code'] == 'DATA_VERSION_MISMATCH'
    assert len(store.list(kind='portfolio')['items']) == 1
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    assert client.post(endpoint, json=body).status_code == 403


def test_local_strategy_uses_only_matching_archived_qfq(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    root = tmp_path / 'market'
    runtime = tmp_path / 'updater'
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(root))
    monkeypatch.setenv('PORTFOLIO_MARKET_UPDATE_DIR', str(runtime))
    symbols = ['000001.SZ', '000002.SZ', '600000.SH']
    sample = read_market_file(SAMPLE)
    demo_symbols = sorted(sample.symbol.unique())[:len(symbols)]
    directory = root / 'daily_qfq_merged'
    directory.mkdir(parents=True)
    job_id = 'a' * 32
    backup = runtime / 'backup' / job_id / 'qfq'
    backup.mkdir(parents=True)
    frames = []
    for demo_symbol, symbol in zip(demo_symbols, symbols, strict=True):
        rows = sample.loc[sample.symbol.eq(demo_symbol)].drop(columns='symbol').assign(ts_code=symbol)
        path = directory / f'{symbol}.parquet'
        rows.to_parquet(path)
        frames.append(load_local_symbol(root, symbol))
        (backup / path.name).write_bytes(path.read_bytes())
        rows.assign(close=rows.close + 1).to_parquet(path)
    frame = pd.concat(frames, ignore_index=True).sort_values(['trade_date', 'symbol']).reset_index(drop=True)
    version = 'qfq-2024-02-26'
    frame.attrs['research_dataset'] = {'dataset_id': 'local-daily', 'version': version,
                                      'source_kind': 'local_market', 'price_basis': 'qfq'}
    payload = store.get('run-factor-demo')['result']
    payload['config'].update(dataset_id='local-daily', data_version=build_data_fingerprint(frame))
    context = {'dataset_id': 'local-daily', 'version': version, 'as_of': '2024-02-26',
               'symbols': symbols, 'source': 'local_data'}
    assert store.save('local-factor', kind='factor', payload=payload, context=context)
    created_at = datetime.fromisoformat(store.get('local-factor')['created_at']) + timedelta(seconds=1)
    runs = runtime / 'runs'
    runs.mkdir()
    (runs / f'{job_id}.json').write_text(json.dumps({'created_at': created_at.isoformat(),
                                                   'data_root': str(root)}), encoding='utf-8')
    before = {path: path.read_bytes() for path in directory.glob('*.parquet')}
    client = TestClient(app)
    response = client.post('/api/factors/local-factor/strategy-run', json={
        'top_k': 2, 'frequency': 'weekly', 'cost_bps': 10, 'slippage_bps': 5,
        'cash_weight': .1, 'policy': 'next_open',
    })
    assert response.status_code == 201, response.text
    saved = store.get(response.json()['run_id'])
    assert saved['context']['factor_input_source'] == 'updater_backup'
    assert saved['context']['source_factor_run_id'] == 'local-factor'
    assert {path: path.read_bytes() for path in before} == before
    execution = saved['result']['baseline']['config']['execution']
    assert execution['price_field'] == 'open' and execution['slippage_bps'] == 5
