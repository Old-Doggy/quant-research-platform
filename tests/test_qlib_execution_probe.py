from __future__ import annotations

import pytest

pytest.importorskip("qlib", reason="Stage 20.04 uses an external Qlib environment")

from tools.validate_qlib_execution import run_validation


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    return run_validation(tmp_path_factory.mktemp("stage20_04") / "provider")


def test_native_provider_roundtrips_calendar_instruments_and_all_fields(report):
    assert report["native_provider"]["matches"] is True
    assert report["native_provider"]["rows"] == 42
    assert report["native_provider"]["calendar"][:2] == ["2024-02-08", "2024-02-19"]


def test_next_open_and_next_close_accounts_exclude_pre_entry_gap(report):
    for key in ("next_open", "next_close"):
        assert report[key]["filled_qty"] == 10
        assert report[key]["cash"] == pytest.approx(8800)
        assert report[key]["entry_nav"] == pytest.approx(10000)
        assert report[key]["later_nav"] == pytest.approx(10120)


def test_distinct_open_close_fields_and_executor_holiday_calendar(report):
    assert report["price_selection"]["open"]["price"] == 125
    assert report["price_selection"]["open"]["cash"] == 8750
    assert report["price_selection"]["open"]["nav"] == 10070
    assert report["price_selection"]["close"]["price"] == 132
    assert report["price_selection"]["close"]["cash"] == 8680
    assert report["price_selection"]["close"]["nav"] == 10000
    assert report["executor_calendar"] == ["2024-02-08", "2024-02-19"]


def test_insufficient_cash_and_minimum_cost_are_reconciled(report):
    assert report["insufficient_cash"]["filled_qty"] == 0
    assert report["insufficient_cash"]["cash"] == 10000
    assert report["fees"]["buy_cost"] == pytest.approx(5)
    assert report["fees"]["sell_cost"] == pytest.approx(6)
    assert report["fees"]["cash_after_buy"] == pytest.approx(8795)
    assert report["fees"]["cash_after_sell"] == pytest.approx(9989)
    assert report["cash_clipping"]["filled_qty"] == 83


def test_cumulative_capacity_requires_shared_usage_and_current_is_per_order(report):
    assert report["capacity"]["cum_shared"] == [80, 20]
    assert report["capacity"]["cum_no_shared"] == [80, 80]
    assert report["capacity"]["current_shared"] == [80, 80]
    assert report["capacity"]["lot_100"] == [0, 0]
    assert report["capacity"]["executor_shared"] == [80, 20]
    assert report["capacity"]["executor_next_session"] == 80


def test_directional_blocks_missing_price_and_stale_valuation_are_distinct(report):
    assert report["restrictions"]["limitup_buy"] == 0
    assert report["restrictions"]["limitup_sell"] == 100
    assert report["restrictions"]["limitdown_buy"] == 100
    assert report["restrictions"]["limitdown_sell"] == 0
    assert report["restrictions"]["halted_buy"] == 0
    assert report["restrictions"]["halted_sell"] == 0
    assert report["restrictions"]["missing_buy"] == 0
    assert report["restrictions"]["missing_sell"] == 0
    assert report["restrictions"]["stale_valuation"] == 1000
    assert report["restrictions"]["missing_close_retains_old_valuation"] == 1000
    assert report["restrictions"]["zero_volume_buy"] == 100
    assert report["restrictions"]["zero_volume_with_capacity"] == 0
    assert report["restrictions"]["missing_open_falls_back_to_close"] == 120


def test_cash_settlement_does_not_enforce_t_plus_one_stock_availability(report):
    assert report["settlement"]["same_session_sell_qty"] == 100
    assert report["settlement"]["available_cash_before_commit"] == 0
    assert report["settlement"]["cash_including_delayed"] == 12000
    assert report["settlement"]["available_cash_after_commit"] == 12000


def test_probe_exit_checks_and_manifest_are_not_inferred_from_install_success(report):
    assert all(report["checks"].values())
    assert report["qlib_version"] == "0.9.7"
    assert len(report["source_sha256"]) >= 4


def test_provider_never_overwrites_existing_directory(report):
    from pathlib import Path
    from tools.validate_qlib_execution import build_native_provider

    with pytest.raises(FileExistsError):
        build_native_provider(Path(report["provider_root"]))
