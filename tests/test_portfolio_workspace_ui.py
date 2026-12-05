from pathlib import Path

from streamlit.testing.v1 import AppTest
from types import SimpleNamespace

import pandas as pd

from portfolio_app.portfolio_workspace_view import build_portfolio_research_summary


ROOT = Path(__file__).resolve().parents[1]


def test_portfolio_research_summary_surfaces_account_cash_turnover_and_risk():
    result = SimpleNamespace(
        metrics={
            "total_return": 0.12,
            "max_drawdown": -0.08,
            "total_cost": 123.4,
            "fills": 7,
            "rejected": 2,
        },
        config={"initial_cash": 10000},
        accounting=SimpleNamespace(
            ledger=pd.DataFrame([
                {"nav": 10000, "cash": 4000, "cash_weight": .4, "gross_exposure": .6,
                 "net_exposure": .6, "turnover_notional": 100, "reconciliation_delta": 0},
                {"nav": 11200, "cash": 3000, "cash_weight": .267857, "gross_exposure": .732143,
                 "net_exposure": .732143, "turnover_notional": 200, "reconciliation_delta": 0},
            ]),
            risk={"status": "available", "annual_volatility": .2, "sharpe": 1.1,
                  "sortino": 1.5, "concentration_hhi": .42, "observations": 40},
            diagnostics={"contribution_status": "reconciled"},
        ),
    )

    summary = build_portfolio_research_summary(result)

    assert summary["return"] == .12
    assert summary["drawdown"] == -.08
    assert summary["cash_weight"] == .267857
    assert summary["turnover"] == .03
    assert summary["cost"] == 123.4
    assert summary["fills"] == 7 and summary["rejected"] == 2
    assert summary["risk"]["sharpe"] == 1.1
    assert summary["reconciliation"] == "reconciled"


def test_portfolio_research_summary_handles_empty_risk_and_empty_ledger():
    result = SimpleNamespace(
        metrics={}, config={"initial_cash": 10000},
        accounting=SimpleNamespace(ledger=pd.DataFrame(), risk={}, diagnostics={}),
    )

    summary = build_portfolio_research_summary(result)

    assert summary["cash_weight"] is None
    assert summary["turnover"] is None
    assert summary["fills"] == 0 and summary["rejected"] == 0
    assert summary["risk"]["status"] == "unavailable"


def wait_task(view):
    import time
    deadline = time.monotonic() + 45
    while view.session_state['_research_runner'].snapshot()['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.03)
    view.run()
    assert view.session_state['_research_runner'].snapshot()['status'] != 'running'
    return view


def app():
    return AppTest.from_string('''
from pathlib import Path
from portfolio_app.data import read_market_file
from portfolio_app.portfolio_workspace_view import render_portfolio_workspace
frame = read_market_file(Path("portfolio_app/sample_data/quant_demo_multi_symbol.csv"))
render_portfolio_workspace(frame, context_id="test", public_mode=False)
''', default_timeout=60).run()


def test_explicit_run_drilldown_survives_rerender_without_recomputing():
    view = app()
    assert not view.exception
    assert "Draft" in [i.value for i in view.info][0]
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    assert not view.exception
    state = view.session_state["portfolio_workspace_run"]
    assert state.run_count == 1
    assert "portfolio_date" in [i.key for i in view.selectbox]
    dates = view.selectbox(key="portfolio_date").options
    view.selectbox(key="portfolio_date").select(dates[70]).run()
    view.selectbox(key="portfolio_symbol").select("SYNTH_ALPHA").run()
    assert not view.exception
    assert view.session_state["portfolio_workspace_run"].run_count == 1
    assert view.session_state["portfolio_selection"]["symbol"] == "SYNTH_ALPHA"
    view.run()
    assert view.selectbox(key="portfolio_date").value == dates[70]


def test_config_change_marks_stale_and_hides_current_archive():
    view = app()
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    view.number_input(key="portfolio_cash").set_value(.3).run()
    assert not view.exception
    assert view.session_state["portfolio_workspace_run"].status.value == "stale"
    assert not any(i.key == "portfolio_date" for i in view.selectbox)


def test_all_cash_run_has_readable_empty_positions_and_orders():
    view = app()
    view.number_input(key="portfolio_cash").set_value(1.0).run()
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    assert not view.exception
    assert "当前筛选无持仓" in [i.value for i in view.info]
    assert "当前筛选无订单" in [i.value for i in view.info]


def test_failed_run_keeps_last_success_and_retry_recovers(monkeypatch):
    import portfolio_app.portfolio_workspace_view as workspace

    view = app()
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    previous = view.session_state["portfolio_workspace_run"].last_success_run_id
    compute = workspace.run_portfolio_workspace
    def fail(*args, **kwargs):
        raise ValueError("验收用数据缺失")
    view.session_state["_research_runner"].cache = __import__("portfolio_app.research_result_cache",fromlist=["ResearchResultCache"]).ResearchResultCache()
    monkeypatch.setattr(workspace, "run_portfolio_workspace", fail)
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    state = view.session_state["portfolio_workspace_run"]
    assert state.status.value == "failed"
    assert state.last_success_run_id == previous
    assert state.last_success is not None
    assert any("失败" in item.value for item in view.error)
    assert not view.get("download_button")
    view.button(key='portfolio_previous_result').click().run()
    assert not view.exception
    assert view.session_state['portfolio_workspace_run'].status.value == 'failed'
    assert any('仅供查看' in item.value for item in view.warning)
    assert any(i.key == 'portfolio_date' for i in view.selectbox)
    monkeypatch.setattr(workspace, "run_portfolio_workspace", compute)
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    assert not view.exception
    state = view.session_state["portfolio_workspace_run"]
    assert state.status.value == "result" and state.run_count == 3
    assert state.last_success_run_id != previous


def test_single_symbol_portfolio_and_public_archive_boundary():
    view = AppTest.from_string('''
from pathlib import Path
from portfolio_app.data import read_market_file
from portfolio_app.portfolio_workspace_view import render_portfolio_workspace
frame = read_market_file(Path("portfolio_app/sample_data/quant_demo_multi_symbol.csv"))
render_portfolio_workspace(frame, context_id="test", public_mode=True)
''', default_timeout=60).run()
    view.multiselect(key="portfolio_symbols").set_value(["SYNTH_ALPHA"]).run()
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    assert not view.exception
    state = view.session_state["portfolio_workspace_run"]
    assert state.result["baseline"].inputs["symbols"] == ["SYNTH_ALPHA"]
    assert state.result["scenarios"].shape[0] == 3
    labels = [item.proto.label for item in view.get("download_button")]
    assert labels == ["下载公开组合摘要"]


def test_changed_input_prices_mark_old_result_stale_without_running():
    view = AppTest.from_string('''
from pathlib import Path
import streamlit as st
from portfolio_app.data import read_market_file
from portfolio_app.portfolio_workspace_view import render_portfolio_workspace
frame = read_market_file(Path("portfolio_app/sample_data/quant_demo_multi_symbol.csv"))
if st.session_state.get("replace_prices"):
    frame[["open", "high", "low", "close"]] *= 2
render_portfolio_workspace(frame, context_id="same-context", public_mode=False)
''', default_timeout=60).run()
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    previous = view.session_state["portfolio_workspace_run"].run_id
    view.session_state["replace_prices"] = True
    view.run()
    state = view.session_state["portfolio_workspace_run"]
    assert state.status.value == "stale"
    assert state.run_count == 1 and state.last_success_run_id == previous
    assert not view.get("download_button")


def test_return_from_another_workspace_keeps_configuration_and_selection():
    view = AppTest.from_string('''
from pathlib import Path
import streamlit as st
from portfolio_app.data import read_market_file
from portfolio_app.portfolio_workspace_view import render_portfolio_workspace
page = st.selectbox("验收页面", ["portfolio", "other"], key="test_page")
if page == "portfolio":
    frame = read_market_file(Path("portfolio_app/sample_data/quant_demo_multi_symbol.csv"))
    render_portfolio_workspace(frame, context_id="test", public_mode=False)
''', default_timeout=60).run()
    view.multiselect(key="portfolio_symbols").set_value(["SYNTH_ALPHA"]).run()
    view.number_input(key="portfolio_cost").set_value(25).run()
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    date = view.selectbox(key="portfolio_date").options[60]
    view.selectbox(key="portfolio_date").select(date).run()
    view.selectbox(key="portfolio_symbol").select("SYNTH_ALPHA").run()
    original = view.session_state["portfolio_workspace_run"].run_id
    view.selectbox(key="test_page").set_value("other").run()
    view.selectbox(key="test_page").set_value("portfolio").run()
    assert not view.exception
    assert view.multiselect(key="portfolio_symbols").value == ["SYNTH_ALPHA"]
    assert view.number_input(key="portfolio_cost").value == 25
    assert view.session_state["portfolio_workspace_run"].run_id == original
    assert view.selectbox(key="portfolio_date").value == date
    assert view.selectbox(key="portfolio_symbol").value == "SYNTH_ALPHA"


def test_portfolio_page_exposes_equal_weight_control_and_strategy_leg_tab():
    view = app()
    assert not view.exception
    assert view.button(key="portfolio_equal_weight")
    view.button(key="portfolio_run").click().run()
    wait_task(view)
    assert not view.exception
    assert "策略腿贡献" in [tab.label for tab in view.tabs]
