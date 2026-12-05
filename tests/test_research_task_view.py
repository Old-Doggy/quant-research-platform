from threading import Event
import time

from streamlit.testing.v1 import AppTest
import pytest

from portfolio_app.research_task_view import research_task_status_label

APP = '''
import streamlit as st
from portfolio_app.research_task_view import background_task
identity = st.selectbox('draft', ['a', 'b'])
start = st.button('run')
def compute(token):
    entered.set()
    release.wait(5)
    token.checkpoint()
    return {'answer': identity}
task, result = background_task(workspace='probe', identity=identity,
    compute=compute, start=start, public_mode=True)
if result is not None:
    st.session_state['saved'] = result
'''


def test_research_task_status_label_uses_phase_and_recovery_copy():
    assert research_task_status_label({'status': 'idle'}) == '草案 / Draft · 尚未运行'
    assert research_task_status_label({'status': 'queued'}) == '排队中 / Queued'
    assert research_task_status_label({'status': 'running', 'phase': 'analysis'}) == '计算中 / Computing · 计算信号 / Computing signals'
    assert research_task_status_label({'status': 'succeeded', 'cache_hit': True}) == '已完成 / Complete · 命中缓存'
    assert research_task_status_label({'status': 'failed'}) == '失败 / Failed · 可恢复'


def test_research_task_status_label_rejects_unknown_task_status():
    with pytest.raises(ValueError, match='unknown research task status'):
        research_task_status_label({'status': 'mystery'})


def wait(runner):
    end = time.monotonic() + 8
    while runner.snapshot()['status'] == 'running' and time.monotonic() < end:
        time.sleep(.01)
    assert runner.snapshot()['status'] != 'running'


def make_app():
    entered, release = Event(), Event()
    # Fetch objects on the UI thread; workers use only captured references.
    source = APP.replace('def compute(token):', "entered = st.session_state['entered']\nrelease = st.session_state['release']\ndef compute(token):")
    app = AppTest.from_string(source, default_timeout=15)
    app.session_state['entered'], app.session_state['release'] = entered, release
    return app.run(), entered, release


def test_ui_cancel_and_changed_draft_never_deliver_results():
    for change_draft in (False, True):
        app, entered, release = make_app()
        app.button[0].click().run()
        assert entered.wait(2)
        if change_draft:
            app.selectbox[0].set_value('b').run()
        else:
            app.button(key='cancel_background_research_probe').click().run()
        release.set()
        wait(app.session_state['_research_runner'])
        app.run()
        assert not app.exception
        assert 'saved' not in app.session_state
        assert app.session_state['_research_runner'].snapshot()['status'] == 'cancelled'


def test_ui_cache_delivers_once_without_rerun_recompute():
    app, entered, release = make_app()
    release.set()
    app.button[0].click().run()
    wait(app.session_state['_research_runner'])
    app.run()
    assert app.session_state['saved'] == {'answer': 'a'}
    app.run()
    assert not app.exception
    app.button[0].click().run()
    wait(app.session_state['_research_runner'])
    app.run()
    assert app.session_state['_research_runner'].snapshot()['cache_hit']
    assert app.session_state['_research_runner'].cache.stats().computations == 1


def test_corrupt_journal_is_not_loaded_as_success(tmp_path, monkeypatch):
    import portfolio_app.research_task_view as view
    path = tmp_path / 'bad.sqlite'
    path.write_bytes(b'broken partial data')
    original = view.TaskJournal
    monkeypatch.setattr(view, 'TaskJournal', lambda requested: original(path))
    app = AppTest.from_string('''
from portfolio_app.research_task_view import session_runner
import streamlit as st
runner = session_runner(public_mode=False)
st.write(runner.snapshot()['status'])
''').run()
    assert not app.exception
    assert any('损坏' in warning.value for warning in app.warning)
    assert app.session_state['_research_runner'].snapshot()['status'] == 'idle'


def test_completed_task_survives_another_workspace_run_before_return():
    app = AppTest.from_string('''
import streamlit as st
from portfolio_app.research_task_view import background_task
workspace = st.selectbox('workspace', ['first', 'second'])
start = st.button('run')
task, result = background_task(workspace=workspace, identity=workspace,
    compute=lambda token: {'answer': workspace}, start=start, public_mode=True)
if result is not None:
    st.session_state['result_' + workspace] = result
''').run()
    app.button[0].click().run()
    wait(app.session_state['_research_runner'])
    app.selectbox[0].set_value('second').run()
    app.button[0].click().run()
    wait(app.session_state['_research_runner'])
    app.run()
    app.selectbox[0].set_value('first').run()
    assert not app.exception
    assert app.session_state['result_first'] == {'answer': 'first'}
    assert app.session_state['result_second'] == {'answer': 'second'}


def test_previous_view_preserves_failed_state_and_never_recomputes():
    app = AppTest.from_string('''
import streamlit as st
from portfolio_app.research_run_adapter import sync_draft, run_explicit
from portfolio_app.research_task_view import previous_run_view
state = st.session_state.get('state')
if state is None:
    state = run_explicit(sync_draft(None, {'context_id':'test', 'cost':1}), lambda: {'answer':42})
    state = run_explicit(sync_draft(state, {'context_id':'test', 'cost':2}),
        lambda: (_ for _ in ()).throw(ValueError('private input')))
    st.session_state['state'] = state
view = previous_run_view(state, workspace='strategy')
if view.result:
    st.write(view.result['answer'])
''').run()
    app.button(key='strategy_previous_result').click().run()
    state = app.session_state['state']
    assert not app.exception
    assert state.status.value == 'failed' and state.run_count == 2
    assert state.draft['cost'] == 2
    assert any('仅供查看' in item.value for item in app.warning)
