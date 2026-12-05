import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pandas as pd
import pytest

from api.services.run_store import RunStore
from portfolio_app.web_state import web_runs_root


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path / 'runs'))
    return RunStore()


def test_web_root_uses_separate_default_and_override(tmp_path, monkeypatch):
    monkeypatch.delenv('PORTFOLIO_WEB_STATE_DIR', raising=False)
    assert web_runs_root().parts[-2:] == ('runtime_io', 'web_runs')
    monkeypatch.setenv('PORTFOLIO_WEB_STATE_DIR', str(tmp_path))
    assert web_runs_root() == tmp_path.resolve()


def test_save_get_list_and_restart_preserve_manifest(store):
    manifest = {'schema_version': 'test', 'checksum': 'original'}
    assert store.save('run-a', kind='strategy', payload={'metrics': {'return': .12}},
                      manifest=manifest, context={'dataset_id': 'demo'})
    detail = RunStore(store.root).get('run-a')
    assert detail['manifest'] == manifest
    assert detail['result']['metrics']['return'] == .12
    assert detail['context']['dataset_id'] == 'demo'
    assert detail['status'] == 'succeeded'
    assert store.exists('run-a')
    assert not store.exists('missing')
    assert store.list()['items'][0]['run_id'] == 'run-a'
    assert store.list(kind='factor')['items'] == []


def test_nested_dataclass_frames_become_parquet_and_unknowns_are_skipped(store):
    @dataclass
    class Result:
        frame: pd.DataFrame
        metrics: dict

    frame = pd.DataFrame({'date': pd.to_datetime(['2024-01-01']), 'nav': [1.]})
    payload = {'research': Result(frame, {'missing': float('nan')}), 'unknown': object()}
    assert store.save('nested', kind='strategy', payload=payload)
    detail = store.get('nested')
    ref = detail['result']['research']['frame']
    pd.testing.assert_frame_equal(pd.read_parquet(store.root / 'nested' / ref['path']), frame)
    assert detail['result']['research']['metrics']['missing'] is None
    assert 'unknown' not in detail['result']
    assert detail['artifacts']['skipped'][0]['id'] == 'unknown'
    assert all(a['sha256'] and a['bytes'] > 0 for a in detail['artifacts']['items'])
    assert (store.root / 'nested' / 'curve.parquet').exists()


def test_publication_is_atomic_and_failed_save_leaves_no_partial_run(store, monkeypatch):
    import api.services.run_store as module

    replace = module.os.replace

    def fail_publication(source, target):
        assert store.get('atomic') is None
        assert store.list()['items'] == []
        raise OSError('disk unavailable')

    monkeypatch.setattr(module.os, 'replace', fail_publication)
    assert store.save('atomic', kind='strategy', payload={'x': 1}) is False
    assert store.get('atomic') is None
    assert list(store.root.iterdir()) == []
    monkeypatch.setattr(module.os, 'replace', replace)
    assert store.save('atomic', kind='strategy', payload={'x': 2})


def test_repeated_and_concurrent_saves_keep_one_complete_immutable_run(store):
    with ThreadPoolExecutor(max_workers=4) as pool:
        saved = list(pool.map(lambda n: store.save('same', kind='strategy', payload={'x': n}), range(8)))
    assert all(saved)
    first = store.get('same')['result']
    assert store.save('same', kind='factor', payload={'x': 999})
    assert store.get('same')['result'] == first
    assert store.get('same')['kind'] == 'strategy'
    assert [p.name for p in store.root.iterdir()] == ['same']


@pytest.mark.parametrize('filename', ['run.json', 'result.json', 'manifest.json', 'artifacts.json'])
def test_corrupt_runs_are_unavailable_without_crashing(store, filename):
    assert store.save('broken', kind='strategy', payload={'x': 1})
    (store.root / 'broken' / filename).write_text('{broken', encoding='utf-8')
    assert store.get('broken') is None
    assert not store.exists('broken')
    assert store.list()['items'] == []


def test_oversized_payload_keeps_summary_and_parquet(store, monkeypatch):
    import api.services.run_store as module

    monkeypatch.setattr(module, 'MAX_RUN_BYTES', 32 * 1024)
    frame = pd.DataFrame({'nav': [1., 1.1]})
    assert store.save('large', kind='strategy', payload={
        'metrics': {'return': .1}, 'large_blob': 'x' * 65536, 'frame': frame})
    detail = store.get('large')
    assert detail['result']['storage_summary']['degraded'] is True
    assert detail['result']['metrics'] == {'return': .1}
    assert 'large_blob' not in detail['result']
    assert (store.root / 'large' / 'curve.parquet').exists()
    assert sum(p.stat().st_size for p in (store.root / 'large').iterdir()) <= module.MAX_RUN_BYTES


@pytest.mark.parametrize('run_id', ['../escape', 'bad/name', 'bad\\name', '.', 'CON', 'trailing.'])
def test_unsafe_run_ids_cannot_escape_store(store, run_id):
    assert store.save(run_id, kind='strategy', payload={}) is False
    assert store.get(run_id) is None


def test_cursor_pagination_handles_missing_cursor_record(store):
    for name in ('a', 'b', 'c'):
        assert store.save(name, kind='strategy', payload={})
    first = store.list(limit=1)
    cursor = first['next_cursor']
    assert cursor
    (store.root / first['items'][0]['run_id'] / 'run.json').unlink()
    second = store.list(limit=1, cursor=cursor)
    assert second['items'][0]['run_id'] != first['items'][0]['run_id']


def test_runtime_saves_success_and_isolates_store_failure(store, monkeypatch):
    from portfolio_app.research_result_cache import build_research_cache_key
    from portfolio_app.research_runtime import ResearchRunner

    key = build_research_cache_key(dataset_id='demo', data_version='v001',
                                   processing={'workspace': 'strategy', 'as_of': '2024-01-01'},
                                   engine_id='single-stock.v1')
    runner = ResearchRunner()
    runner._task['started'] = time.monotonic()
    runner._work('success', key, lambda token: {'metrics': {'return': .1},
                 'result_payload': {'archive': {'manifest': {'dataset': {'dataset_id': 'demo'}}}}}, runner._token)
    assert runner.snapshot()['status'] == 'succeeded'
    assert store.get('success')['context']['dataset_id'] == 'demo'

    def fail(*args, **kwargs):
        raise OSError('unavailable')

    monkeypatch.setattr(RunStore, 'save', fail)
    runner._work('save-failed', key, lambda token: {}, runner._token)
    assert runner.snapshot()['status'] == 'succeeded'
    assert runner.result()['metrics'] == {'return': .1}


def test_runtime_failed_and_cancelled_attempts_do_not_persist(store):
    from portfolio_app.research_result_cache import build_research_cache_key
    from portfolio_app.research_runtime import ResearchRunner

    key = build_research_cache_key(dataset_id='demo', data_version='v001', processing={}, engine_id='test')
    runner = ResearchRunner()
    runner._task['started'] = time.monotonic()
    runner._token.request_cancel()
    runner._work('cancelled', key, lambda token: {'x': 1}, runner._token)
    assert runner.snapshot()['status'] == 'cancelled'
    assert not store.exists('cancelled')
    runner = ResearchRunner()
    runner._task['started'] = time.monotonic()
    runner._work('failed', key, lambda token: (_ for _ in ()).throw(ValueError('bad')), runner._token)
    assert runner.snapshot()['status'] == 'failed'
    assert not store.exists('failed')


@dataclass
class PortfolioBaseline:
    inputs: dict


@dataclass
class FactorConfig:
    dataset_id: str
    data_version: str
    date_end: str


@pytest.mark.parametrize("payload, expected", [
    ({"result_payload": {"archive": {"manifest": {"dataset": {"dataset_id": "strat", "data_version": "v001", "coverage_end": "2024-01-31"}}}}}, {"dataset_id": "strat", "version": "v001", "as_of": "2024-01-31", "source": "strategy_archive"}),
    ({"baseline": PortfolioBaseline({"dataset": {"dataset_id": "port", "version": "v002"}, "sessions": ["2024-02-01", "2024-02-02"]})}, {"dataset_id": "port", "version": "v002", "as_of": "2024-02-02", "source": "portfolio_inputs"}),
    ({"config": FactorConfig("factor", "v003", "2024-03-03")}, {"dataset_id": "factor", "version": "v003", "as_of": "2024-03-03", "source": "factor_config"}),
    ({"run_manifest": {"processing": {"dataset_version": {"dataset_id": "general", "version": "v004"}}, "basis": {"period": {"end": "2024-01-01"}}}}, {"dataset_id": "general", "version": "v004", "as_of": None, "source": "run_manifest"}),
    ({"context": {"dataset_id": "wrong"}}, {"dataset_id": None, "version": None, "as_of": None, "source": "unavailable"}),
])
def test_extract_context_exact_sources(payload, expected):
    from api.services.run_context import extract_context
    assert extract_context(payload) == expected


def test_run_identity_priority_and_kind_are_preserved(store):
    import time
    from portfolio_app.research_result_cache import build_research_cache_key
    from portfolio_app.research_runtime import ResearchRunner

    key = build_research_cache_key(dataset_id='strategy', data_version='draft', processing={}, engine_id='test')
    for explicit, payload_id, expected in [('run-ui', 'run-payload', 'run-ui'), (None, 'run-payload', 'run-payload'), (None, None, 'task-fallback')]:
        runner = ResearchRunner()
        task_id = runner.start(key, lambda token: {'run_id': payload_id}, run_id=explicit, kind='dashboard')
        deadline = time.monotonic() + 10
        while runner.snapshot()['status'] == 'running' and time.monotonic() < deadline:
            time.sleep(.01)
        if expected == 'task-fallback':
            expected = task_id
        assert runner.snapshot()['status'] == 'succeeded'
        detail = store.get(expected)
        assert detail['kind'] == 'dashboard'
        assert detail['context'] == {'dataset_id': None, 'version': None, 'as_of': None, 'source': 'unavailable'}


def test_dataclass_manifest_is_saved(store):
    @dataclass
    class Manifest:
        checksum: str
    assert store.save('dataclass', kind='strategy', payload={}, manifest=Manifest('abc'))
    assert store.get('dataclass')['manifest'] == {'checksum': 'abc'}


def test_background_run_persists_ui_state_run_id(store):
    import time
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_string('''
import streamlit as st
from portfolio_app.research_run_state import build_draft_state
from portfolio_app.research_task_view import background_run
state = st.session_state.get('state') or build_draft_state('context', {'dataset_id': 'demo'})
state = background_run(state, lambda token: {'answer': 42}, workspace='strategy',
                       start=st.button('run'), public_mode=True)
st.session_state['state'] = state
''').run()
    app.button[0].click().run()
    runner = app.session_state['_research_runner']
    deadline = time.monotonic() + 10
    while runner.snapshot()['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.01)
    app.run()
    state = app.session_state['state']
    assert not app.exception
    assert state.run_id.startswith('run-')
    assert state.run_id != runner.snapshot()['task_id']
    assert store.get(state.run_id)['kind'] == 'strategy'


def test_extract_context_serializes_dates_and_strategy_symbol():
    from datetime import date
    from api.services.run_context import extract_context

    strategy = {'result_payload': {'archive': {'manifest': {'dataset': {
        'dataset_id': 123, 'data_version': 4, 'coverage_end': date(2024, 2, 26), 'symbol': 'SYNTH_SINGLE'}}}}}
    assert extract_context(strategy) == {'dataset_id': '123', 'version': '4', 'as_of': '2024-02-26',
                                        'source': 'strategy_archive', 'symbols': ['SYNTH_SINGLE']}
    factor = {'config': FactorConfig('factor', 3, date(2024, 2, 26))}
    assert extract_context(factor)['as_of'] == '2024-02-26'
    assert extract_context(factor)['version'] == '3'
    portfolio = {'baseline': PortfolioBaseline({'dataset': {'dataset_id': 'port', 'version': 5},
                                                'sessions': [date(2024, 2, 26)]})}
    assert extract_context(portfolio)['as_of'] == '2024-02-26'
    assert extract_context(portfolio)['version'] == '5'


def test_full_payload_preserves_production_strategy_results(store):
    from api.services.run_context import extract_context
    from web_fixtures import build_full_strategy_payload

    payload = build_full_strategy_payload()
    performance = payload['result_payload']['performance']
    assert store.save('run-full-payload-test', kind='strategy', payload=payload, context=extract_context(payload))
    saved = store.get('run-full-payload-test')
    saved_payload = saved['result']['result_payload']
    assert {'summary', 'performance', 'details', 'limitations', 'sensitivity', 'archive'} <= saved_payload.keys()
    assert saved_payload['performance']['curve'] == performance['curve']
    assert len(saved_payload['performance']['curve']) > 0
    assert {'trades', 'positions'} <= saved_payload['details'].keys()
    assert saved['artifacts']['skipped'] == []
    print('result.json keys:', list(saved['result']))
    print('result_payload keys:', list(saved_payload))
    print('performance.curve length:', len(saved_payload['performance']['curve']))
    print('artifacts.skipped:', saved['artifacts']['skipped'])
