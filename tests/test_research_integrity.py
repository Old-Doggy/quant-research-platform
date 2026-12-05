import numpy as np
import pandas as pd
import pytest

from portfolio_app.research_integrity import (
    IntegrityViolation, audit_research_input, audit_labels,
    temporal_split, check_fit_scope, assert_causal_prefix,
)


def bars(n=30):
    return pd.DataFrame(dict(trade_date=pd.date_range('2026-01-01', periods=n),
                             symbol='DEMO', close=np.arange(n) + 10.))


@pytest.mark.parametrize('column', ['feature_available_at', 'group_available_at',
    'adjustment_available_at', 'available_at'])
def test_future_information_is_rejected_with_readable_reason(column):
    frame = bars()
    frame[column] = frame.trade_date + pd.Timedelta(days=1)
    with pytest.raises(IntegrityViolation, match='晚于决策'):
        audit_research_input(frame)


def test_missing_metadata_is_disclosed_and_mixed_clock_is_not_guessed():
    assert audit_research_input(bars())['status'] == 'UNVERIFIED'
    frame = bars()
    frame['feature_available_at'] = frame.trade_date
    assert audit_research_input(frame)['status'] == 'DECLARED_TIMING_CHECKED'
    frame.loc[0, 'feature_available_at'] = pd.NaT
    with pytest.raises(IntegrityViolation, match='缺失'):
        audit_research_input(frame)


def test_tail_labels_cannot_be_filled_and_future_labels_cannot_be_features():
    frame = bars()
    frame['forward_label'] = frame.close.shift(-3) / frame.close - 1
    frame['label_available_at'] = frame.trade_date.shift(-3)
    assert audit_labels(frame, horizon=3)['incomplete_tail'] == 3
    corrupt = frame.copy()
    corrupt['forward_label'] = corrupt.forward_label.fillna(0)
    with pytest.raises(IntegrityViolation, match='尾部'):
        audit_labels(corrupt, horizon=3)
    with pytest.raises(IntegrityViolation, match='未来标签'):
        audit_research_input(frame, feature_fields=['forward_label'])


def test_split_purges_cross_boundary_labels_and_uses_horizon_embargo():
    dates = pd.date_range('2026-01-01', periods=50)
    split = temporal_split(dates, horizon=3, train_fraction=.5, validation_fraction=.2)
    assert split['embargo_sessions'] == 3
    assert max(split['train']) + 3 < min(split['validation'])
    assert max(split['validation']) + 3 < min(split['test'])
    assert split['purged_sessions'] == 6
    assert split['embargoed_sessions'] == 6
    assert check_fit_scope(split, fit_sessions=split['train'], tune_sessions=split['validation'], attempts=4)['attempts'] == 4
    with pytest.raises(IntegrityViolation, match='测试'):
        check_fit_scope(split, fit_sessions=split['train'], tune_sessions=split['test'], attempts=4)
    with pytest.raises(IntegrityViolation, match='训练'):
        check_fit_scope(split, fit_sessions=split['validation'], tune_sessions=[], attempts=1)


def test_prefix_counterexample_catches_future_shift_while_trailing_feature_passes():
    assert_causal_prefix(bars(), lambda f: f.close.rolling(3).mean(), checkpoints=[10, 20])
    with pytest.raises(IntegrityViolation, match='前缀'):
        assert_causal_prefix(bars(), lambda f: f.close.shift(-1), checkpoints=[10, 20])


def test_future_adjustment_and_group_declarations_cannot_be_hidden_in_attrs():
    frame = bars()
    frame.attrs['research_timing'] = {'price_mode': 'back_adjusted_latest'}
    with pytest.raises(IntegrityViolation, match='复权'):
        audit_research_input(frame)
    frame.attrs['research_timing'] = {'group_basis': 'future_label'}
    with pytest.raises(IntegrityViolation, match='分组'):
        audit_research_input(frame)


@pytest.mark.parametrize('entry', ['single', 'weighted_portfolio', 'shared_account'])
def test_quality_momentum_requires_financial_availability_at_research_entry(entry):
    from portfolio_app.offline_execution import ExecutionSpec
    from portfolio_app.portfolio_recipe import PortfolioRecipe
    from portfolio_app.portfolio_workspace import run_portfolio_workspace
    from portfolio_app.research import run_portfolio_research, run_single_stock_research

    frame = bars(35)
    frame['trade_date'] = pd.bdate_range('2025-01-01', periods=len(frame))
    frame = frame.assign(open=frame.close, high=frame.close, low=frame.close, roe=20., pb=2.)
    inputs = dict(strategy_key='quality_momentum', params={'momentum_window': 20})

    def run(data):
        if entry == 'single':
            return run_single_stock_research(data, **inputs).trade_events
        if entry == 'weighted_portfolio':
            return run_portfolio_research({'DEMO': data}, target_weights={'DEMO': 1.}, **inputs).trade_events
        recipe = PortfolioRecipe.from_dict(dict(recipe_id='timing-test', target_weights={'DEMO': 1.},
                                                cash_weight=0., lot_size=100))
        spec = ExecutionSpec('next-close', 'close', 'next_close', 10, 0, 'cn_stock')
        return run_portfolio_workspace({'DEMO': data}, recipe=recipe, spec=spec, **inputs).fills

    future = pd.Timestamp('2026-01-05')
    with pytest.raises(IntegrityViolation, match='缺少可用时点'):
        run(frame)
    with pytest.raises(IntegrityViolation, match='晚于决策'):
        run(frame.assign(ann_date=future, feature_available_at=frame.trade_date))
    with pytest.raises(IntegrityViolation, match='晚于决策'):
        run(frame.assign(roe_available_at=20260105, pb_available_at=frame.trade_date))
    with pytest.raises(IntegrityViolation, match='缺失'):
        run(frame.assign(roe_available_at=pd.NaT, pb_available_at=frame.trade_date))
    with pytest.raises(IntegrityViolation, match='决策时点晚于策略决策日'):
        run(frame.assign(decision_at=future, roe_available_at=future, pb_available_at=future))

    ready = frame.assign(ann_date='20241231', roe_available_at=pd.Timestamp('2024-12-31'),
                         pb_available_at=frame.trade_date)
    trades = [event for event in run(ready) if event.get('event_type', 'FILL') == 'FILL']
    assert trades
    first = trades[0]
    assert first['decision_date'] == '2025-01-29'
    assert (first.get('fill_date') or first['effective_date']) == '2025-01-30'
