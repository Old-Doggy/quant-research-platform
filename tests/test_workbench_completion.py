from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from portfolio_app.data import read_market_file


ROOT = Path(__file__).resolve().parents[1]


def dashboard(monkeypatch):
    monkeypatch.setenv("PORTFOLIO_MODE", "local")
    app = AppTest.from_file(str(ROOT / "portfolio_app/app.py"), default_timeout=60).run()
    next(item for item in app.selectbox if item.label == "数据来源").set_value("合成示例").run()
    return app


def test_import_columns_preserve_stream_and_leading_zero_symbols():
    from portfolio_app.data_catalog import import_source_columns, preview_market_import
    source = BytesIO(b"ticker,day,o,h,l,c\n000001,20240102,10,12,9,11\n")
    source.name = "mapped.csv"
    source.seek(3)
    assert import_source_columns(source) == ["ticker", "day", "o", "h", "l", "c"]
    preview = preview_market_import(source, column_map={"ticker": "symbol", "day": "date", "o": "open", "h": "high", "l": "low", "c": "close"})
    assert source.tell() == 3
    assert preview["can_import"]
    assert preview["frame"]["symbol"].iloc[0] == "000001"


def test_blank_symbol_does_not_pass_strict_import():
    from portfolio_app.data_catalog import preview_market_import
    source = BytesIO(b"symbol,date,open,high,low,close\n,20240102,10,12,9,11\n")
    source.name = "blank.csv"
    assert not preview_market_import(source)["can_import"]


def test_indicator_preset_multiple_ma_and_panel_order_are_usable(monkeypatch):
    app = dashboard(monkeypatch)
    preset = next(item for item in app.selectbox if item.label == "指标预设")
    preset.set_value("趋势研究").run()
    assert not app.exception
    assert next(item for item in app.multiselect if item.label == "主图指标").value == ["MA", "EMA", "BOLL"]
    assert any(item.label == "附加均线周期" for item in app.multiselect)
    assert any(item.label == "优先副图" for item in app.selectbox)
    assert any(item.label == "下载指标模板" for item in app.get("download_button"))


def test_custom_portfolio_weights_and_stock_drilldown(monkeypatch):
    app = dashboard(monkeypatch)
    next(item for item in app.radio if item.label == "分析模式").set_value("等权组合").run()
    next(item for item in app.radio if item.label == "配置方式").set_value("自定义权重").run()
    # The current dashboard intentionally requires an explicit submission before
    # exposing calculated strategy drills. Editing allocation must stay a draft.
    app.button(key='submit_dashboard_research').click().run()
    import time
    deadline = time.monotonic() + 60
    while app.session_state['_research_runner'].snapshot()['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.03)
    app.run()
    assert not app.exception
    assert app.get("data_editor") or app.get("dataframe")
    assert any(item.value == "组合个股研究" for item in app.get("subheader"))
    assert len(app.get("iframe")) == 1
    assert not app.get("json")


def test_portfolio_weight_validation_is_finite_and_explicit():
    from portfolio_app.workbench_controls import validate_allocation
    assert validate_allocation({"A": 60, "B": 30}, 0.1) == {"A": 0.6, "B": 0.3}
    for weights in ({"A": 80, "B": 50}, {"A": float("nan"), "B": 90}, {"A": -1, "B": 91}):
        with pytest.raises(ValueError):
            validate_allocation(weights, 0.1)


def test_experiment_archive_reproduces_single_and_portfolio_and_records_inputs(tmp_path):
    from portfolio_app.experiments import build_experiment, open_experiment, reproduce_experiment, save_experiment
    source = read_market_file(ROOT / "portfolio_app/sample_data/quant_demo_multi_symbol.csv")
    symbols = sorted(source["symbol"].unique())[:2]
    source = source.loc[source["symbol"].isin(symbols)].copy()
    common = set.intersection(*(set(group.trade_date) for _, group in source.groupby('symbol')))
    source = source.loc[source.trade_date.isin(common)].copy()
    source['return'] = source.groupby('symbol').close.pct_change()
    for mode in ("single", "portfolio"):
        spec = {"mode": mode, "symbols": symbols if mode == "portfolio" else symbols[:1], "strategy_key": "trend",
                "params": {}, "transaction_cost": 0.001, "start_date": str(source["trade_date"].min().date()),
                "end_date": str(source["trade_date"].max().date()), "lookback": 720,
                "weights": {key: 0.45 for key in symbols}, "cash_weight": 0.1}
        archive = build_experiment(source, spec, name="实验样本")
        manifest, stored, result = open_experiment(archive)
        assert len(manifest["data_sha256"]) == 64
        assert manifest["execution_model"] == ('next_day_close' if mode == 'single' else 'lagged_signal_close_to_close_proxy')
        assert "engine_sha256" in manifest
        reproduced = reproduce_experiment(archive)
        pd.testing.assert_frame_equal(result, reproduced, check_dtype=False, check_exact=False, rtol=1e-10, atol=1e-10)
        assert not stored.empty
        path = save_experiment(tmp_path, archive)
        assert path.is_file()
        assert open_experiment(path.read_bytes())[0]["name"] == "实验样本"


def test_experiment_archive_rejects_tampered_data():
    import zipfile
    from portfolio_app.experiments import build_experiment, open_experiment
    source = read_market_file(ROOT / "portfolio_app/sample_data/quant_demo_single_symbol.csv")
    spec = {"mode": "single", "symbols": [source["symbol"].iloc[0]], "strategy_key": "trend", "params": {}, "transaction_cost": 0.001}
    archive = build_experiment(source, spec)
    changed = BytesIO()
    with zipfile.ZipFile(BytesIO(archive)) as src, zipfile.ZipFile(changed, "w") as dest:
        for name in src.namelist():
            dest.writestr(name, src.read(name) + b"\n" if name == "data.csv" else src.read(name))
    with pytest.raises(ValueError, match="checksum"):
        open_experiment(changed.getvalue())


def test_import_ui_mapping_and_confirmation(monkeypatch):
    from streamlit.runtime.uploaded_file_manager import UploadedFile, UploadedFileRec
    from streamlit.proto.Common_pb2 import FileURLs
    source = UploadedFile(UploadedFileRec("test", "custom.csv", "text/csv", b"ticker,day,o,h,l,c\n000001,20240102,10,12,9,11\n"), FileURLs())
    monkeypatch.setattr("streamlit.file_uploader", lambda *args, **kwargs: source)
    app = AppTest.from_string("from portfolio_app.workbench_controls import render_import_preview\nimport streamlit as st\nf = render_import_preview(st.file_uploader('source'), key='test')\nif f is not None: st.success('ACCEPTED')").run()
    for field, column in {"symbol": "ticker", "trade_date": "day", "open": "o", "high": "h", "low": "l", "close": "c"}.items():
        next(item for item in app.selectbox if item.label == field).set_value(column).run()
    assert not app.exception
    assert not app.success
    app.checkbox[0].check().run()
    assert not app.exception
    assert app.success[0].value == "ACCEPTED"


def test_single_leg_and_all_cash_portfolio_are_renderable(monkeypatch):
    app = dashboard(monkeypatch)
    next(item for item in app.radio if item.label == "分析模式").set_value("等权组合").run()
    symbol_control = next(item for item in app.multiselect if item.label == "示例标的")
    symbol_control.set_value(symbol_control.value[:1]).run()
    assert not app.exception
    next(item for item in app.number_input if item.label == "组合现金权重").set_value(1.0).run()
    assert not app.exception


def test_experiment_save_and_replay_in_ui(monkeypatch, tmp_path):
    monkeypatch.setenv("PORTFOLIO_MODE", "local")
    app = AppTest.from_string(f'''from pathlib import Path
from portfolio_app.data import read_market_file
from portfolio_app.experiment_view import render_experiments
source = read_market_file(Path({str(ROOT / 'portfolio_app/sample_data/quant_demo_single_symbol.csv')!r}))
spec = {{"mode": "single", "symbols": [source["symbol"].iloc[0]], "strategy_key": "trend", "params": {{}}, "transaction_cost": 0.001}}
render_experiments(source, spec, Path({str(tmp_path)!r}))
''', default_timeout=60).run()
    next(item for item in app.button if item.label == "保存当前实验").click().run()
    assert not app.exception
    assert len(list(tmp_path.glob("*.zip"))) == 1
    next(item for item in app.button if item.label == "重新计算并核对").click().run()
    assert not app.exception
    assert any("一致" in message.value for message in app.success)


def test_template_contract_rejects_wrong_types_and_versions():
    from portfolio_app.workbench_controls import parse_indicator_template, serialize_indicator_template
    assert parse_indicator_template(b'{"schema":1,"indicators":[{"key":"MA"}]}')[0]["key"] == "MA"
    for data in (b"[]", b'{"schema":2,"indicators":[]}', b'{"schema":1,"indicators":{}}'):
        with pytest.raises(ValueError):
            parse_indicator_template(data)


def test_indicator_template_round_trip_preserves_visibility_and_panel_order():
    from portfolio_app.workbench_controls import parse_indicator_template, serialize_indicator_template

    config = [
        {"key": "BOLL", "params": {"period": 30, "stddev": 1.5}},
        {"key": "MA", "params": {"period": 20}},
        {"key": "MACD", "params": {}},
        {"key": "RSI", "params": {"period": 14}},
    ]
    exported = serialize_indicator_template(config)
    assert parse_indicator_template(exported) == [
        {"key": "BOLL", "params": {"period": 30, "stddev": 1.5}},
        {"key": "MA", "params": {"period": 20}},
        {"key": "MACD", "params": {"fast": 12, "slow": 26, "signal": 9}},
        {"key": "RSI", "params": {"period": 14}},
    ]


def test_indicator_template_rejects_more_than_three_subpanels():
    from portfolio_app.workbench_controls import serialize_indicator_template

    with pytest.raises(ValueError, match="at most 3"):
        serialize_indicator_template([{"key": key} for key in ("RSI", "MACD", "KDJ", "ATR")])


def test_allocation_tolerance_matches_research_contract():
    from portfolio_app.workbench_controls import validate_allocation
    with pytest.raises(ValueError):
        validate_allocation({"A": 99.999995}, 0)
