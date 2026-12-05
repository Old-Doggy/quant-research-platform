from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from portfolio_app.factor_compute import BASIC_FACTOR_SPECS
from portfolio_app.factor_contracts import DisclosureStatus, FactorStatus
from portfolio_app.factor_workspace import (
    FactorWorkspaceError,
    FactorResearchConfig,
    filter_factor_catalog,
    preflight_factor_research,
)


def bars(rows: int = 80, symbols: tuple[str, ...] = ("AAA", "BBB", "CCC")) -> pd.DataFrame:
    dates = pd.bdate_range("2026-01-02", periods=rows)
    output = []
    for symbol_index, symbol in enumerate(symbols):
        close = np.linspace(10.0 + symbol_index, 18.0 + symbol_index, rows)
        output.extend(
            {
                "trade_date": date,
                "symbol": symbol,
                "open": value - 0.1,
                "high": value + 0.4,
                "low": value - 0.4,
                "close": value,
                "vol": 1000.0 + index,
                "amount": value * (1000.0 + index),
            }
            for index, (date, value) in enumerate(zip(dates, close))
        )
    return pd.DataFrame(output)


def test_catalog_filter_separates_public_and_private_and_supports_search() -> None:
    private = BASIC_FACTOR_SPECS[0].__class__(**{
        **BASIC_FACTOR_SPECS[0].to_dict(),
        "factor_id": "design-quality-001",
        "name": "Quality Design",
        "family": "quality",
        "compute_status": FactorStatus.DESIGN_ONLY,
        "disclosure_status": DisclosureStatus.PRIVATE,
    })
    entries = (*BASIC_FACTOR_SPECS, private)

    public = filter_factor_catalog(entries, disclosure_mode="public_demo")
    assert len(public) == 12
    assert all(item.disclosure_status == DisclosureStatus.PUBLIC_DEMO for item in public)

    private_view = filter_factor_catalog(entries, disclosure_mode="private_local", query="quality")
    assert [item.factor_id for item in private_view] == ["design-quality-001"]
    assert filter_factor_catalog(entries, disclosure_mode="public_demo", status=FactorStatus.DESIGN_ONLY) == ()


def test_factor_research_config_round_trips_without_private_fields() -> None:
    config = FactorResearchConfig(
        factor_id="basic.return_20d",
        dataset_id="demo_dataset",
        date_start="2026-01-02",
        date_end="2026-03-31",
        label_horizon_sessions=5,
        quantiles=5,
        min_assets_per_date=3,
        max_missing_ratio=0.25,
        disclosure_mode="public_demo",
    )
    payload = config.to_dict()
    assert FactorResearchConfig.from_dict(json.loads(json.dumps(payload))) == config
    assert "path" not in json.dumps(payload).lower()
    with pytest.raises(FactorWorkspaceError, match="factor_id"):
        FactorResearchConfig.from_dict({**payload, "factor_id": "private.factor"})


def test_preflight_reports_effective_assets_period_missingness_and_blocks_submission() -> None:
    frame = bars()
    frame.loc[0:20, "close"] = np.nan
    config = FactorResearchConfig(
        factor_id="basic.return_20d",
        dataset_id="demo_dataset",
        date_start="2026-01-02",
        date_end="2026-04-24",
        label_horizon_sessions=5,
        quantiles=5,
        min_assets_per_date=3,
        max_missing_ratio=0.05,
        disclosure_mode="public_demo",
    )

    report = preflight_factor_research(frame, config, specs=BASIC_FACTOR_SPECS)

    assert report.submittable is False
    assert report.status == "BLOCKED"
    assert report.effective_assets == 3
    assert report.period["start"] == "2026-01-02"
    assert report.period["end"] == "2026-04-24"
    assert report.missing_ratio > config.max_missing_ratio
    assert any("missing" in item.lower() for item in report.errors)


def test_preflight_passes_real_public_demo_and_rejects_private_or_invalid_range() -> None:
    config = FactorResearchConfig(
        factor_id="basic.return_20d",
        dataset_id="demo_dataset",
        date_start="2026-01-02",
        date_end="2026-04-24",
        label_horizon_sessions=5,
        quantiles=5,
        min_assets_per_date=3,
        max_missing_ratio=0.5,
        disclosure_mode="public_demo",
    )
    report = preflight_factor_research(bars(), config, specs=BASIC_FACTOR_SPECS)
    assert report.submittable is True
    assert report.status == "READY"
    assert report.errors == ()

    with pytest.raises(FactorWorkspaceError, match="date"):
        FactorResearchConfig(**{**config.to_dict(), "date_end": "2025-01-01"})

