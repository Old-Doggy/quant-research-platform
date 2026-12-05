import math

import numpy as np
import pandas as pd
import pytest

from portfolio_app.result_tearsheet import monthly_returns, return_histogram


def test_monthly_returns_compounds_daily_values():
    curve = [
        {"date": f"2026-{month:02d}-{day:02d}", "daily_return": value}
        for month in (1, 2, 3)
        for day, value in ((2, 0.10), (3, 0.0))
    ]
    result = monthly_returns(curve)
    assert result.loc[2026, 1] == pytest.approx(0.10)
    assert result.loc[2026, 2] == pytest.approx(0.10)
    assert result.loc[2026, 3] == pytest.approx(0.10)


def test_monthly_returns_missing_month_is_nan_and_year_compounds_existing_months():
    curve = [
        {"date": "2026-01-02", "daily_return": 0.10},
        {"date": "2026-02-02", "daily_return": 0.10},
        {"date": "2026-04-02", "daily_return": 0.0},
    ]
    result = monthly_returns(curve)
    assert math.isnan(result.loc[2026, 3])
    assert result.loc[2026, "全年"] == pytest.approx(0.21)


def test_monthly_returns_requires_three_valid_months():
    curve = [
        {"date": "2026-01-02", "daily_return": 0.01},
        {"date": "2026-02-02", "daily_return": 0.02},
    ]
    assert monthly_returns(curve).empty


def test_return_histogram_var5_matches_numpy_percentile():
    returns = np.linspace(-0.05, 0.05, 60)
    result = return_histogram([{"daily_return": value} for value in returns])
    assert result["samples"] == 60
    assert result["var5"] == np.percentile(returns, 5)
    assert len(result["x"]) == 31
    assert int(result["count"].sum()) == 60


def test_return_histogram_reports_59_samples_for_prompt_branch():
    result = return_histogram([{"daily_return": 0.001 * index} for index in range(59)])
    assert result["samples"] == 59
