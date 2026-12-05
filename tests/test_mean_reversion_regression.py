from statistics import mean, stdev

import pandas as pd
import pytest

from portfolio_app.strategies import generate_signal


@pytest.mark.parametrize("window", [10, 40])
def test_mean_reversion_uses_one_window_for_zscore(window):
    close = [10 + i * 0.15 + 3 * ((i % 7) / 6) for i in range(50)]
    bars = pd.DataFrame({
        "trade_date": pd.bdate_range("2025-01-01", periods=len(close)),
        "close": close,
    })
    bars["return"] = bars["close"].pct_change()

    signal = generate_signal(bars, "mean_reversion", params={"lookback_window": window})

    warmup = max(5, window // 4)
    zscore = signal["zscore20"]
    assert zscore.iloc[:warmup - 1].isna().all()
    assert zscore.iloc[warmup - 1] == pytest.approx(
        (close[warmup - 1] - mean(close[:warmup])) / stdev(close[:warmup]), abs=1e-12
    )
    assert zscore.iloc[-1] == pytest.approx(
        (close[-1] - mean(close[-window:])) / stdev(close[-window:]), abs=1e-12
    )
