from dataclasses import replace
import json

import pandas as pd
import pytest

from portfolio_app.data import read_market_file
from portfolio_app.factor_compute import BASIC_FACTOR_SPECS
from portfolio_app.factor_research_job import FactorResearchJobService
from portfolio_app.factor_workspace import FactorResearchConfig
from portfolio_app.research import run_single_stock_research
from portfolio_app.research_integrity import IntegrityViolation
from portfolio_app.research_manifest import valid_manifest, compare_run_manifests
from portfolio_app.validation import locked_validation_report


def source():
    return read_market_file('portfolio_app/sample_data/quant_demo_multi_symbol.csv')


def test_actual_single_stock_run_attaches_manifest_and_rejects_future_input():
    frame = source()
    frame = frame.loc[frame.symbol.eq(frame.symbol.iloc[0])].copy()
    result = run_single_stock_research(frame, strategy_key='trend')
    assert valid_manifest(result.diagnostics['run_manifest'])
    frame['available_at'] = frame.trade_date + pd.Timedelta(days=1)
    with pytest.raises(IntegrityViolation):
        run_single_stock_research(frame, strategy_key='trend')


def test_factor_job_checks_before_cache_and_manifest_covers_label_horizon():
    frame = source()
    config = FactorResearchConfig(factor_id='basic.return_20d', dataset_id='demo',
        date_start=frame.trade_date.min().date().isoformat(),
        date_end=frame.trade_date.max().date().isoformat(), min_assets_per_date=2, quantiles=2,
        max_missing_ratio=.5)
    service = FactorResearchJobService(specs=BASIC_FACTOR_SPECS)
    first = service.submit(frame, config)
    assert first.result is not None, first.error
    assert valid_manifest(first.result['run_manifest'])
    second = service.submit(frame, replace(config, label_horizon_sessions=10))
    assert not compare_run_manifests([first.result['run_manifest'], second.result['run_manifest']])['ranking_allowed']
    poisoned = frame.copy()
    poisoned.attrs['research_timing'] = {'group_basis': 'future_label'}
    assert service.submit(poisoned, config).result is None


def test_factor_date_cutoff_excludes_labels_that_mature_after_research_end():
    frame = source()
    end = sorted(frame.trade_date.unique())[120]
    config = FactorResearchConfig(factor_id='basic.return_20d', dataset_id='demo',
        date_start=frame.trade_date.min().date().isoformat(), date_end=pd.Timestamp(end).date().isoformat(),
        label_horizon_sessions=5, min_assets_per_date=2, quantiles=2, max_missing_ratio=.5)
    service = FactorResearchJobService(specs=BASIC_FACTOR_SPECS)
    job = service.submit(frame, config)
    assert job.result is not None, job.error
    details = pd.DataFrame(job.result['detail'])
    assert pd.to_datetime(details.trade_date).max() < pd.Timestamp(end)
    changed = frame.copy()
    changed.loc[changed.trade_date.gt(end), ['open', 'high', 'low', 'close']] *= 2
    other = service.submit(changed, config)
    assert job.result['detail'] == other.result['detail']


def test_factor_membership_and_turnover_do_not_use_future_label_validity():
    frame = source()
    config = FactorResearchConfig(factor_id='basic.return_1d', dataset_id='demo',
        date_start=frame.trade_date.min().date().isoformat(), date_end=frame.trade_date.max().date().isoformat(),
        min_assets_per_date=2, quantiles=2, max_missing_ratio=.5)
    service = FactorResearchJobService(specs=BASIC_FACTOR_SPECS)
    first = service.submit(frame, config)
    second = service.submit(frame, replace(config, label_horizon_sessions=20))
    assert first.result['analysis']['turnover'] == second.result['analysis']['turnover']


def test_downloaded_files_are_valid_local_contracts():
    # Browser artifact validation is also run explicitly at milestone exit;
    # this unit test verifies the same service-level archive round trip.
    from portfolio_app.factor_research_archive import save_factor_archive, open_factor_archive
    frame = source()
    config = FactorResearchConfig(factor_id='basic.return_1d', dataset_id='demo',
        date_start=frame.trade_date.min().date().isoformat(), date_end=frame.trade_date.max().date().isoformat(),
        min_assets_per_date=2, quantiles=2, max_missing_ratio=.5, disclosure_mode='private_local')
    result = FactorResearchJobService(specs=BASIC_FACTOR_SPECS).submit(frame, config).result
    assert result is not None
    _, _, loaded = open_factor_archive(save_factor_archive(result['config'], result))
    assert valid_manifest(loaded['run_manifest'])


@pytest.mark.parametrize('strategy', ['trend', 'mean_reversion', 'quality_momentum'])
def test_locked_validation_records_attempts_no_fit_and_test_cannot_select(strategy):
    frame = source()
    frame = frame.loc[frame.symbol.eq(frame.symbol.iloc[0])].copy()
    report = locked_validation_report(frame, strategy, horizon=5)
    assert report['method'] == 'fixed_parameter_oos'
    assert report['fit_performed'] is False
    assert report['test_used_for_selection'] is False
    assert report['selected_parameters'] is None
    assert report['attempts'] == len(report['validation_sensitivity']) + len(report['negative_controls']) + len(report['rolling_oos'])
    assert set(report['negative_controls']['control']) == {'all_cash', 'lagged_signal_5'}
    assert report['statistics'] == 'descriptive_only_no_iid_t_test'
    split = report['split']
    changed = frame.copy().reset_index(drop=True)
    changed.loc[min(split['test']):, ['open', 'high', 'low', 'close']] *= 1.8
    other = locked_validation_report(changed, strategy, horizon=5)
    pd.testing.assert_frame_equal(report['validation_sensitivity'], other['validation_sensitivity'])
