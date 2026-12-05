from types import SimpleNamespace

import pandas as pd

from portfolio_app.data import normalise_market_frame
from portfolio_app.context_status_bar import current_context_research_state
from portfolio_app.research_submission import ResearchSubmission


def test_alphanumeric_tickers_never_merge_during_import():
    codes = ['DEMO_01', 'X01', 'BRK-B', '1', '600000.SH']
    raw = pd.DataFrame(dict(symbol=codes, trade_date=['2024-01-02'] * len(codes),
                            open=10, high=12, low=9, close=11))
    normalized = normalise_market_frame(raw)
    assert set(normalized.symbol) == {'DEMO_01', 'X01', 'BRK-B', '000001', '600000.SH'}
    assert len(normalized) == len(raw)


def test_changed_watch_draft_does_not_borrow_completed_task_status():
    session = dict(_research_runner=SimpleNamespace(snapshot=lambda: {'status': 'succeeded'}),
                   _research_task_owner=('dashboard', 'old'),
                   _current_task_identity_dashboard='new',
                   dashboard_research_submission=ResearchSubmission('old', {}, False))
    assert current_context_research_state(SimpleNamespace(active_workspace='watch'),
                                         session_state=session) == 'stale'
    session['_current_task_identity_dashboard'] = 'old'
    session['_research_task_owner'] = ('factors', 'another')
    assert current_context_research_state(SimpleNamespace(active_workspace='watch'),
                                         session_state=session) == 'result'


def test_changed_factor_draft_does_not_borrow_completed_task_status():
    session = dict(_research_runner=SimpleNamespace(snapshot=lambda: {'status': 'succeeded'}),
                   _research_task_owner=('factors', 'old'), _current_task_identity_factors='new')
    assert current_context_research_state(SimpleNamespace(active_workspace='factors'),
                                         session_state=session) == 'draft'


def test_empty_watch_import_does_not_show_previous_dataset(monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    app = AppTest.from_file(str(Path('portfolio_app/local_app.py').resolve()), default_timeout=30)
    app.run()
    app.selectbox(key='dashboard_source').select('合成示例').run()
    assert app.session_state['_actual_context_watch']['as_of']
    app.selectbox(key='dashboard_source').select('文件导入').run()
    assert not app.exception
    bar = next(m.value for m in app.markdown if "<div class='quant-context-status'>" in m.value)
    assert 'No valid input' in bar
    assert 'Synthetic' not in bar
