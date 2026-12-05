"""Tests shipped with the standalone package; all inputs are generated in memory."""
from io import BytesIO
import json

import numpy as np
import pandas as pd
import pytest

from public_workbench.chart import build_chart_payload, render_chart_html
from public_workbench.data import generate_demo_frame, read_uploaded_frame, project_market_frame
from public_workbench.factors import FACTORS, factor_observations, run_factor_demo
from public_workbench.strategies import EVENT_FIELDS, run_strategy_demo
from public_workbench.app import validate_public_query
from public_workbench import app as public_app
from portfolio_app.strategies import generate_signal
from portfolio_app.backtest import run_backtest


def test_public_strategy_matches_shared_engine_and_has_costs():
    frame = generate_demo_frame(rows=180)
    for strategy in ("trend", "mean_reversion", "quality_momentum"):
        public = run_strategy_demo(frame, strategy, slippage_bps=2)
        source = frame.copy()
        source["return"] = source["close"].pct_change().fillna(0)
        expected, _ = run_backtest(generate_signal(source, strategy), transaction_cost=.001,
                                  slippage_bps=2, execution_policy="next_day_close")
        assert np.allclose(pd.DataFrame(public["series"])["equity"], expected["equity"])
        assert public["metrics"]["cost_drag_sum"] > 0
        assert all(set(event) <= set(EVENT_FIELDS) for event in public["events"])


def test_labels_do_not_cross_symbols_or_fill_incomplete_tails():
    frame = generate_demo_frame(rows=90, symbols=3)
    observations = factor_observations(frame, "return_20d", 5)
    for symbol, group in observations.groupby("symbol"):
        source = frame.loc[frame.symbol.eq(symbol)].reset_index(drop=True)
        expected = source.close.shift(-5) / source.close - 1
        assert np.allclose(group.forward_label, expected, equal_nan=True)
        assert group.tail(5).forward_label.isna().all()
    assert run_factor_demo(frame.iloc[:90].copy())["ic"] is None
    assert run_factor_demo(frame.iloc[:90].copy())["groups"] == []


def test_ic_is_daily_cross_sectional_with_small_sample_status():
    frame = generate_demo_frame(rows=90, symbols=6)
    result = run_factor_demo(frame)
    observations = factor_observations(frame, "return_20d")
    expected = []
    for _, group in observations.groupby("trade_date"):
        valid = group.dropna()
        if len(valid) >= 3:
            expected.append(valid.factor.rank().corr(valid.forward_label.rank()))
    assert result["ic"] == pytest.approx(np.mean(expected))
    assert len(result["ic_series"]) == 90
    assert len(result["groups"]) == 2


@pytest.mark.parametrize("factor", list(FACTORS))
def test_all_public_factors_run(factor):
    result = run_factor_demo(generate_demo_frame(rows=90, symbols=3), factor)
    assert result["rows"] == 270


def test_upload_projection_drops_private_columns_attrs_and_events():
    frame = generate_demo_frame(rows=90, symbols=3)
    frame["account"] = "PRIVATE_SENTINEL"
    frame["parameters"] = "PRIVATE_SENTINEL"
    frame["target_weights"] = "PRIVATE_SENTINEL"
    frame["reason_evidence"] = [{"secret": "PRIVATE_SENTINEL"}] * len(frame)
    frame.attrs["events"] = [{"reason": "PRIVATE_SENTINEL"}]
    projected = project_market_frame(frame)
    assert set(projected.attrs) == {"public_mode"}
    payloads = [build_chart_payload(frame), run_strategy_demo(frame), run_factor_demo(frame)]
    assert "PRIVATE_SENTINEL" not in json.dumps(payloads, default=str)
    raw = BytesIO(frame.to_csv(index=False).encode())
    raw.name = "upload.csv"
    imported = read_uploaded_frame(raw)
    assert "account" not in imported
    assert imported.attrs["public_mode"] == "user_upload"


@pytest.mark.parametrize("attack", ["path", "data_path", "file", "mode", "local", "qmt", "capability"])
def test_query_cannot_enable_local_capabilities(attack):
    with pytest.raises(ValueError):
        validate_public_query({attack: "enabled"})


@pytest.mark.parametrize("value", ["../private.csv", "https://example.org/market.csv", "file:///private.csv"])
def test_upload_cannot_read_a_path_or_url(value):
    with pytest.raises(ValueError, match="upload"):
        read_uploaded_frame(value)


@pytest.mark.parametrize("mutation", ["inf", "negative", "duplicate", "ohlc", "symbol"])
def test_invalid_uploaded_bars_are_rejected(mutation):
    frame = generate_demo_frame(rows=30)
    if mutation == "inf":
        frame.loc[0, "close"] = np.inf
    elif mutation == "negative":
        frame.loc[0, "vol"] = -1
    elif mutation == "duplicate":
        frame.loc[1, "trade_date"] = frame.loc[0, "trade_date"]
    elif mutation == "ohlc":
        frame.loc[0, "low"] = frame.loc[0, "high"] * 2
    else:
        frame.loc[0, "symbol"] = "</script>"
    with pytest.raises(ValueError):
        project_market_frame(frame)


@pytest.mark.parametrize("period", ["1d", "1w", "1m"])
def test_actual_candles_indicators_offline_assets_and_zoom_bounds(period):
    payload = build_chart_payload(generate_demo_frame(rows=300), period=period)
    assert payload["zoom"]["min_visible_bars"] <= payload["zoom"]["max_visible_bars"] == len(payload["bars"])
    assert payload["indicators"]
    html = render_chart_html(payload)
    assert "LightweightCharts" in html
    assert "data-chart-engine" in html
    assert "<script src=" not in html


def test_missing_quality_fields_are_not_fabricated():
    with pytest.raises(ValueError, match="ROE and PB"):
        run_strategy_demo(generate_demo_frame(rows=90).drop(columns=["roe", "pb"]), "quality_momentum")


def test_public_app_sets_an_explicit_page_icon():
    source = public_app.__file__
    assert source is not None
    assert 'page_icon="📈"' in open(source, encoding="utf-8").read()
