from __future__ import annotations

import pandas as pd
from portfolio_app.chart_payload import build_ohlcv_payload
from portfolio_app.chart_bridge import chart_bridge_html
from portfolio_app.market_periods import aggregate_ohlcv
from .data import single_symbol


def build_chart_payload(frame: pd.DataFrame, *, symbol: str | None = None, max_bars: int = 600,
                        period: str = "1d", indicator_config: list[dict] | None = None) -> dict[str, object]:
    if type(max_bars) is not int or not 30 <= max_bars <= 2500:
        raise ValueError("max_bars must be between 30 and 2500")
    data = single_symbol(frame, symbol)
    mode = data.attrs["public_mode"]
    data = aggregate_ohlcv(data, period).tail(max_bars)
    payload = build_ohlcv_payload(data, symbol=str(data["symbol"].iloc[0]), period=period,
                                  indicator_config=indicator_config if indicator_config is not None else [{"key": "MA"}, {"key": "MACD"}],
                                  min_visible_bars=min(30, len(data)), max_visible_bars=len(data))
    payload["mode"] = mode
    return payload


def render_chart_html(payload: dict[str, object], *, height: int = 640) -> str:
    return chart_bridge_html(payload, height=height)
