"""Validate Alphalens statistics against independent calculations.

This is an external compatibility probe for Stage 20.03. It does not modify
the application or project dependencies; run it with an isolated interpreter
that has ``alphalens-reloaded==0.5.0`` installed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


ASSETS = list("ABCDEFGHIJ")


def build_fixture() -> dict[str, Any]:
    dates = pd.date_range("2024-01-02", periods=4, freq="B")
    day0_returns = np.array([-0.09, -0.07, -0.05, -0.03, -0.01, 0.01, 0.03, 0.05, 0.07, 0.09])
    day1_returns = np.array([-0.08, -0.06, -0.04, -0.02, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12])
    day2_returns = np.array([-0.04, -0.03, -0.02, -0.01, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06])

    prices = pd.DataFrame(100.0, index=dates, columns=ASSETS)
    prices.iloc[1] = prices.iloc[0] * (1 + day0_returns)
    prices.iloc[2] = prices.iloc[1] * (1 + day1_returns)
    prices.iloc[3] = prices.iloc[2] * (1 + day2_returns)

    factor_values = np.array(
        [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 3, 1, 2, 4, 5, 6, 7, 10, 8, 9],
        dtype=float,
    )
    factor_index = pd.MultiIndex.from_product([dates[:2], ASSETS], names=["date", "asset"])
    factor = pd.Series(factor_values, index=factor_index, name="factor")

    forward_rows: list[tuple[pd.Timestamp, str, float, float]] = []
    for date in dates[:2]:
        for asset in ASSETS:
            p0 = prices.loc[date, asset]
            p1 = prices.loc[date + pd.offsets.BDay(1), asset]
            p2 = prices.loc[date + pd.offsets.BDay(2), asset]
            forward_rows.append((date, asset, p1 / p0 - 1, p2 / p0 - 1))
    forward_returns = pd.DataFrame(
        forward_rows, columns=["date", "asset", "1D", "2D"]
    ).set_index(["date", "asset"])
    return {"dates": dates, "prices": prices, "factor": factor, "forward_returns": forward_returns}


def hand_forward_return(prices: pd.DataFrame, asset: str, date: pd.Timestamp, period: int) -> float:
    start = prices.loc[date, asset]
    end = prices.loc[date + pd.offsets.BDay(period), asset]
    return float(end / start - 1)


def _rank(values: pd.Series) -> pd.Series:
    return values.rank(method="average")


def hand_rank_correlation(left: pd.Series, right: pd.Series) -> float:
    left_rank = _rank(left.astype(float))
    right_rank = _rank(right.astype(float))
    left_centered = left_rank - left_rank.mean()
    right_centered = right_rank - right_rank.mean()
    return float((left_centered * right_centered).sum() / np.sqrt((left_centered**2).sum() * (right_centered**2).sum()))


def _quantiles(values: pd.Series, count: int = 5) -> pd.Series:
    return values.rank(method="first").pipe(lambda ranks: np.ceil(ranks * count / len(ranks)).astype(int))


def hand_mean_returns_by_quantile(fixture: dict[str, Any], period: str = "1D") -> pd.Series:
    factor = fixture["factor"]
    forward = fixture["forward_returns"][period]
    rows = []
    for date in fixture["dates"][:2]:
        values = factor.loc[date]
        groups = _quantiles(values)
        for quantile in range(1, 6):
            assets = groups[groups == quantile].index
            rows.append(((date, quantile), float(forward.loc[date, assets].mean())))
    return pd.Series(dict(rows), name=period)


def expected_top_quantile_turnover(fixture: dict[str, Any]) -> float:
    first = set(_quantiles(fixture["factor"].loc[fixture["dates"][0]])[_quantiles(fixture["factor"].loc[fixture["dates"][0]]) == 5].index)
    second = set(_quantiles(fixture["factor"].loc[fixture["dates"][1]])[_quantiles(fixture["factor"].loc[fixture["dates"][1]]) == 5].index)
    return 1.0 - len(first & second) / len(first)


def validate_edge_cases() -> dict[str, Any]:
    from alphalens.performance import factor_information_coefficient
    from alphalens.utils import get_clean_factor, get_clean_factor_and_forward_returns

    dates = pd.date_range("2024-02-05", periods=4, freq="B")
    assets = list("ABCDEFGH")
    idx = pd.MultiIndex.from_product([dates[:2], assets], names=["date", "asset"])
    tied = pd.Series([1, 1, 2, 2, 3, 3, 4, 4] * 2, index=idx, name="factor", dtype=float)
    prices = pd.DataFrame(100.0, index=dates, columns=assets)
    prices.iloc[1] = np.arange(101.0, 109.0)
    prices.iloc[2] = np.arange(102.0, 110.0)
    prices.iloc[3] = np.arange(103.0, 111.0)
    tie_clean = get_clean_factor_and_forward_returns(
        tied, prices, periods=(1,), quantiles=4, filter_zscore=None, max_loss=1.0
    )
    tie_quantiles = tie_clean.xs(dates[0], level="date")["factor_quantile"].astype(int).tolist()

    missing_prices = prices.copy()
    missing_prices.loc[dates[1], "A"] = np.nan
    first_date_factor = tied.loc[dates[0]].copy()
    first_date_factor.index = pd.MultiIndex.from_arrays(
        [[dates[0]] * len(assets), assets], names=["date", "asset"]
    )
    missing_clean = get_clean_factor_and_forward_returns(
        first_date_factor, missing_prices, periods=(1,), quantiles=4,
        filter_zscore=None, max_loss=1.0,
    )

    zero_factor = pd.Series(np.arange(1.0, 9.0), index=pd.MultiIndex.from_product(
        [[dates[0]], assets], names=["date", "asset"]
    ), name="factor")
    zero_forward = pd.DataFrame(
        {"1D": np.full(8, 0.01)}, index=zero_factor.index
    )
    zero_clean = get_clean_factor(zero_factor, zero_forward, quantiles=4, max_loss=1.0)
    zero_ic = factor_information_coefficient(zero_clean)["1D"].iloc[0]

    holding_windows = [(i, i + 2) for i in range(2)]
    overlaps = max(holding_windows[0][0], holding_windows[1][0]) < min(
        holding_windows[0][1], holding_windows[1][1]
    )
    return {
        "tie_input": [1, 1, 2, 2, 3, 3, 4, 4],
        "tie_quantiles": tie_quantiles,
        "tie_rows_preserved": len(tie_clean) == 16,
        "missing_price_output_rows": int(len(missing_clean)),
        "missing_price_label_value": float(missing_clean.loc[(dates[0], "A"), "1D"]),
        "missing_price_is_silently_zero_filled": bool(
            len(missing_clean) == 8 and missing_clean.loc[(dates[0], "A"), "1D"] == 0.0
        ),
        "zero_variance_ic": None if pd.isna(zero_ic) else float(zero_ic),
        "zero_variance_ic_is_nan": bool(pd.isna(zero_ic)),
        "two_day_labels_overlap": bool(overlaps),
        "overlap_handling": "Retain both labels; observations are dependent and no independent-sample significance is inferred.",
    }


def run_validation() -> dict[str, Any]:
    from alphalens.performance import factor_information_coefficient, mean_return_by_quantile, quantile_turnover
    from alphalens.utils import get_clean_factor_and_forward_returns

    fixture = build_fixture()
    factor = fixture["factor"]
    prices = fixture["prices"]
    clean = get_clean_factor_and_forward_returns(
        factor, prices, periods=(1, 2), quantiles=5, filter_zscore=None, max_loss=1.0
    )
    ic = factor_information_coefficient(clean)
    means, _ = mean_return_by_quantile(clean, by_date=True, demeaned=False)
    turnover = quantile_turnover(clean["factor_quantile"], 5)

    expected_ic = [
        hand_rank_correlation(factor.loc[date], fixture["forward_returns"]["1D"].loc[date])
        for date in fixture["dates"][:2]
    ]
    expected_means = hand_mean_returns_by_quantile(fixture, "1D")
    actual_means = means["1D"].sort_index()
    expected_means = expected_means.rename_axis(["date", "factor_quantile"]).reorder_levels(
        ["factor_quantile", "date"]
    ).sort_index()
    actual_turnover = float(turnover.iloc[1])

    missing_factor = factor.copy()
    missing_factor.loc[(fixture["dates"][0], "A")] = np.nan
    missing = get_clean_factor_and_forward_returns(
        missing_factor, prices, periods=(1,), quantiles=5, filter_zscore=None, max_loss=1.0
    )

    constant_factor = pd.Series(1.0, index=factor.index, name="factor")
    constant = get_clean_factor_and_forward_returns(
        constant_factor, prices, periods=(1,), quantiles=5, filter_zscore=None, max_loss=1.0
    )
    edge_cases = validate_edge_cases()

    return {
        "package": "alphalens-reloaded",
        "version": __import__("importlib.metadata", fromlist=["version"]).version("alphalens-reloaded"),
        "fixture": {"assets": len(ASSETS), "factor_dates": 2, "price_dates": 4, "periods": [1, 2]},
        "clean_rows": int(len(clean)),
        "expected_clean_rows": 20,
        "ic_actual": ic["1D"].tolist(),
        "ic_expected": expected_ic,
        "ic_match": bool(np.allclose(ic["1D"].to_numpy(), expected_ic)),
        "quantile_mean_match": bool(np.allclose(actual_means.to_numpy(), expected_means.to_numpy())),
        "top_quantile_turnover_actual": actual_turnover,
        "top_quantile_turnover_expected": expected_top_quantile_turnover(fixture),
        "top_quantile_turnover_match": bool(np.isclose(actual_turnover, expected_top_quantile_turnover(fixture))),
        "missing_input_rows": int(len(missing_factor)),
        "missing_output_rows": int(len(missing)),
        "missing_row_dropped": len(missing) == len(missing_factor) - 1,
        "constant_output_rows": int(len(constant)),
        "constant_factor_not_faked_as_zero_ic": len(constant) == 0,
        "overlapping_2d_labels_preserved": bool(len(clean) == 20 and clean["2D"].notna().all()),
        "edge_cases": edge_cases,
        "notes": [
            "Forward returns are compounded from the factor-date close to the close after N observed business sessions.",
            "The two factor dates intentionally produce overlapping 2D holding windows; both rows remain in the cleaned data.",
            "Missing factor data is dropped; a constant cross-section cannot be quantiled and produces no rows rather than IC=0.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run_validation()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    checks = [
        result["clean_rows"] == result["expected_clean_rows"],
        result["ic_match"], result["quantile_mean_match"], result["top_quantile_turnover_match"],
        result["missing_row_dropped"], result["constant_factor_not_faked_as_zero_ic"],
        result["overlapping_2d_labels_preserved"],
        result["edge_cases"]["tie_rows_preserved"],
        result["edge_cases"]["missing_price_is_silently_zero_filled"],
        result["edge_cases"]["zero_variance_ic_is_nan"],
        result["edge_cases"]["two_day_labels_overlap"],
    ]
    raise SystemExit(0 if all(checks) else 1)


if __name__ == "__main__":
    main()
