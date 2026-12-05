from __future__ import annotations

import pandas as pd
import pytest

from portfolio_app.data import normalise_market_frame
from portfolio_app.reports import (
    build_portfolio_robustness_report,
    build_robustness_report,
    build_robustness_summary,
    build_strategy_comparison,
    explain_report_limitations,
)
from portfolio_app.strategies import generate_signal


def _frame(rows: int = 260) -> pd.DataFrame:
    dates = pd.date_range("2022-01-03", periods=rows, freq="B")
    close = pd.Series(100 + pd.Series(range(rows), dtype=float) * 0.2)
    return normalise_market_frame(
        pd.DataFrame(
            {
                "date": dates.strftime("%Y%m%d"),
                "symbol": "DEMO",
                "open": close,
                "high": close + 1,
                "low": close - 1,
                "close": close,
                "volume": 1000,
                "roe": 12,
                "pb": 2,
            }
        )
    )


def test_robustness_report_runs_multiple_windows_and_cost_scenarios():
    report = build_robustness_report(
        _frame(),
        strategy_key="trend",
        windows=(120, 220),
        transaction_costs=(0.0, 0.001, 0.002),
    )

    assert len(report) == 6
    assert {"window_bars", "transaction_cost", "total_return", "annual_return", "sharpe", "max_drawdown", "trades", "event_count"}.issubset(report.columns)
    assert set(report["window_bars"]) == {120, 220}
    assert set(report["transaction_cost"]) == {0.0, 0.001, 0.002}
    assert report["event_count"].ge(0).all()


def test_robustness_summary_reports_dispersion_and_cost_sensitivity():
    report = build_robustness_report(_frame(), "trend", windows=(120, 220), transaction_costs=(0.0, 0.001, 0.002))
    summary = build_robustness_summary(report)

    assert {"scenario_count", "annual_return_median", "annual_return_min", "annual_return_max", "max_drawdown_worst", "cost_sensitivity", "stability_label"}.issubset(summary)
    assert summary["scenario_count"] == 6
    assert summary["annual_return_min"] <= summary["annual_return_median"] <= summary["annual_return_max"]
    assert summary["stability_label"] in {"较稳定", "需复核", "无有效场景"}


def test_strategy_comparison_keeps_strategy_and_scenario_dimensions():
    comparison = build_strategy_comparison(
        _frame(),
        strategy_keys=("trend", "mean_reversion", "quality_momentum"),
        windows=(120,),
        transaction_costs=(0.001,),
    )

    assert len(comparison) == 3
    assert set(comparison["strategy_key"]) == {"trend", "mean_reversion", "quality_momentum"}
    assert {"strategy_name", "annual_return", "sharpe", "max_drawdown", "trades", "stability_label"}.issubset(comparison.columns)


def test_report_limitations_are_explicit_and_public_safe():
    limitations = explain_report_limitations(source_kind="synthetic_demo", execution_model="next_day_close")

    assert limitations
    assert any("合成" in item for item in limitations)
    assert any("下一交易日" in item for item in limitations)
    assert all("账户" not in item for item in limitations)


def test_portfolio_robustness_report_covers_compositions_windows_and_costs():
    first = _frame()
    second = _frame().assign(symbol="DEMO2", ts_code="DEMO2")
    second[['open','high','low','close','pre_close']] *= .8
    report = build_portfolio_robustness_report(
        {"DEMO": first, "DEMO2": second},
        strategy_key="trend",
        weight_scenarios=({"DEMO": 0.6, "DEMO2": 0.4}, {"DEMO": 0.4, "DEMO2": 0.6}),
        windows=(120, 220),
        transaction_costs=(0.0, 0.001),
    )
    assert len(report) == 8
    assert set(report["composition_id"]) == {1, 2}
    assert set(report["window_bars"]) == {120, 220}
    assert set(report["transaction_cost"]) == {0.0, 0.001}
    assert {"symbols", "cash_weight", "total_return", "max_drawdown", "trades"}.issubset(report.columns)


def test_walk_forward_has_past_only_selection_and_nonoverlapping_oos():
    from portfolio_app.validation import walk_forward_report
    frame = _frame(260)
    first = walk_forward_report(frame, "trend", train_bars=120, test_bars=40, params={}, transaction_cost=0.001)
    assert len(first) == 3
    assert all(pd.to_datetime(first["训练截止"]) < pd.to_datetime(first["测试开始"]))
    assert first["测试截止"].iloc[0] < first["测试开始"].iloc[1]
    changed = frame.copy()
    changed.loc[220:, ["open", "high", "low", "close"]] *= 2
    second = walk_forward_report(changed, "trend", train_bars=120, test_bars=40, params={}, transaction_cost=0.001)
    pd.testing.assert_series_equal(first.iloc[0], second.iloc[0])
    assert len(walk_forward_report(frame.head(100), "trend", train_bars=120, test_bars=40)) == 0


def test_sensitivity_distinguishes_neighborhood_and_slippage():
    from portfolio_app.validation import sensitivity_report
    report = sensitivity_report(_frame(), "trend", params={}, transaction_cost=0.001, slippage_bps=(0, 10))
    assert report["参数"].nunique() >= 3
    assert set(report["额外滑点bp"]) == {0, 10}
    for _, group in report.groupby("参数"):
        assert group.sort_values("额外滑点bp")["区间收益"].iloc[-1] <= group.sort_values("额外滑点bp")["区间收益"].iloc[0]
    with pytest.raises(ValueError):
        sensitivity_report(_frame(), "trend", slippage_bps=(-1,))


@pytest.mark.parametrize("strategy,params", [("trend", {"fast_window": 60, "slow_window": 100}),
                                           ("mean_reversion", {"lookback_window": 120}),
                                           ("quality_momentum", {"momentum_window": 200})])
def test_sensitivity_respects_strategy_parameter_bounds(strategy, params):
    from portfolio_app.validation import sensitivity_report
    report = sensitivity_report(_frame(), strategy, params=params)
    assert len(report) >= 6
    assert report[["参数", "额外滑点bp"]].duplicated().sum() == 0
