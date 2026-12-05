"""Stage 32 exit: real computations, single-flight requests and restart boundaries."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import subprocess
import sys
from threading import Barrier, Event
import time

import pytest
import pandas as pd
from streamlit.testing.v1 import AppTest

from portfolio_app.data import read_market_file
from portfolio_app.research import run_single_stock_research
from portfolio_app.research_result_cache import build_data_fingerprint, build_research_cache_key
from portfolio_app.research_runtime import ResearchRunner, TaskJournal


def key(frame, *, cost=.001, revision='v1'):
    return build_research_cache_key(dataset_id='demo', data_version=build_data_fingerprint(frame),
        processing={'strategy': 'trend', 'cost': cost, 'revision': revision}, engine_id='stability.v1')


def wait(runner):
    deadline = time.monotonic() + 10
    while runner.snapshot()['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.01)
    task = runner.snapshot()
    assert task['status'] != 'running'
    return task


def test_concurrent_clicks_accept_one_task_then_allow_cached_repeat(tmp_path):
    frame = read_market_file('portfolio_app/sample_data/quant_demo_single_symbol.csv')
    runner = ResearchRunner(journal=TaskJournal(tmp_path / 'tasks.sqlite'))
    barrier, entered, release = Barrier(8), Event(), Event()
    calls = []
    def compute(token):
        calls.append('computed')
        entered.set()
        assert release.wait(5)
        return {'metric': 42}
    def click():
        barrier.wait(timeout=5)
        try:
            return runner.start(key(frame), compute)
        except RuntimeError:
            return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(lambda _: click(), range(8)))
    try:
        assert entered.wait(2)
        assert sum(item is not None for item in ids) == 1
        assert len(runner.journal.records()) == 1
    finally:
        release.set()
    assert wait(runner)['status'] == 'succeeded'
    runner.start(key(frame), compute)
    assert wait(runner)['cache_hit']
    assert calls == ['computed']


@pytest.mark.parametrize('change', ['prices', 'timing', 'cost', 'revision'])
def test_changed_research_semantics_recompute_and_preserve_prior_result(change):
    frame = read_market_file('portfolio_app/sample_data/quant_demo_single_symbol.csv')
    runner = ResearchRunner()
    calls = []
    def compute(data, cost=.001):
        def run(token):
            calls.append(1)
            result = run_single_stock_research(data, strategy_key='trend', transaction_cost=cost, token=token)
            return {'metrics': result.metrics}
        return run
    runner.start(key(frame), compute(frame))
    assert wait(runner)['status'] == 'succeeded'
    baseline = runner.result()
    runner.start(key(frame), compute(frame))
    assert wait(runner)['cache_hit']
    changed = frame.copy()
    cost, revision = .001, 'v1'
    if change == 'prices':
        changed.loc[changed.index[-10:], ['open', 'high', 'low', 'close']] *= 1.1
    elif change == 'timing':
        changed.attrs['research_timing'] = {'source': 'updated provenance'}
    elif change == 'cost':
        cost = .002
    else:
        revision = 'v2'
    runner.start(key(changed, cost=cost, revision=revision), compute(changed, cost))
    assert wait(runner)['status'] == 'succeeded'
    assert not runner.snapshot()['cache_hit']
    assert len(calls) == 2
    assert runner.cache.lookup(key(frame)) == baseline


def test_rejected_input_cannot_replace_good_result_and_retry_recovers(tmp_path):
    frame = read_market_file('portfolio_app/sample_data/quant_demo_single_symbol.csv')
    runner = ResearchRunner(journal=TaskJournal(tmp_path / 'tasks.sqlite'))
    def run(data):
        return lambda token: {'metrics': run_single_stock_research(data, strategy_key='trend', token=token).metrics}
    runner.start(key(frame), run(frame))
    assert wait(runner)['status'] == 'succeeded'
    baseline = runner.result()
    invalid = frame.copy()
    invalid['available_at'] = invalid.trade_date + pd.Timedelta(days=1)
    runner.start(key(invalid), run(invalid))
    assert wait(runner)['status'] == 'failed'
    assert runner.last_success == baseline
    assert runner.result() is None and runner.cache.lookup(key(invalid)) is None
    runner.start(key(frame), run(frame))
    assert wait(runner)['cache_hit']
    assert runner.result() == baseline


def test_actual_worker_process_exit_reopens_journal_without_loading_results(tmp_path):
    path = tmp_path / 'tasks.sqlite'
    script = '''
import sys
from portfolio_app.research_runtime import ResearchRunner, TaskJournal
from portfolio_app.research_result_cache import build_research_cache_key
runner = ResearchRunner(journal=TaskJournal(sys.argv[1]))
key = build_research_cache_key(dataset_id='demo', data_version='v1', processing={}, engine_id='test')
def compute(token):
    print('worker-ready', flush=True)
    import time
    time.sleep(60)
    return {'private': 'partial-result'}
runner.start(key, compute)
sys.stdin.read()
'''
    child = subprocess.Popen([sys.executable, '-c', script, str(path)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert child.stdout.readline().strip() == 'worker-ready'
        child.terminate()
        child.wait(timeout=10)
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
    reopened = ResearchRunner(journal=TaskJournal(path))
    records = reopened.journal.records()
    assert len(records) == 1 and records[0]['status'] == 'interrupted'
    assert records[0]['result_available'] is False
    assert reopened.snapshot()['status'] == 'idle' and reopened.result() is None
    assert reopened.cache.stats().entries == 0 and 'partial-result' not in json.dumps(records)


@pytest.mark.parametrize('outcome', ['failed', 'cancelled'])
def test_terminal_task_survives_workspace_handoff_and_can_retry(outcome):
    entered, release = Event(), Event()
    app = AppTest.from_string('''
import streamlit as st
from portfolio_app.research_task_view import background_run
from portfolio_app.research_run_adapter import sync_draft
workspace = st.selectbox('workspace', ['first', 'second'])
entered, release = st.session_state['gates']
outcome = st.session_state['outcome']
start = st.button('run')
state = sync_draft(st.session_state.get('state_' + workspace), {'context_id':workspace, 'cost':1})
def compute(token):
    if workspace == 'first' and not release.is_set():
        entered.set()
        release.wait(5)
        if outcome == 'failed':
            raise ValueError('invalid input')
        token.request_cancel()
        token.checkpoint()
    return {'answer':workspace}
state = background_run(state, compute, workspace=workspace, start=start, public_mode=True)
st.session_state['state_' + workspace] = state
''', default_timeout=15)
    app.session_state['gates'] = (entered, release)
    app.session_state['outcome'] = outcome
    app.run()
    app.button[0].click().run()
    assert entered.wait(2)
    app.selectbox[0].set_value('second').run()
    release.set()
    assert wait(app.session_state['_research_runner'])['status'] == outcome
    app.button[0].click().run()
    wait(app.session_state['_research_runner'])
    app.run()
    app.selectbox[0].set_value('first').run()
    assert not app.exception
    state = app.session_state['state_first']
    assert state.status.value == 'failed'
    assert state.run_count == 1 and state.result is None
    app.button[0].click().run()
    wait(app.session_state['_research_runner'])
    app.run()
    assert app.session_state['state_first'].status.value == 'result'
    assert app.session_state['state_first'].run_count == 2


def test_actual_strategy_controls_and_result_survive_workspace_return(monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    app = AppTest.from_file(str(Path('portfolio_app/local_app.py').resolve()), default_timeout=45)
    app.query_params.update(workspace='strategy', context_workspace='watch', dataset_id='seeded_demo',
                            as_of='2026-02-27', bar_period='1d', symbol='600000.SH')
    app.run()
    app.number_input(key='explicit_cost_strategy').set_value(.002).run()
    app.number_input(key='explicit_strategy_fast_window').set_value(15).run()
    app.button(key='run_explicit_strategy').click().run()
    wait(app.session_state['_research_runner'])
    app.run()
    state = app.session_state['research_run_state_strategy']
    assert state.status.value == 'result'
    app.radio(key='workspace_route_selector').set_value('factors').run()
    app.radio(key='workspace_route_selector').set_value('strategy').run()
    assert not app.exception
    assert app.number_input(key='explicit_cost_strategy').value == .002
    assert app.number_input(key='explicit_strategy_fast_window').value == 15
    returned = app.session_state['research_run_state_strategy']
    assert returned.status.value == 'result' and returned.run_id == state.run_id
    assert returned.run_count == 1


def test_factor_controls_survive_workspace_return():
    app = AppTest.from_string('''
import streamlit as st
from portfolio_app.data import read_market_file
from portfolio_app.factor_research_view import render_factor_research
page = st.selectbox('page', ['factors', 'other'])
if page == 'factors':
    render_factor_research(read_market_file('portfolio_app/sample_data/quant_demo_multi_symbol.csv'), public_mode=True)
''').run()
    app.selectbox(key='factor_research_horizon').set_value(10).run()
    app.selectbox[0].set_value('other').run()
    app.selectbox[0].set_value('factors').run()
    assert not app.exception
    assert app.selectbox(key='factor_research_horizon').value == 10
