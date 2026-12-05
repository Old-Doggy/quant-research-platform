from pathlib import Path

import pandas as pd
import pytest

from portfolio_app.local_project_curves import load_project_curve, validate_curve

ROOT = Path(__file__).resolve().parents[1]


def test_cost_selection_loads_real_model6_series_and_preserves_first_day():
    base = load_project_curve(ROOT, 'model6', 'cost_x1')
    stress = load_project_curve(ROOT, 'model6', 'cost_x2')
    assert len(base['points']) == len(stress['points']) == 557
    assert base['points'][0]['date'] == '2024-01-03'
    assert base['points'][0]['value'] == pytest.approx(1.002220217)
    assert base['points'][-1]['value'] > stress['points'][-1]['value']
    assert min(r['drawdown'] for r in base['points']) == pytest.approx(-.187617758)


def test_all_existing_numeric_curves_and_runtime_separation():
    for model, layer in [('model1', 'base'), ('model1', 'cost_x2'), ('model3', 'all_oos'),
                         ('model4', 't_minus_1_next_open_cost_x2'), ('model5', 'base_wfo'),
                         ('model5', 'stress_cost_x2'), ('model7', 'latest_local_backtest'),
                         ('model7', 'selection_validation'), ('model2', 'local_native_wfo')]:
        view = load_project_curve(ROOT, model, layer)
        assert view['status'] == 'available' and len(view['points']) > 500
        assert view['source'] and view['sha256']
    assert not load_project_curve(ROOT, 'model7', 'runtime_state')['points']
    assert not load_project_curve(ROOT / 'absent', 'model6', 'cost_x1')['points']


@pytest.mark.parametrize('dates,values', [(['2024-01-01']*2, [1., 1.1]),
    (['2024-01-02', '2024-01-01'], [1., 1.1]),
    (['2024-01-01', '2024-01-02'], [1., float('inf')])])
def test_invalid_curve_is_rejected(dates, values):
    with pytest.raises(ValueError):
        validate_curve(pd.DataFrame({'date': dates, 'nav': values}), 'date', nav='nav')


def test_return_compounding_includes_first_day_loss():
    points = validate_curve(pd.DataFrame({'date': ['2024-01-01', '2024-01-02'],
        'ret': [-.1, .2]}), 'date', returns='ret')
    assert points[0]['value'] == pytest.approx(.9)
    assert points[0]['drawdown'] == pytest.approx(-.1)
    assert points[-1]['value'] == pytest.approx(1.08)


def test_model4_unit_nav_keeps_initial_transaction_cost_even_when_first_return_is_zero():
    curve=load_project_curve(ROOT,'model4','t_minus_1_next_open_cost_x2')
    assert curve['points'][0]['value']==pytest.approx(.993516167537)
    assert curve['points'][-1]['value']**(252/len(curve['points']))-1==pytest.approx(.1353381491)
