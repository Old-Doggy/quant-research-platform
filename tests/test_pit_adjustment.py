from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from portfolio_app.pit_adjustment import adjust_asof, classify_jumps, event_factors


def test_every_raw_jump_reconstructs_qfq_with_its_own_last_session():
    raw = pd.DataFrame(
        {"close": [10., 11., 12., 11., 16.], "adj_factor": [2., 2., 2.0001, 2.0001, 3.]},
        index=pd.date_range("2025-01-06", periods=5, name="trade_date"),
    )
    jumps = event_factors(raw, [])

    assert [jump.day for jump in jumps] == ["2025-01-08", "2025-01-10"]
    assert [row.category for row in classify_jumps(jumps)] == ["unattributed", "unattributed"]
    assert jumps[0].signal_visible_at == "2025-01-08"
    assert jumps[0].event_effective_at is None
    assert jumps[0].proof_available_at is None
    latest = adjust_asof(raw["close"], jumps, "2025-01-10")
    np.testing.assert_allclose(latest, raw["close"] * raw["adj_factor"] / 3., rtol=1e-12, atol=0)
    before_jump = adjust_asof(raw["close"], jumps, "2025-01-07")
    pd.testing.assert_series_equal(before_jump, raw["close"].iloc[:2], check_exact=True)


@pytest.mark.parametrize(
    ("symbol", "day", "close", "before", "after", "stk_div", "cash_div_tax", "implied", "category"),
    [
        ("002371.SZ", "2025-07-03", 437.12, 4.7717, 6.4574, .35, 1.06, 1.056347384396, "explained"),
        ("002594.SZ", "2025-07-29", 337., 1.0376, 3.1499, 2., 3.974, 3.969237118639, "explained"),
        ("300750.SZ", "2026-04-22", 447.6, 1.9194, 1.9495, 0., 6.957, 6.910879712747, "explained_rounding"),
        ("002594.SZ", "2025-07-29", 337., 1.0376, 3.1499, 2., 3., 3.969237118639, "unexplained"),
        ("002594.SZ", "2025-07-29", 337., 1., 2., 1., .02, 0., "explained"),
        ("002594.SZ", "2025-07-29", 337., 1., 2., 1., .10, 0., "explained_rounding"),
    ],
)
def test_classification_checks_cash_after_removing_the_share_distribution(
    symbol, day, close, before, after, stk_div, cash_div_tax, implied, category,
):
    raw = pd.DataFrame(
        {"close": [close, close * before / after], "adj_factor": [before, after]},
        index=pd.date_range(end=day, periods=2),
    )
    events = [{"ts_code": symbol, "div_proc": "实施", "ex_date": day, "ann_date": "2025-01-20",
               "stk_div": stk_div, "cash_div_tax": cash_div_tax}]
    jumps = event_factors(raw, events)
    row, = classify_jumps(jumps)

    assert row.category == category
    assert row.implied_cash == pytest.approx(implied, abs=1e-12)
    assert row.cash_error == pytest.approx(abs(implied - cash_div_tax), abs=1e-12)
    assert jumps[0].k == before / after


@pytest.fixture
def midea():
    # Ledger dates and factor levels for 000333.SZ. Closes are a compact test fixture.
    raw = pd.DataFrame(
        {"close": [74., 75., 76., 78.42, 78.], "adj_factor": [5.6054] * 4 + [5.6406]},
        index=pd.to_datetime(["2025-09-24", "2025-09-25", "2025-09-26", "2025-11-17", "2025-11-18"]),
    )
    event = {"ts_code": "000333.SZ", "div_proc": "实施", "ex_date": "2025-11-18",
             "ann_date": "2025-09-25", "factor_first_seen": "2025-11-18", "available_at": "2025-11-19",
             "stk_div": 0., "cash_div_tax": .5}
    return raw, event


def test_visible_future_ex_date_scales_the_prefix_without_changing_returns(midea):
    raw, event = midea
    jumps = event_factors(raw, [event])
    cutoff = "2025-09-26"
    unadjusted = adjust_asof(raw["close"], [], cutoff)
    adjusted = adjust_asof(raw["close"], jumps, cutoff)

    assert adjusted.index[-1] == pd.Timestamp(cutoff)
    np.testing.assert_allclose(adjusted / unadjusted, 5.6054 / 5.6406, rtol=0, atol=1e-12)
    np.testing.assert_allclose(adjusted.pct_change().dropna(), unadjusted.pct_change().dropna(),
                               rtol=0, atol=1e-12)


def test_shifting_the_visibility_after_asof_equals_removing_the_event(midea):
    raw, event = midea
    jump, = event_factors(raw, [event])
    adjusted = adjust_asof(raw["close"], [replace(jump, signal_visible_at="2025-09-27")], "2025-09-26")

    pd.testing.assert_series_equal(adjusted, adjust_asof(raw["close"], [], "2025-09-26"), check_exact=True)


def test_signal_starts_on_announcement_and_ex_date_is_the_adjustment_boundary(midea):
    raw, event = midea
    jump, = event_factors(raw, [event])
    assert (jump.signal_visible_at, jump.event_effective_at, jump.proof_available_at) == (
        "2025-09-25", "2025-11-18", "2025-11-19",
    )
    for day, scale in (("2025-09-24", 1.), ("2025-09-25", jump.k), ("2025-09-26", jump.k)):
        adjusted = adjust_asof(raw["close"], [jump], day)
        np.testing.assert_allclose(adjusted, raw.loc[:day, "close"] * scale, rtol=0, atol=1e-12)

    on_ex = adjust_asof(raw["close"], [jump], "2025-11-18")
    assert on_ex.iloc[-1] == raw["close"].iloc[-1]
    np.testing.assert_allclose(on_ex.iloc[:-1], raw["close"].iloc[:-1] * jump.k, rtol=0, atol=1e-12)


def test_missing_announcement_uses_first_seen_and_records_approximation(midea):
    raw, event = midea
    jump, = event_factors(raw, [event | {"ann_date": None}])

    assert jump.signal_visible_at == "2025-11-18"
    assert jump.approximation == "factor_first_seen"
    before = adjust_asof(raw["close"], [jump], "2025-11-17")
    pd.testing.assert_series_equal(before, raw.loc[:"2025-11-17", "close"], check_exact=True)
