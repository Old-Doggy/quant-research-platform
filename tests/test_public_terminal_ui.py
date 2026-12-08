from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_public_terminal_uses_shared_charts_and_explicit_runs():
    entrypoint = Path(__file__).resolve().parents[1] / 'streamlit_public_workbench.py'
    app = AppTest.from_file(entrypoint, default_timeout=60).run()
    next(r for r in app.sidebar.radio if r.label == '研究工作区').set_value('策略回测').run()
    assert not app.exception
    assert not app.get('plotly_chart')
    app.button[0].click().run()
    assert not app.exception
    assert len(app.get('plotly_chart')) == 1
    previous = app.session_state['strategy_result']
    app.number_input[0].set_value(20).run()
    assert app.session_state['strategy_result'] == previous
    next(r for r in app.sidebar.radio if r.label == '研究工作区').set_value('因子研究').run()
    app.button[0].click().run()
    assert not app.exception
    assert len(app.get('plotly_chart')) == 2
