import pandas as pd
import pytest

from portfolio_app.backtest import compare_symbol_backtests, extract_trade_events, run_backtest, run_equal_weight_portfolio
from portfolio_app.data import (
    build_data_quality_report,
    build_market_summary,
    build_symbol_return_summary,
    normalise_market_frame,
)
from portfolio_app.evidence import (
    build_model_comparison_rows,
    build_research_artifact_manifest,
    load_all_model_evidence,
    load_model7_evidence,
)
from portfolio_app.projects import RESEARCH_PROJECTS, get_evidence_layers, get_project, get_project_detail
from portfolio_app.strategies import generate_signal
from tests.research_fixture import research_fixture_root


def sample_frame(rows: int = 100) -> pd.DataFrame:
    dates = pd.date_range("2022-01-01", periods=rows, freq="B")
    close = pd.Series(range(10, 10 + rows), dtype=float)
    return pd.DataFrame(
        {
            "date": dates.strftime("%Y%m%d"),
            "open": close,
            "high": close + 1,
            "low": close - 1,
            "close": close,
            "volume": 1000,
            "roe": 12,
            "pb": 2,
        }
    )


def test_normalise_market_frame_accepts_common_aliases():
    frame = normalise_market_frame(sample_frame())
    assert list(frame["trade_date"].dt.strftime("%Y-%m-%d").head(1)) == ["2022-01-03"]
    assert frame["pre_close"].iloc[1] == frame["close"].iloc[0]
    assert "return" in frame.columns
    assert "vol" in frame.columns
    assert frame["vol"].iloc[0] == 1000


def test_normalise_market_frame_preserves_multiple_symbols():
    first = sample_frame(4)
    second = first.copy()
    first["symbol"] = "000001.SZ"
    second["symbol"] = "000002.SZ"
    combined = pd.concat([first, second], ignore_index=True)
    frame = normalise_market_frame(combined)
    assert frame["symbol"].nunique() == 2
    assert len(frame) == 8
    first_returns = frame.groupby("symbol")["return"].nth(0)
    assert first_returns.isna().all()
    assert frame.groupby("symbol")["return"].apply(lambda values: values.iloc[1] > 0).all()


def test_normalise_market_frame_reports_missing_price_columns():
    with pytest.raises(ValueError, match="required columns"):
        normalise_market_frame(pd.DataFrame({"date": ["20220101"], "close": [1]}))


def test_data_quality_report_identifies_price_and_order_issues():
    frame = normalise_market_frame(sample_frame(6))
    frame.loc[2, "high"] = frame.loc[2, "close"] - 1
    frame.loc[3, ["open", "high", "low"]] = 0
    frame.loc[3, "close"] = 0
    frame.loc[4, "trade_date"] = frame.loc[3, "trade_date"]

    report = build_data_quality_report(frame)

    assert report["rows"] == 6
    assert report["invalid_ohlc_rows"] == 1
    assert report["non_positive_close_rows"] == 1
    assert report["non_monotonic_rows"] >= 1
    assert report["status"] == "需复核"


def test_market_summary_and_symbol_returns_are_analysis_ready():
    frame = normalise_market_frame(sample_frame(80))
    summary = build_market_summary(frame)
    returns = build_symbol_return_summary(frame)

    assert summary["rows"] == 80
    assert summary["symbols"] == 1
    assert summary["start"] == "2022-01-03"
    assert summary["end"] == "2022-04-22"
    assert {"symbol", "total_return", "annualized_return", "annualized_volatility", "max_drawdown"}.issubset(returns.columns)
    assert returns.iloc[0]["symbol"] == ""
    assert returns.iloc[0]["total_return"] > 0


def test_trend_signal_and_backtest_produce_metrics():
    frame = normalise_market_frame(sample_frame())
    signalled = generate_signal(frame, "trend")
    result, metrics = run_backtest(signalled)
    assert {"ma20", "ma60", "signal", "equity"}.issubset(result.columns)
    assert metrics["observations"] == len(frame)
    assert metrics["trades"] >= 1


def test_research_projects_have_portfolio_evidence():
    assert len(RESEARCH_PROJECTS) >= 5
    for project in RESEARCH_PROJECTS:
        assert project.summary
        assert project.methods
        assert project.portfolio_text
    assert get_project("model7").category == "组合构建与执行"


def test_research_project_details_are_grounded_and_complete():
    assert set(get_project_detail(project.key).key for project in RESEARCH_PROJECTS) == {project.key for project in RESEARCH_PROJECTS}
    for project in RESEARCH_PROJECTS:
        detail = get_project_detail(project.key)
        assert detail.research_question
        assert detail.work_completed
        assert detail.validation
        assert detail.limitations
        assert detail.source_files
    assert any("model1_formal_cost_stress" in item for item in get_project_detail("model1").source_files)
    assert any("research gate" in item for item in get_project_detail("model6").validation)


def test_research_projects_expose_explicit_evidence_layers():
    for project in RESEARCH_PROJECTS:
        layers = get_evidence_layers(project.key)
        assert layers
        assert all(layer.key and layer.label and layer.purpose and layer.source for layer in layers)
    assert [layer.key for layer in get_evidence_layers("model7")] == [
        "selection_validation",
        "latest_local_backtest",
        "runtime_state",
    ]


def test_model7_evidence_loader_reads_published_artifacts(research_fixture_root):
    evidence = load_model7_evidence(research_fixture_root)
    assert evidence["available"] is True
    assert evidence["candidate_id"]
    assert evidence["selection_validation"]["annual"] > 0
    assert evidence["periods"]["full"]["days"] > 0


def test_all_model_evidence_has_explicit_status_and_metrics(research_fixture_root):
    evidence = load_all_model_evidence(research_fixture_root)
    assert set(evidence) == {"model1", "model2", "model3", "model4", "model5", "model6"}
    assert evidence["model1"]["status"] == "validated"
    assert evidence["model2"]["status"] == "review_required"
    assert evidence["model3"]["headline"]["annual_return"] > 0
    assert evidence["model4"]["secondary"]["trade_count"] > 0
    assert evidence["model5"]["headline"]["sharpe"] > 1
    assert evidence["model6"]["status"] == "review_required"


def test_model_comparison_rows_include_models_one_to_seven_and_preserve_status(research_fixture_root):
    rows = build_model_comparison_rows(research_fixture_root)
    assert [row["key"] for row in rows] == [f"model{number}" for number in range(1, 8)]
    assert rows[1]["status"] == "review_required"
    assert rows[5]["status"] == "review_required"
    assert rows[2]["asset_scope"] == "ETF / 跨资产"
    assert rows[6]["annual_return"] > 0
    assert all(row["period"] for row in rows)


def test_research_artifact_manifest_exposes_real_downloadable_evidence(research_fixture_root):
    manifest = build_research_artifact_manifest(research_fixture_root)

    assert [item["key"] for item in manifest] == [f"model{number}" for number in range(1, 8)]
    for item in manifest:
        available = [artifact for artifact in item["artifacts"] if artifact["available"]]
        assert available, item["key"]
        assert all(artifact["path"] for artifact in available)
        assert all(artifact["size"] > 0 for artifact in available)
    assert any(artifact["path"].endswith("model1_cost_stress.csv") for artifact in manifest[0]["artifacts"])
    assert any(artifact["path"].endswith("MODEL7_LOCAL_BACKTEST_REPORT.md") for artifact in manifest[-1]["artifacts"])


def test_equal_weight_portfolio_aligns_symbols_and_returns_metrics():
    first = normalise_market_frame(sample_frame(80))
    second = normalise_market_frame(sample_frame(80).assign(close=lambda data: data["close"] * 0.8))
    portfolio, metrics = run_equal_weight_portfolio(
        {"AAA": first, "BBB": second},
        strategy_key="trend",
    )
    assert len(portfolio) == 80
    assert {
        "trade_date",
        "daily_return",
        "equity",
        "benchmark_equity",
        "active_symbols",
        "gross_exposure",
        "net_exposure",
        "cash_weight",
        "drawdown",
    }.issubset(portfolio.columns)
    assert metrics["symbols"] == 2
    assert metrics["event_count"] > 0
    assert portfolio.attrs["trade_events"]
    assert {event["portfolio_leg"] for event in portfolio.attrs["trade_events"]} == {"AAA", "BBB"}
    assert len({event["event_id"] for event in portfolio.attrs["trade_events"]}) == len(portfolio.attrs["trade_events"])
    assert len({event["fill_id"] for event in portfolio.attrs["trade_events"] if event["fill_id"]}) == len(
        [event for event in portfolio.attrs["trade_events"] if event["fill_id"]]
    )

    leg_contributions = portfolio.attrs["leg_contributions"]
    assert {"trade_date", "AAA", "BBB"}.issubset(leg_contributions.columns)
    contribution_total = leg_contributions.set_index("trade_date").sum(axis=1)
    portfolio_returns = portfolio.set_index("trade_date")["daily_return"]
    assert contribution_total.index.equals(portfolio_returns.index)
    assert contribution_total.equals(portfolio_returns)
    assert portfolio["cash_weight"].between(0, 1).all()
    assert portfolio["gross_exposure"].between(0, 1).all()
    assert portfolio["net_exposure"].equals(portfolio["gross_exposure"])
    assert portfolio["drawdown"].equals(portfolio["equity"] / portfolio["equity"].cummax() - 1)


def test_portfolio_trade_events_keep_leg_and_public_fill_fields():
    frames = {
        "AAA": normalise_market_frame(sample_frame(80)),
        "BBB": normalise_market_frame(sample_frame(80).assign(close=lambda data: data["close"] * 0.8)),
    }
    portfolio, _ = run_equal_weight_portfolio(frames, strategy_key="trend")
    fills = [event for event in portfolio.attrs["trade_events"] if event["event_type"] == "FILL"]

    assert fills
    assert all(event["portfolio_leg"] in {"AAA", "BBB"} for event in fills)
    assert all(event["status"] == "FILLED" for event in fills)
    assert all(event["decision_date"] <= event["effective_date"] for event in fills)


def test_symbol_comparison_returns_one_row_per_symbol():
    frames = {
        "AAA": normalise_market_frame(sample_frame(80)),
        "BBB": normalise_market_frame(sample_frame(80).assign(close=lambda data: data["close"] * 0.8)),
    }
    comparison = compare_symbol_backtests(frames, "trend")
    assert set(comparison["symbol"]) == {"AAA", "BBB"}
    assert comparison["annual_return"].notna().all()


def test_packaged_demo_csv_is_analysis_ready():
    demo_path = "portfolio_app/sample_data/quant_demo_daily.csv"
    frame = normalise_market_frame(pd.read_csv(demo_path), source_name=demo_path)
    quality = build_data_quality_report(frame)
    result, metrics = run_backtest(generate_signal(frame, "trend"))

    assert len(frame) >= 50
    assert quality["status"] == "通过"
    assert metrics["observations"] == len(frame)
    assert result["equity"].iloc[-1] > 0


def test_single_stock_backtest_emits_linked_order_and_fill_events():
    frame = normalise_market_frame(sample_frame(120))
    signalled = generate_signal(frame, "trend")
    result, metrics = run_backtest(signalled)
    events = extract_trade_events(result)

    assert metrics["event_count"] == len(events)
    assert {event["event_type"] for event in events} == {"SIGNAL", "ORDER_INTENT", "FILL"}
    assert len(events) % 3 == 0
    assert len({event["event_id"] for event in events}) == len(events)
    assert all(event["order_id"] for event in events)
    assert all(event["reason_code"] for event in events)
    assert all(event["decision_date"] <= event["effective_date"] for event in events)
    fills = [event for event in events if event["event_type"] == "FILL"]
    assert all(event["fill_date"] == event["effective_date"] for event in fills)


def test_public_synthetic_demo_pack_supports_single_and_multi_symbol_analysis():
    single = normalise_market_frame(pd.read_csv("portfolio_app/sample_data/quant_demo_single_symbol.csv"))
    multi = normalise_market_frame(pd.read_csv("portfolio_app/sample_data/quant_demo_multi_symbol.csv"))

    assert len(single) == 300
    assert single["symbol"].nunique() == 1
    assert build_data_quality_report(single)["status"] == "通过"
    assert multi["symbol"].nunique() == 4
    assert multi["trade_date"].nunique() < len(multi)
    assert build_data_quality_report(multi)["status"] == "通过"
    frames = {symbol: group for symbol, group in multi.groupby("symbol")}
    # The fixture deliberately has missing sessions; never infer cash/zero
    # returns. Select a shared calendar explicitly and recompute returns.
    with pytest.raises(ValueError, match="calendar"):
        run_equal_weight_portfolio(frames, strategy_key="trend")
    common = set.intersection(*(set(group.trade_date) for group in frames.values()))
    frames = {symbol: group.loc[group.trade_date.isin(common)].assign(
        **{"return": group.loc[group.trade_date.isin(common), "close"].pct_change()})
        for symbol, group in frames.items()}
    portfolio, metrics = run_equal_weight_portfolio(frames, strategy_key="trend")
    assert metrics["symbols"] == 4
    assert portfolio["trade_date"].nunique() > 250
