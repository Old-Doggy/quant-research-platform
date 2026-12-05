from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def local_data(tmp_path, monkeypatch):
    root = tmp_path / "data"
    (root / "daily_qfq_merged").mkdir(parents=True)
    raw = pd.read_csv(ROOT / "portfolio_app/sample_data/quant_demo_single_symbol.csv")
    for code in ("000001.SZ", "000002.SZ"):
        raw.assign(ts_code=code).to_parquet(root / "daily_qfq_merged" / f"{code}.parquet")
    pd.DataFrame({"ts_code": ["000001.SZ", "000002.SZ"], "name": ["测试银行", "测试公司"]}).to_csv(root / "stock_basic.csv", index=False)
    monkeypatch.setenv("PORTFOLIO_DATA_ROOT", str(root))
    return root


def dashboard(monkeypatch):
    monkeypatch.setenv("PORTFOLIO_MODE", "local")
    app = AppTest.from_file(str(ROOT / "portfolio_app/app.py"), default_timeout=60).run()
    return app


def submit_research(app):
    import time
    app.button(key='submit_dashboard_research').click().run()
    deadline = time.monotonic() + 60
    while app.session_state['_research_runner'].snapshot()['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.03)
    app.run()
    assert not app.exception


def test_local_stock_workspace_prefers_available_real_history_and_has_one_chart(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    source = next(control for control in app.selectbox if control.label == "数据来源")
    assert source.value == "本地行情"
    assert not app.exception
    assert len(app.get("iframe")) == 1
    assert not any("single-price" in str(element.proto) for element in app.get("plotly_chart"))
    assert any(metric.label == "最近收盘" for metric in app.metric)
    text = "\n".join(str(element.value) for kind in ("caption", "markdown", "warning") for element in app.get(kind))
    assert "历史行情" in text
    assert any(button.key == "context_data_method" for button in app.button)
    assert not any(metric.label == "策略区间收益" for metric in app.metric)
    assert any("测试银行" in str(element.value) for element in app.get("subheader"))
    assert any(element.value == "最近行情" for element in app.get("subheader"))
    assert not app.get("json")


def test_watch_controls_are_accessible_in_main_page(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    assert any(control.label == "搜索代码或名称" for control in app.text_input)
    assert not any(control.label == "指标预设" for control in app.sidebar.selectbox)
    assert not any(control.label in {"主图指标", "副图指标"} for control in app.sidebar.multiselect)
    assert {control.label for control in app.multiselect} >= {"主图指标", "副图指标"}
    assert "本地历史行情" in app.get("iframe")[0].proto.srcdoc


def test_switching_stock_data_source_does_not_reuse_incompatible_date_range(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    source = next(control for control in app.selectbox if control.label == "数据来源")
    source.set_value("合成示例").run()
    assert not app.exception
    assert any(metric.label == "最近收盘" for metric in app.metric)
    assert len(app.get("iframe")) == 1


def test_invalid_strategy_parameters_report_validation_errors(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    next(control for control in app.slider if control.label == "短期均线窗口").set_value(60).run()
    next(control for control in app.slider if control.label == "中期均线窗口").set_value(30).run()
    assert not app.exception
    assert app.error


def test_invalid_indicator_parameters_report_validation_errors(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    next(control for control in app.number_input if control.label == "MACD fast").set_value(60).run()
    assert not app.exception
    assert app.error


def test_local_portfolio_respects_selected_date_range(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    next(control for control in app.radio if control.label == "分析模式").set_value("等权组合").run()
    control = next(control for control in app.date_input if control.label == "回测日期范围")
    end = pd.Timestamp(control.value[1])
    start = end - pd.Timedelta(days=60)
    control.set_value((start.date(), end.date())).run()
    assert not app.exception
    submit_research(app)
    data = next(element.value for element in app.dataframe if "trade_date" in element.value.columns)
    assert data["trade_date"].min() >= start
    assert data["trade_date"].max() <= end


def test_local_stock_entry_supports_name_search_watchlist_and_recent_record(monkeypatch, local_data, tmp_path):
    monkeypatch.setenv("PORTFOLIO_STATE_DIR", str(tmp_path / "state"))
    app = dashboard(monkeypatch)

    search = next(control for control in app.text_input if control.label == "搜索代码或名称")
    search.set_value("测试银行").run()

    assert not app.exception
    assert any("测试银行" in str(element.value) for element in app.get("subheader"))
    assert any(button.label == "加入自选" for button in app.button)
    visible = "\n".join(str(element.value) for kind in ("caption", "markdown", "warning") for element in app.get(kind))
    assert "最近访问" in visible
    assert str(local_data) not in visible
    assert not any(control.label == "本地数据目录" for control in app.text_input)


def test_market_period_and_quote_window_are_independent_from_backtest_window(monkeypatch, local_data):
    app = dashboard(monkeypatch)
    period = next(control for control in app.selectbox if control.label == "行情周期")
    period.set_value("1w").run()

    assert not app.exception
    assert any("周K" in str(element.value) for element in app.get("caption"))
    date_inputs = [control for control in app.date_input]
    assert {control.label for control in date_inputs} >= {"回测日期范围", "行情日期范围"}
    backtest = next(control for control in date_inputs if control.label == "回测日期范围")
    market = next(control for control in date_inputs if control.label == "行情日期范围")
    original_backtest = tuple(backtest.value)
    end = pd.Timestamp(market.value[1])
    market.set_value((end - pd.Timedelta(days=30), end)).run()

    assert not app.exception
    updated_backtest = next(control for control in app.date_input if control.label == "回测日期范围")
    assert tuple(updated_backtest.value) == original_backtest
