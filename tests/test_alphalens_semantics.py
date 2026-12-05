from __future__ import annotations

import numpy as np

from tools.validate_alphalens_semantics import (
    build_fixture,
    hand_mean_returns_by_quantile,
    hand_rank_correlation,
    hand_forward_return,
    expected_top_quantile_turnover,
    validate_edge_cases,
)


def test_hand_forward_return_uses_compounded_session_prices():
    fixture = build_fixture()
    prices = fixture["prices"]
    assert np.isclose(hand_forward_return(prices, "A", fixture["dates"][0], 1), -0.09)
    expected_2d = (1 - 0.09) * (1 - 0.08) - 1
    assert np.isclose(hand_forward_return(prices, "A", fixture["dates"][0], 2), expected_2d)


def test_hand_rank_ic_and_quantile_means_are_independent_calculations():
    fixture = build_fixture()
    factor = fixture["factor"]
    returns = fixture["forward_returns"]
    assert np.isclose(hand_rank_correlation(factor.loc[fixture["dates"][0]], returns["1D"].loc[fixture["dates"][0]]), 1.0)
    expected = hand_mean_returns_by_quantile(fixture, period="1D")
    assert np.isclose(expected.loc[(fixture["dates"][0], 5)], np.mean([0.07, 0.09]))
    assert np.isclose(expected.loc[(fixture["dates"][1], 5)], np.mean([0.08, 0.12]))


def test_hand_turnover_exposes_overlap_between_consecutive_top_quantiles():
    fixture = build_fixture()
    assert expected_top_quantile_turnover(fixture) == 0.5


def test_edge_case_contracts_for_ties_missing_labels_zero_variance_and_overlap():
    import pytest

    pytest.importorskip("alphalens")
    result = validate_edge_cases()
    assert result["tie_quantiles"] == [1, 1, 2, 2, 3, 3, 4, 4]
    assert result["missing_price_is_silently_zero_filled"]
    assert result["zero_variance_ic_is_nan"]
    assert result["two_day_labels_overlap"]
