from __future__ import annotations

import pandas as pd

from portfolio_app.chart_bridge import chart_bridge_html
from portfolio_app.chart_payload import build_ohlcv_payload
from portfolio_app.stock_view import build_market_detail_context, build_readable_trades


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": pd.date_range("2026-01-01", periods=3, freq="D"),
            "symbol": ["AAA"] * 3,
            "open": [10.0, 10.5, 11.0],
            "high": [10.8, 11.0, 11.5],
            "low": [9.8, 10.0, 10.7],
            "close": [10.5, 10.8, 11.2],
            "vol": [100, 120, 140],
        }
    )


def _events() -> list[dict[str, object]]:
    return [
        {
            "event_id": "signal-1", "event_type": "SIGNAL", "status": "RECORDED",
            "symbol": "AAA", "side": "BUY", "decision_date": "2026-01-02",
            "effective_date": "2026-01-02", "reason_code": "trend_confirmed",
            "reason_text_public": "趋势确认", "evidence": {"close_above_ma": True},
        },
        {
            "event_id": "order-1", "event_type": "ORDER_INTENT", "status": "PLANNED",
            "symbol": "AAA", "side": "BUY", "decision_date": "2026-01-02",
            "effective_date": "2026-01-02", "order_id": "order-1",
            "reason_code": "trend_confirmed", "reason_text_public": "趋势确认",
        },
        {
            "event_id": "fill-1", "event_type": "FILL", "status": "FILLED",
            "symbol": "AAA", "side": "BUY", "decision_date": "2026-01-02",
            "effective_date": "2026-01-02", "fill_date": "2026-01-02",
            "order_id": "order-1", "fill_id": "fill-1", "price": 10.8,
            "quantity": 100, "reason_code": "trend_confirmed",
            "reason_text_public": "趋势确认", "private_path": "D:/private/secret",
        },
        {
            "event_id": "fill-2", "event_type": "FILL", "status": "FILLED",
            "symbol": "AAA", "side": "BUY", "decision_date": "2026-01-02",
            "effective_date": "2026-01-02", "fill_date": "2026-01-02",
            "order_id": "order-2", "fill_id": "fill-2", "price": 10.8,
            "quantity": 50, "reason_code": "trend_confirmed",
            "reason_text_public": "趋势确认",
        },
    ]


def test_payload_exposes_public_event_layers_and_aggregates_same_day_fills():
    payload = build_ohlcv_payload(
        _frame(), symbol="AAA", events=_events(),
        data_context={"source": "本地历史行情", "price_unit": "元/股", "volume_unit": "股", "quality_status": "通过"},
    )

    assert {event["event_id"] for event in payload["events"]} == {"signal-1", "order-1", "fill-1", "fill-2"}
    assert all("private_path" not in event for event in payload["events"])
    grouped = [marker for marker in payload["markers"] if marker["time"] == "2026-01-02"]
    assert len(grouped) == 1
    assert grouped[0]["event_ids"] == ["fill-1", "fill-2"]
    assert payload["data_context"]["is_realtime"] is False
    assert payload["data_context"]["price_unit"] == "元/股"


def test_event_table_and_detail_drawer_contract_use_event_id_and_no_private_path():
    table = build_readable_trades(_events())
    assert "事件ID" in table.columns
    assert set(table["事件ID"]) == {"fill-1", "fill-2"}
    context = build_market_detail_context(
        _frame(), symbol="AAA", source="本地历史行情", price_mode="qfq",
        price_unit="元/股", volume_unit="股",
    )
    assert context["is_realtime"] is False
    assert context["price_mode"] == "qfq"
    assert context["quality_status"] in {"通过", "需复核"}
    html = chart_bridge_html(build_ohlcv_payload(_frame(), symbol="AAA", events=_events(), data_context=context))
    assert 'setAttribute(\'data-event-id\'' in html
    assert 'data-layer' in html
    assert 'subscribeClick' in html
    assert 'id="data-detail-drawer"' in html
    assert "private_path" not in html
