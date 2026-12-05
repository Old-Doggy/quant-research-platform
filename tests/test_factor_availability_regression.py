import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.services.factor_demo import SAMPLE
from portfolio_app.data import load_local_symbol, read_market_file
from portfolio_app.research_result_cache import build_data_fingerprint
from web_fixtures import seed_factor_store

import pandas as pd


BODY = dict(top_k=2, frequency='weekly', cost_bps=10, slippage_bps=0, cash_weight=.1, policy='next_close')
BADGE = {
    'kind': 'factor-availability', 'level': 'warn',
    'text': '因子可得时点未证明，本运行的收益/成本/可交易性结论不可引用',
}


@pytest.fixture
def source(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.delenv('STRICT_FACTOR_AVAILABILITY', raising=False)
    root = tmp_path / 'market'
    directory = root / 'daily_qfq_merged'
    directory.mkdir(parents=True)
    monkeypatch.setenv('PORTFOLIO_LOCAL_DATA_DIR', str(root))
    monkeypatch.setenv('PORTFOLIO_MARKET_UPDATE_DIR', str(tmp_path / 'updater'))
    client = TestClient(app)

    def create(proof=None):
        demo = read_market_file(SAMPLE)
        symbols = ['000001.SZ', '000002.SZ', '600000.SH']
        frames = []
        for demo_symbol, symbol in zip(sorted(demo.symbol.unique())[:3], symbols, strict=True):
            bars = demo.loc[demo.symbol.eq(demo_symbol)].drop(columns='symbol').assign(ts_code=symbol)
            if proof:
                bars['factor_available_at'] = bars['trade_date']
                bars['adjustment_anchor_available_at'] = bars['trade_date'].min()
                if proof == 'future' and symbol == symbols[0]:
                    bars['adjustment_anchor_available_at'] = '20990101'
            bars.to_parquet(directory / f'{symbol}.parquet', index=False)
            frames.append(load_local_symbol(root, symbol))
        panel = pd.concat(frames, ignore_index=True).sort_values(['trade_date', 'symbol']).reset_index(drop=True)
        cutoff = panel['trade_date'].max().date().isoformat()
        dataset = {'dataset_id': 'local-daily', 'version': f'qfq-{cutoff}',
                   'source_kind': 'local_market', 'price_basis': 'qfq'}
        panel.attrs['research_dataset'] = dataset
        payload = store.get('run-factor-demo')['result']
        payload['config'].update(dataset_id='local-daily', data_version=build_data_fingerprint(panel))
        run_id = f'factor-proof-{proof or "missing"}'
        assert store.save(run_id, kind='factor', payload=payload, context={
            'dataset_id': 'local-daily', 'version': dataset['version'], 'as_of': cutoff,
            'symbols': symbols, 'source': 'local_data',
        })
        return f'/api/factors/{run_id}/strategy-run'

    return client, store, create


def test_default_creates_blocked_integrity_for_unproven_factor(source):
    client, store, create = source
    response = client.post(create(), json=BODY)
    assert response.status_code == 201, response.text
    baseline = store.get(response.json()['run_id'])['result']['baseline']
    integrity = baseline['integrity']
    assert integrity['status'] == 'BLOCKED'
    assert integrity['lookahead_factor'] is True
    assert integrity['factor_basis'] == integrity['price_basis'] == 'qfq'
    fills = baseline['fills']
    assert fills
    assert integrity['summary'] == {'trades': len(fills), 'suspicious': len(fills)}
    assert integrity['blocked_reasons'] == [
        {'trade_id': fill['fill_id'], 'symbol': fill['symbol'], 'decision_date': fill['decision_date'],
         'factor_available_at': None} for fill in fills
    ]
    assert set(baseline['inputs']['integrity']) == {'000001.SZ', '000002.SZ', '600000.SH'}

    cash_only = client.post(create(), json=BODY | {'cash_weight': 1})
    assert cash_only.status_code == 201
    empty = store.get(cash_only.json()['run_id'])['result']['baseline']['integrity']
    assert empty['status'] == 'BLOCKED' and empty['blocked_reasons']
    assert empty['summary'] == {'trades': 0, 'suspicious': 0}
    assert empty['blocked_reasons'][0]['trade_id'] is None


def test_blocked_view_badge_preserves_portfolio_values_and_legacy_behavior(source):
    client, store, create = source
    response = client.post(create(), json=BODY)
    assert response.status_code == 201
    run_id = response.json()['run_id']
    view = client.get(f'/api/runs/{run_id}/view').json()
    assert BADGE in view['badges']

    run = store.get(run_id)
    run['result']['baseline'].pop('integrity')
    assert store.save('legacy-portfolio', kind='portfolio', payload=run['result'], context=run['context'])
    legacy = client.get('/api/runs/legacy-portfolio/view').json()
    for key in ('verdict', 'primary_chart', 'evidence', 'tables', 'reconciliation'):
        assert view[key] == legacy[key], key
    assert view['badges'] == [*legacy['badges'], BADGE]
    print('badge:', BADGE, '| unchanged view fields: verdict, primary_chart, evidence, tables, reconciliation')


def test_strict_factor_availability_rejects_new_and_existing_unproven_runs(source, monkeypatch):
    client, store, create = source
    endpoint = create()
    monkeypatch.setenv('STRICT_FACTOR_AVAILABILITY', '1')
    rejected = client.post(endpoint, json=BODY)
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()['error']['code'] == 'FACTOR_AVAILABILITY_UNVERIFIED'
    assert not store.list(kind='portfolio')['items']

    monkeypatch.delenv('STRICT_FACTOR_AVAILABILITY')
    created = client.post(endpoint, json=BODY)
    assert created.status_code == 201
    monkeypatch.setenv('STRICT_FACTOR_AVAILABILITY', '1')
    rejected = client.post(endpoint, json=BODY)
    assert rejected.status_code == 422
    assert rejected.json()['error']['code'] == 'FACTOR_AVAILABILITY_UNVERIFIED'

    monkeypatch.setenv('STRICT_FACTOR_AVAILABILITY', '0')
    resumed = client.post(endpoint, json=BODY)
    assert resumed.status_code == 201
    assert resumed.json()['run_id'] == created.json()['run_id']


def test_complete_proof_verifies_but_future_anchor_blocks(source, monkeypatch):
    client, store, create = source
    monkeypatch.setenv('STRICT_FACTOR_AVAILABILITY', '1')
    response = client.post(create('complete'), json=BODY)
    assert response.status_code == 201, response.text
    run_id = response.json()['run_id']
    baseline = store.get(run_id)['result']['baseline']
    assert baseline['integrity'] == {
        'status': 'VERIFIED', 'lookahead_factor': False, 'blocked_reasons': [],
        'summary': {'trades': len(baseline['fills']), 'suspicious': 0},
        'factor_basis': 'qfq', 'price_basis': 'qfq',
    }
    view = client.get(f'/api/runs/{run_id}/view').json()
    assert all(badge['kind'] != BADGE['kind'] for badge in view['badges'])

    monkeypatch.delenv('STRICT_FACTOR_AVAILABILITY')
    future = client.post(create('future'), json=BODY)
    assert future.status_code == 201
    integrity = store.get(future.json()['run_id'])['result']['baseline']['integrity']
    assert integrity['status'] == 'BLOCKED'
    assert integrity['summary']['suspicious'] > 0
    assert all(reason['factor_available_at'].startswith('2099-01-01') for reason in integrity['blocked_reasons'])


def test_blocked_report_shows_warning_in_conclusion(source):
    client, _, create = source
    response = client.post(create(), json=BODY)
    assert response.status_code == 201
    report = client.get(f"/api/runs/{response.json()['run_id']}/report.html")
    assert report.status_code == 200
    conclusion = report.text.split('aria-label="报告结论">', 1)[1].split('</section>', 1)[0]
    assert BADGE['text'] in conclusion
    print('report conclusion warning:', BADGE['text'])
