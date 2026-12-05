import copy
import json
import math
from statistics import NormalDist, mean, median, stdev

import plotly.io as pio

from api.services.factor_view import build_factor_view
from web_fixtures import seed_factor_store


def test_demo_factor_view(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    run = seed_factor_store(tmp_path, monkeypatch).get('run-factor-demo')
    result = run['result']
    view = build_factor_view(run, result, run['manifest'], run['artifacts'])

    assert run['context']['source'] == 'factor_config'
    assert run['context']['dataset_id'] == 'seeded-demo'
    assert run['context']['version'] == result['config']['data_version']
    assert run['context']['as_of'] == '2024-02-26'
    assert result.keys() >= {'config', 'preflight', 'overview', 'analysis', 'detail', 'metadata', 'run_manifest'}
    assert result['config']['factor_id'] == 'basic.return_5d'
    assert result['config']['label_horizon_sessions'] == 5
    assert result['config']['quantiles'] == result['config']['min_assets_per_date'] == 2
    assert view['run']['kind'] == 'factor'
    assert '样本不足，仅供流程演示' in view['judgement']
    assert [badge['kind'] for badge in view['badges']] == ['sample', 'label', 'pit']
    assert '未验证' in view['badges'][2]['text']

    metrics = {item['key']: item for item in view['verdict']}
    assert list(metrics) == ['coverage', 'ic_mean', 'icir', 'positive_ratio', 'turnover', 'sample']
    rows = result['analysis']['ic_series']
    valid = [row for row in rows if row['status'] == 'ok' and row['ic'] is not None]
    values = [row['ic'] for row in valid]
    assert metrics['coverage']['value'] == len(values) == result['overview']['valid_ic_sessions']
    assert metrics['ic_mean']['value'] == mean(values)
    assert math.isclose(metrics['icir']['value'], mean(values) / stdev(values))
    assert math.isclose(metrics['icir']['compare']['value'], metrics['icir']['value'] * math.sqrt(len(values)))
    assert metrics['positive_ratio']['value'] == sum(value > 0 for value in values) / len(values)
    assert metrics['sample']['value'] == median(row['valid_n'] for row in valid)
    assert metrics['sample']['compare']['value'] == 4
    assert all(item['guard']['reason'] == '样本不足（4 只标的）' for item in metrics.values())

    primary = view['primary_chart']['figure']
    assert len(primary['data']) == 2
    assert primary['data'][0]['visible'] is True
    assert '20日' in primary['data'][1]['name']
    assert 'range' not in primary['layout']['yaxis']
    assert [item['id'] for item in view['evidence']] == [
        'ic_distribution', 'monthly_ic', 'quantile_returns', 'turnover', 'quantile_bar',
    ]
    histogram, qq, reference = view['evidence'][0]['figure']['data']
    assert histogram['type'] == 'histogram' and histogram['x'] == values
    assert qq['y'] == sorted(values)
    normal = NormalDist()
    assert qq['x'] == [normal.inv_cdf((i + .5) / len(values)) for i in range(len(values))]
    assert reference['x'] == reference['y'] and reference['name'] == '45° 参考线'
    daily = result['analysis']['group_returns']['daily']
    expected = [mean(row['mean_return'] for row in daily if row['factor_quantile'] == group
                     and row['mean_return'] is not None) for group in (1, 2)]
    bars = view['evidence'][-1]['figure']['data'][0]
    assert bars['x'] == ['低组', '高组']
    assert bars['y'] == expected
    assert [group['value'] for group in view['evidence'][-1]['groups']] == expected
    assert all('样本不足' in item['conclusion'] for item in view['evidence'])
    assert len(view['evidence'][2]['figure']['data']) == 2
    assert view['evidence'][1]['figure']['layout']['plot_bgcolor'] == '#FFFFFF'
    assert [row['date'] for row in view['tables']['ic']['rows']] == [row['trade_date'] for row in rows[-25:]][::-1]
    assert view['provenance']['params_hash'] == run['manifest']['hashes']['parameters']
    assert view['provenance']['artifacts']
    json.dumps(view, allow_nan=False)
    for figure in [primary, *(item['figure'] for item in view['evidence'])]:
        pio.from_json(json.dumps(figure))


def test_factor_view_preserves_missing_and_constant_ic(monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    run = dict(run_id='test', kind='factor', status='succeeded', created_at='', duration_ms=None,
               title='测试因子', tags=[], context={})
    empty = build_factor_view(run, {}, None, {})
    assert all(item['value'] is None and item['guard'] for item in empty['verdict'])
    assert empty['tables']['ic']['rows'] == []
    assert any(item['text'] == '样本不足' for item in empty['evidence'][0]['figure']['layout']['annotations'])
    assert '样本不足，仅供流程演示' in empty['judgement']

    result = {'preflight': {'effective_assets': 4}, 'analysis': {'ic_series': [
        {'trade_date': '2024-01-02', 'ic': .1, 'valid_n': 4, 'status': 'ok'},
        {'trade_date': '2024-01-03', 'ic': .1, 'valid_n': 4, 'status': 'ok'},
        {'trade_date': '2024-01-04', 'ic': None, 'valid_n': 2, 'status': 'insufficient'},
    ]}}
    view = build_factor_view(run, result, None, {})
    metrics = {item['key']: item for item in view['verdict']}
    assert metrics['icir']['value'] is None
    assert metrics['icir']['compare']['value'] is None
    assert metrics['icir']['guard']['reason']
    assert view['tables']['ic']['rows'][0]['ic'] is None


def test_factor_pit_badge_reports_declared_timing_check(monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    run = dict(run_id='test', kind='factor', status='succeeded', created_at='', duration_ms=None,
               title='测试因子', tags=[], context={})
    view = build_factor_view(run, {'integrity': {'input': {'status': 'DECLARED_TIMING_CHECKED'}}}, None, {})
    assert view['badges'][2] == {'kind': 'pit', 'level': 'ok', 'text': '声明时点已检查'}


def test_factor_view_adds_ic_decay_evidence_without_changing_h5_metrics(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    run = seed_factor_store(tmp_path, monkeypatch).get('run-factor-demo')
    result = copy.deepcopy(run['result'])
    result['ic_decay'] = {
        'horizons': [1, 5, 10, 20],
        'rows': [
            {'horizon': 1, 'valid_sessions': 10, 'ic_mean': .01, 'ic_std': .1,
             'icir': .1, 'positive_ratio': .6, 't_stat': .316},
            {'horizon': 5, 'valid_sessions': 12, 'ic_mean': .02, 'ic_std': .2,
             'icir': .1, 'positive_ratio': .5, 't_stat': .346},
            {'horizon': 10, 'valid_sessions': 11, 'ic_mean': .03, 'ic_std': .0,
             'icir': None, 'positive_ratio': .7, 't_stat': None},
            {'horizon': 20, 'valid_sessions': 9, 'ic_mean': None, 'ic_std': None,
             'icir': None, 'positive_ratio': None, 't_stat': None},
        ],
        'note': '重叠前瞻标签，t 值仅描述性。',
    }
    view = build_factor_view(run, {'result_payload': result}, run['manifest'], run['artifacts'])
    decay = next(item for item in view['evidence'] if item['id'] == 'ic_decay')
    assert len(view['evidence']) == 6
    assert decay['title'] == 'IC 衰减'
    assert decay['scope'] == '1/5/10/20 日标签'
    trace = decay['figure']['data'][0]
    assert trace['x'] == [1, 5, 10]
    assert trace['y'] == [.01, .02, .03]
    assert '重叠前瞻标签' in decay['conclusion']
    assert '0.010' in decay['conclusion']
    assert view['verdict'] == build_factor_view(
        run, run['result'], run['manifest'], run['artifacts'])['verdict']


def test_factor_view_missing_ic_decay_horizon_does_not_invent_points(monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    run = dict(run_id='test', kind='factor', status='succeeded', created_at='', duration_ms=None,
               title='测试因子', tags=[], context={})
    result = {'ic_decay': {'horizons': [1, 5, 10, 20], 'rows': [
        {'horizon': 1, 'valid_sessions': 3, 'ic_mean': .1},
        {'horizon': 5, 'valid_sessions': 3, 'ic_mean': .2},
    ], 'note': '重叠前瞻标签，t 值仅描述性。'}}
    view = build_factor_view(run, result, None, {})
    decay = next(item for item in view['evidence'] if item['id'] == 'ic_decay')
    assert decay['figure']['data'][0]['x'] == [1, 5]
    assert decay['figure']['data'][0]['y'] == [.1, .2]
    assert '缺少有效 IC：10 日、20 日' in decay['conclusion']


def test_three_factor_quantiles_share_labels(monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    groups = [{'trade_date': '2024-01-02', 'factor_quantile': group,
               'cumulative_return': group / 100, 'mean_return': group / 100}
              for group in (1, 2, 3)]
    result = {'config': {'quantiles': 3}, 'analysis': {
        'group_returns': {'cumulative': groups, 'daily': groups}}}
    run = dict(run_id='test', kind='factor', status='succeeded', created_at='', duration_ms=None,
               title='测试因子', tags=[], context={})
    evidence = {item['id']: item['figure'] for item in build_factor_view(run, result, None, {})['evidence']}
    labels = ['低组', '中组', '高组']
    assert [trace['name'] for trace in evidence['quantile_returns']['data']] == labels
    assert evidence['quantile_bar']['data'][0]['x'] == labels


def test_turnover_kpi_counts_only_observations_in_displayed_window():
    from datetime import date, timedelta
    from api.services.factor_view import factor_metrics

    start = date(2025, 7, 1)
    history = [
        {'trade_date': (start + timedelta(days=index)).isoformat(), 'turnover': value}
        for index, value in enumerate([0.1] * 178 + [0.28] * 20)
    ]
    result = {'analysis': {'turnover': {'rows': history}}}
    verdict, *_ = factor_metrics(result)
    metric = next(item for item in verdict if item['key'] == 'turnover')
    assert metric['n'] == 20
    assert math.isclose(metric['value'], 0.28)

    history[-2]['turnover'] = None
    verdict, *_ = factor_metrics(result)
    metric = next(item for item in verdict if item['key'] == 'turnover')
    assert metric['n'] == 19
    assert metric['value'] is None
