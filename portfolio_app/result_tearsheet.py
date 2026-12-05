"""Display-only summaries for archived daily strategy returns."""
from __future__ import annotations

import numpy as np
import pandas as pd


MONTH_COLUMNS = [*range(1, 13), "全年"]


def monthly_returns(curve) -> pd.DataFrame:
    """Compound archived daily returns by calendar month and year."""
    frame = pd.DataFrame(curve if curve is not None else [])
    result = pd.DataFrame(columns=MONTH_COLUMNS, dtype=float)
    if frame.empty or not {"date", "daily_return"}.issubset(frame.columns):
        return result
    dates = pd.to_datetime(frame["date"], errors="coerce")
    returns = pd.to_numeric(frame["daily_return"], errors="coerce")
    valid = pd.DataFrame({"year": dates.dt.year, "month": dates.dt.month, "daily_return": returns})
    valid = valid.dropna(subset=["year", "month", "daily_return"])
    if valid.empty:
        return result
    valid["year"] = valid["year"].astype(int)
    valid["month"] = valid["month"].astype(int)
    monthly = (valid.groupby(["year", "month"])["daily_return"]
               .apply(lambda values: (1.0 + values).prod() - 1.0))
    if len(monthly) < 3:
        return result
    for (year, month), value in monthly.items():
        if year not in result.index:
            result.loc[year] = np.nan
        result.loc[year, month] = value
    yearly = monthly.groupby(level="year").apply(lambda values: (1.0 + values).prod() - 1.0)
    for year, value in yearly.items():
        result.loc[year, "全年"] = value
    result.index.name = "年"
    return result.sort_index()


def return_histogram(curve, bins: int = 31) -> dict:
    """Summarize the archived daily-return distribution without deriving returns."""
    frame = pd.DataFrame(curve if curve is not None else [])
    if "daily_return" not in frame:
        values = np.array([], dtype=float)
    else:
        values = pd.to_numeric(frame["daily_return"], errors="coerce").to_numpy(dtype=float)
        values = values[np.isfinite(values)]
    samples = len(values)
    if not samples:
        centers = np.array([], dtype=float)
        counts = np.array([], dtype=int)
        var5 = np.nan
    else:
        counts, edges = np.histogram(values, bins=bins, range=(float(values.min()), float(values.max())))
        centers = (edges[:-1] + edges[1:]) / 2.0
        var5 = float(np.percentile(values, 5))
    return {"x": centers, "count": counts, "var5": var5, "samples": samples}
