from __future__ import annotations

import pandas as pd

from portfolio_app.data import normalise_market_frame
from portfolio_app.indicators import add_chart_indicators
from portfolio_app.local_app import (
    build_single_stock_snapshot,
    build_stock_quote_table,
    build_drawdown_chart,
    build_equity_chart_key,
    build_portfolio_contribution_chart,
    build_portfolio_contribution_frame,
    build_portfolio_exposure_chart,
    build_portfolio_trade_event_frame,
    build_price_chart,
    build_robustness_chart,
    build_strategy_result_position_frame,
    build_strategy_result_diagnostics,
    build_strategy_focus_event_id,
    build_strategy_result_trade_frame,
    build_strategy_comparison_chart,
    build_trade_event_frame,
)
from portfolio_app.backtest import run_backtest
from portfolio_app.reports import (
    build_robustness_report,
    build_strategy_comparison,
    explain_report_limitations,
)
from portfolio_app.strategies import generate_signal


def _sample_frame() -> pd.DataFrame:
    dates = pd.date_range("2024-01-02", periods=120, freq="B")
    close = pd.Series(100 + pd.Series(range(len(dates))), dtype=float)
    return normalise_market_frame(
        pd.DataFrame(
            {
                "date": dates.strftime("%Y%m%d"),
                "symbol": "DEMO",
                "open": close - 0.5,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "volume": 1000,
            }
        )
    )


def test_chart_indicators_produce_expected_display_columns_without_mutation():
    frame = _sample_frame()
    result = add_chart_indicators(frame)
    assert len(result) == len(frame)
    assert {"ma5", "ma20", "ma60", "bb_upper", "rsi14", "macd", "k", "d", "j", "atr14", "vol_ma20"}.issubset(result.columns)
    assert "ma20" not in frame.columns


def test_terminal_chart_contains_price_volume_and_selected_indicator_panels():
    frame = _sample_frame()
    chart = build_price_chart(frame, "DEMO", overlay_indicators=["MA20", "布林带"], panel_indicators=["RSI", "MACD", "KDJ", "ATR"])
    names = {trace.name for trace in chart.data}
    assert {"DEMO", "成交量", "RSI(14)", "DIF", "DEA", "K", "D", "J", "ATR(14)"}.issubset(names)
    axes = [chart.layout[key] for key in chart.layout if key.startswith('xaxis')]
    assert sum(axis.rangeslider.visible is True for axis in axes) == 1
    assert chart.layout.xaxis6.rangeslider.visible is True
    assert chart.layout.height >= 700


def test_terminal_chart_has_stable_responsive_layout_settings():
    chart = build_price_chart(_sample_frame(), "DEMO", overlay_indicators=[], panel_indicators=[])
    assert chart.layout.autosize is True
    assert chart.layout.margin.t >= 90
    assert chart.layout.hovermode == "x unified"


def test_terminal_chart_starts_with_readable_window_and_locks_to_market_date_bounds():
    frame = _sample_frame()
    chart = build_price_chart(frame, "DEMO", overlay_indicators=[], panel_indicators=[], initial_bars=40)
    xaxis = chart.layout.xaxis
    assert xaxis.autorange is False
    assert pd.Timestamp(xaxis.range[1]) == frame["trade_date"].max()
    assert pd.Timestamp(xaxis.range[0]) == frame["trade_date"].iloc[-40]
    assert pd.Timestamp(xaxis.minallowed) == frame["trade_date"].min()
    assert pd.Timestamp(xaxis.maxallowed) == frame["trade_date"].max()
    assert xaxis.rangeslider.visible is False
    assert chart.layout.xaxis3.rangeslider.visible is True
    assert {button.label for button in xaxis.rangeselector.buttons} >= {"1个月", "3个月", "6个月", "1年", "全部"}


def test_single_stock_result_exposes_drawdown_and_public_trade_table():
    signalled = generate_signal(_sample_frame(), "trend")
    result, metrics = run_backtest(signalled)

    assert "drawdown" in result.columns
    assert result["drawdown"].eq(result["equity"] / result["equity"].cummax() - 1).all()
    assert metrics["event_count"] == len(result.attrs["trade_events"])

    trades = build_trade_event_frame(result.attrs["trade_events"])
    assert {"decision_date", "effective_date", "side", "reason_code", "reason_text_public", "price", "status"}.issubset(trades.columns)
    assert set(trades["status"]) == {"FILLED"}
    assert (pd.to_datetime(trades["decision_date"]) <= pd.to_datetime(trades["effective_date"])).all()


def test_price_chart_uses_fill_events_for_markers_and_exposes_event_context():
    signalled = generate_signal(_sample_frame(), "trend")
    result, _ = run_backtest(signalled)
    fills = [event for event in result.attrs["trade_events"] if event["event_type"] == "FILL"]

    chart = build_price_chart(result, "DEMO", overlay_indicators=[], panel_indicators=[], trade_events=result.attrs["trade_events"])
    buy_trace = next(trace for trace in chart.data if trace.name == "买入")
    expected_buy_dates = [event["effective_date"] for event in fills if event["side"] == "BUY"]

    assert list(pd.to_datetime(buy_trace.x).strftime("%Y-%m-%d")) == expected_buy_dates
    assert "customdata" in str(buy_trace.hovertemplate)
    assert any("" != str(value) for value in buy_trace.customdata)


def test_single_stock_empty_trade_state_has_stable_empty_views():
    frame = _sample_frame()
    frame["signal"] = 0
    result, metrics = run_backtest(frame)

    assert metrics["trades"] == 0
    assert build_trade_event_frame(result.attrs["trade_events"]).empty
    drawdown = build_drawdown_chart(result)
    assert len(drawdown.data) == 1
    assert drawdown.data[0].name == "回撤"


def test_chart_builders_provide_distinct_streamlit_keys_for_reused_single_stock_views():
    assert build_price_chart(_sample_frame(), "DEMO").layout.title.text
    assert build_equity_chart_key("single-overview") != build_equity_chart_key("single-strategy")


def test_single_stock_presentation_prioritizes_current_quote_and_strategy_state():
    frame = _sample_frame()
    signalled = generate_signal(frame, "trend")
    result, _ = run_backtest(signalled)

    snapshot = build_single_stock_snapshot(result, symbol="DEMO")
    assert snapshot["symbol"] == "DEMO"
    assert snapshot["latest_date"] == frame["trade_date"].iloc[-1].strftime("%Y-%m-%d")
    assert snapshot["close"] == frame["close"].iloc[-1]
    assert "daily_change" in snapshot
    assert snapshot["strategy_state"] in {"持有", "观望"}

    table = build_stock_quote_table(result, limit=12)
    assert list(table.columns) == ["日期", "开盘", "最高", "最低", "收盘", "涨跌幅", "成交量", "成交额", "换手率"]
    assert len(table) == 12
    assert table.iloc[0]["日期"] == frame["trade_date"].iloc[-12].strftime("%Y-%m-%d")
    assert table.iloc[0]["涨跌幅"] != "--"


def test_readable_quote_view_keeps_missing_values_and_state_unknown():
    import pytest

    frame = _sample_frame().iloc[:1].drop(columns=["amount", "turnover_rate", "pre_close"])
    snapshot = build_single_stock_snapshot(frame)
    assert snapshot["daily_change"] is None
    table = build_stock_quote_table(frame)
    assert table.iloc[0]["成交额"] == "--"
    assert table.iloc[0]["换手率"] == "--"
    assert table.iloc[0]["涨跌幅"] == "--"
    with pytest.raises(ValueError, match="requires data"):
        build_single_stock_snapshot(frame.iloc[:0])


def test_readable_trades_keep_dates_reasons_and_only_real_simulated_fills():
    from portfolio_app.stock_view import build_readable_trades

    result, _ = run_backtest(generate_signal(_sample_frame(), "trend"))
    events = result.attrs["trade_events"]
    table = build_readable_trades(events)
    assert len(table) == len([event for event in events if event["event_type"] == "FILL"])
    assert set(table["操作"]) <= {"买入", "卖出"}
    assert set(table.columns) == {"事件ID", "信号日期", "执行日期", "操作", "模拟成交价", "触发原因"}
    assert table["触发原因"].str.len().gt(0).all()


def test_strategy_result_tables_keep_signal_order_fill_and_snapshot_state():
    from portfolio_app.strategy_result_details import build_strategy_result_details

    result, _ = run_backtest(generate_signal(_sample_frame(), "trend"))
    details = build_strategy_result_details(result.attrs["trade_events"], initial_cash=100_000.0)

    trade_table = build_strategy_result_trade_frame(details)
    position_table = build_strategy_result_position_frame(details)

    assert {"信号日期", "执行日期", "状态", "原因", "信号ID", "订单ID", "成交ID"}.issubset(trade_table.columns)
    assert len(trade_table) == details["summary"]["orders"]
    assert set(trade_table["状态"]) == {"已成交"}
    assert len(position_table) == details["summary"]["fills"]
    assert position_table.iloc[-1]["现金"] < 100_000.0


def test_strategy_result_tables_have_explicit_empty_state():
    empty = {"summary": {"signals": 0, "orders": 0, "fills": 0, "rejected_orders": 0}, "trades": [], "positions": []}

    assert build_strategy_result_trade_frame(empty).empty
    assert build_strategy_result_position_frame(empty).empty


def test_strategy_result_diagnostics_surface_capability_quality_and_participation():
    research_diagnostics = {
        "signal_coverage": 0.25,
        "warmup_bars": 60,
        "execution_lag_days": 1,
        "data_quality": {"status": "需复核"},
    }
    details = {"summary": {"signals": 4, "orders": 3, "fills": 2, "rejected_orders": 1}}
    performance = {"diagnostics": {"empty_trade_state": False}}

    diagnostics = build_strategy_result_diagnostics(research_diagnostics, details, performance)

    assert diagnostics == {
        "交易能力": "离线模拟",
        "估值时点": "历史收盘数据，非实时",
        "数据质量": "需复核",
        "预热期": "60 根",
        "信号参与率": "25.00%",
        "拒单": "1",
        "未成交订单": "1",
        "归档": "可下载",
    }


def test_strategy_focus_event_id_prefers_fill_then_order_then_signal():
    assert build_strategy_focus_event_id({"成交ID": "fill-1", "订单ID": "order-1", "信号ID": "signal-1"}) == "fill-1"
    assert build_strategy_focus_event_id({"成交ID": None, "订单ID": "order-1", "信号ID": "signal-1"}) == "order-1"
    assert build_strategy_focus_event_id({"成交ID": None, "订单ID": None, "信号ID": "signal-1"}) == "signal-1"
    assert build_strategy_focus_event_id({"成交ID": None, "订单ID": None, "信号ID": None}) is None


def test_local_market_data_is_a_real_single_stock_entrypoint(tmp_path):
    from portfolio_app.data import list_local_symbols, load_local_symbol

    root = tmp_path / "daily_qfq_merged"
    root.mkdir()
    _sample_frame().assign(ts_code="000001.SZ").drop(columns="symbol").to_parquet(root / "000001.SZ.parquet")
    symbols = list_local_symbols(tmp_path, "qfq")
    assert "000001.SZ" in symbols
    frame = load_local_symbol(tmp_path, "000001.SZ", "qfq")
    assert len(frame) == 120
    assert frame["symbol"].eq("000001.SZ").all()
    assert {"open", "high", "low", "close", "vol"}.issubset(frame.columns)


def test_robustness_and_comparison_charts_render_scenario_data():
    frame = _sample_frame()
    report = build_robustness_report(frame, "trend", windows=(60, 120), transaction_costs=(0.0, 0.001))
    comparison = build_strategy_comparison(frame, windows=(120,), transaction_costs=(0.001,))

    robustness_chart = build_robustness_chart(report)
    comparison_chart = build_strategy_comparison_chart(comparison)

    assert len(robustness_chart.data) == 1
    assert len(robustness_chart.data[0].x) == len(report)
    assert len(comparison_chart.data) == 3
    assert [axis.text for axis in comparison_chart.layout.annotations] == ["年化收益中位数", "夏普中位数", "最差回撤"]


def test_robustness_charts_keep_empty_state_renderable():
    empty_report = build_robustness_report(pd.DataFrame(), "trend")
    empty_comparison = build_strategy_comparison(pd.DataFrame())

    assert build_robustness_chart(empty_report).layout.title.text == "稳健性场景暂无结果"
    assert build_strategy_comparison_chart(empty_comparison).layout.title.text == "策略比较暂无结果"


def test_public_report_limitations_are_ready_for_page_display():
    limitations = explain_report_limitations(source_kind="synthetic_demo", execution_model="next_day_close")

    assert len(limitations) >= 4
    assert any("合成演示数据" in item for item in limitations)
    assert any("下一交易日收盘" in item for item in limitations)
    assert all("账户" not in item and "持仓" not in item for item in limitations)


def test_portfolio_views_expose_leg_contribution_exposure_and_trade_context():
    frames = {
        "AAA": generate_signal(_sample_frame(), "trend"),
        "BBB": generate_signal(_sample_frame().assign(close=lambda data: data["close"] * 0.8), "trend"),
    }
    portfolio, _ = __import__("portfolio_app.backtest", fromlist=["run_equal_weight_portfolio"]).run_equal_weight_portfolio(
        frames,
        strategy_key="trend",
    )
    contributions = portfolio.attrs["leg_contributions"]
    contribution_frame = build_portfolio_contribution_frame(contributions)
    assert {"trade_date", "AAA", "BBB"}.issubset(contribution_frame.columns)
    assert contribution_frame.filter(items=["AAA", "BBB"]).sum(axis=1).equals(portfolio["daily_return"])

    exposure_chart = build_portfolio_exposure_chart(portfolio)
    assert {"股票暴露", "现金"}.issubset({trace.name for trace in exposure_chart.data})
    contribution_chart = build_portfolio_contribution_chart(contribution_frame)
    assert {"AAA", "BBB"}.issubset({trace.name for trace in contribution_chart.data})

    trade_frame = build_portfolio_trade_event_frame(portfolio.attrs["trade_events"])
    assert {"组合腿", "方向", "原因代码", "公开解释", "执行日期"}.issubset(trade_frame.columns)
    assert set(trade_frame["组合腿"]) == {"AAA", "BBB"}


def test_portfolio_trade_and_contribution_views_are_stable_when_no_symbols_are_active():
    dates = _sample_frame()["trade_date"]
    contributions = build_portfolio_contribution_frame(
        pd.DataFrame({"trade_date": dates, "AAA": 0.0, "BBB": 0.0})
    )
    portfolio = pd.DataFrame(
        {
            "trade_date": dates,
            "equity": 1.0,
            "gross_exposure": 0.0,
            "cash_weight": 1.0,
        }
    )
    assert build_portfolio_trade_event_frame([]).empty
    assert contributions[["AAA", "BBB"]].eq(0).all().all()
    assert portfolio["cash_weight"].eq(1).all()
