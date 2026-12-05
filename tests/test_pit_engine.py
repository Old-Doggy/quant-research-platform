"""Synthetic checks for causal signal prices used by the PIT engine."""

from hashlib import sha256
import json

import pandas as pd
import pytest

from api.services.portfolio_demo import save_portfolio_demo
from api.services.run_store import RunStore
from portfolio_app.pit_adjustment import FactorJump, build_signal_series
from portfolio_app.offline_execution import ExecutionSpec
from portfolio_app.portfolio_accounting import PortfolioAccountingError, assert_pit_nav
from portfolio_app.portfolio_recipe import PortfolioRecipe
from portfolio_app.portfolio_workspace import run_portfolio_workspace


def test_signal_series_applies_visible_jumps_on_their_own_session():
    raw = pd.Series(
        [100., 100., 90., 99., 49.5, 55.], name="close",
        index=pd.date_range("2025-01-06", periods=6, freq="B", name="trade_date"),
    )
    jumps = [
        FactorJump("2025-01-08", .9, 100., "2025-01-07", event_effective_at="2025-01-08"),
        FactorJump("2025-01-10", .5, 99., "2025-01-10"),
    ]

    signal = build_signal_series(raw, jumps)

    pd.testing.assert_series_equal(
        signal, pd.Series([100., 100., 100., 110., 110., 110. * 55. / 49.5],
                          index=raw.index, name=raw.name),
        rtol=0, atol=1e-12,
    )
    prefix = build_signal_series(raw.iloc[:2], jumps)
    pd.testing.assert_series_equal(signal.iloc[:2], prefix, check_exact=True)


def test_signal_series_does_not_backfill_a_jump_visible_after_its_ex_date():
    raw = pd.Series([100., 90., 90.], index=["20250106", "20250107", "20250108"], name="close")
    jump = FactorJump("2025-01-07", .9, 100., "2025-01-08", event_effective_at="2025-01-07")

    pd.testing.assert_series_equal(build_signal_series(raw, [jump]), raw, rtol=0, atol=1e-12)


def test_signal_series_rejects_duplicate_jumps_on_an_observed_session():
    raw = pd.Series([100., 90.], index=pd.to_datetime(["2025-01-06", "2025-01-07"]))
    jump = FactorJump("2025-01-07", .9, 100., "2025-01-07")

    with pytest.raises(ValueError, match="duplicate factor jump"):
        build_signal_series(raw, [jump, jump])


SYMBOL = "300760.SZ"
DATES = ["2025-08-28", "2025-08-29", "2025-09-09"]


def synthetic_run(shares, post_close, cash, ratio, *, ex_date="2025-09-09",
                  policy="next_close", scheduled=True, include_action=True):
    frame = pd.DataFrame(dict(trade_date=DATES, open=[100., 100., post_close],
                              close=[100., 100., post_close], high=[100., 100., post_close],
                              low=[100., 100., post_close]))
    event = dict(ts_code=SYMBOL, ex_date=ex_date, pay_date="2025-09-10",
                 div_proc="实施", cash_div_tax=cash, stk_div=ratio)
    postings = []
    recipe = PortfolioRecipe.from_dict(dict(recipe_id="pit", target_weights={SYMBOL: 1.},
                                            cash_weight=0., lot_size=1))
    spec = ExecutionSpec(policy, "open" if policy == "next_open" else "close", policy, 0, 0, "cn_stock")
    schedule = {d: {SYMBOL: 1.} for d in DATES}
    result = run_portfolio_workspace(
        {SYMBOL: frame}, recipe=recipe, spec=spec, strategy_key="factor_rank",
        initial_cash=shares * 100., target_schedule=schedule, signal_frames={SYMBOL: frame},
        rebalance_sessions={DATES[0]} if scheduled else None,
        corporate_actions={SYMBOL: [event]} if include_action else {},
        corporate_action_log=postings,
    )
    return result, postings


@pytest.mark.parametrize(("shares", "cash", "ratio", "expected_quantity", "expected_cash", "tail"), [
    (100, .1, 0., 100, 10., 0.),
    (100, 0., .35, 135, 0., 0.),
    (100, 3.974, 2., 300, 397.40, 0.),
    (3, 0., .35, 4, 0., .05),
])
def test_action_entitlements_and_raw_nav(shares, cash, ratio, expected_quantity, expected_cash, tail):
    close = (100. - cash) / (1 + ratio)
    result, (entry,) = synthetic_run(shares, close, cash, ratio)

    assert entry["shares_after"] == expected_quantity
    assert entry["fraction_dropped"] == pytest.approx(tail)
    assert entry["cash_credit"] == pytest.approx(expected_cash)
    assert result.accounting.ledger.iloc[-1].nav == pytest.approx(shares * 100. - tail * close, abs=1e-9)
    assert result.accounting.ledger.iloc[-1].cash == pytest.approx(expected_cash)
    assert result.positions.iloc[-1].quantity == expected_quantity
    assert result.accounting.diagnostics["contribution_status"] == "reconciled"
    assert len(result.fills) == 1


def test_cash_posts_before_next_observed_open_even_without_rebalance():
    result, (entry,) = synthetic_run(1400, 98.69, 1.31, 0., ex_date="2025-09-05", policy="next_open")
    assert entry["effective_at"] == "2025-09-05"
    assert entry["posted_at"] == "2025-09-09"
    assert entry["pay_date"] == "2025-09-10"
    assert entry["cash_credit"] == 1834.
    assert result.accounting.ledger.cash.tolist() == [140000., 0., 1834.]


def test_unattributed_factor_jump_does_not_generate_an_action():
    dates = pd.to_datetime(DATES)
    raw = pd.Series([100., 100., 98.69], index=dates)
    jump = FactorJump(DATES[-1], .9869, 100., DATES[-1])
    assert build_signal_series(raw, [jump]).iloc[-1] == pytest.approx(100.)
    result, postings = synthetic_run(100, 98.69, 0., 0., include_action=False)
    assert postings == []
    assert result.accounting.ledger.iloc[-1].cash == 0.
    assert result.positions.iloc[-1].quantity == 100
    assert result.accounting.ledger.iloc[-1].nav == pytest.approx(9869.)


def test_nav_check_rejects_unreconciled_cash_even_on_an_action_day():
    with pytest.raises(PortfolioAccountingError, match="NAV does not reconcile"):
        assert_pit_nav(101., 0., {SYMBOL: 1}, {SYMBOL: 100.}, DATES[-1])


def test_legacy_portfolio_demo_matches_the_normalized_pre_pit_replay(tmp_path):
    """Compare the bundled sample with the normalized pre-change result.json."""
    store = RunStore(tmp_path)
    save_portfolio_demo(store)
    result = json.loads((tmp_path / "run-portfolio-demo" / "result.json").read_bytes())

    def normalize(value, path=()):
        if isinstance(value, dict):
            return {
                key: normalize(item, (*path, key))
                for key, item in value.items()
                if key != "run_manifest"
                and (path, key) != (("baseline", "inputs"), "data_sha256")
                and not (path[-2:-1] == ("sources",) and key == "sha256")
            }
        if isinstance(value, list):
            rows = [normalize(item, (*path, "[]")) for item in value]
            date_keys = ("trade_date", "date", "fill_date", "decision_date")
            if rows and all(isinstance(row, dict) and "symbol" in row
                            and any(key in row for key in date_keys) for row in rows):
                rows.sort(key=lambda row: (next(row[key] for key in date_keys if key in row), row["symbol"]))
            return rows
        return value

    normalized = json.dumps(normalize(result), sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert sha256(normalized).hexdigest() == "dd2ece9030ca8d2fdad45ba162287713f55547ee3c36e21c93fa244a0fcaff22"
