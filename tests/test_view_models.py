import copy
import json

import plotly.io as pio

from api.services.figures import build_cost_breakdown, build_monthly_heatmap, figure_json
from web_fixtures import seed_store
from api.services.view_models import build_strategy_view
from portfolio_app.result_tearsheet import monthly_returns


def make_view(run):
    return build_strategy_view(run, run['result'], run['manifest'], run['artifacts'])


def test_demo_strategy_view_contract(tmp_path, monkeypatch):
    run = seed_store(tmp_path, monkeypatch).get('run-full-demo')
    view = make_view(run)
    assert view['schema'] == 'result-view.v1'
    assert [item['key'] for item in view['verdict']] == ['total_return', 'excess_return', 'max_drawdown', 'sharpe', 'win_rate', 'cost_drag']
    assert view['verdict'][0]['value'] == run['result']['metrics']['total_return']
    assert all({'format', 'scope', 'n', 'guard'} <= item.keys() for item in view['verdict'])
    assert all(item['format'] in {'percent', 'ratio', 'int', 'money'} for item in view['verdict'])
    assert '但' in view['judgement']
    assert [item['id'] for item in view['evidence']] == ['monthly', 'distribution', 'sensitivity', 'cost']
    traces = view['primary_chart']['figure']['data']
    assert [trace['name'] for trace in traces[:3]] == ['策略净值', '同标的买入持有', '回撤']
    assert [trace['name'] for trace in traces[3:]] == ['买入成交', '卖出成交']
    trades = run['result']['result_payload']['details']['trades']
    for trace in traces[3:]:
        assert trace['mode'] == 'markers'
        assert trace['x'] == [trades[index]['effective_date'] for index in trace['customdata']]
    assert sorted(index for trace in traces[3:] for index in trace['customdata']) == list(range(24))
    drawdowns = view['side']['drawdowns']
    assert len(drawdowns) == 5
    assert [item['depth'] for item in drawdowns] == sorted(item['depth'] for item in drawdowns)
    assert drawdowns[0]['depth'] == view['verdict'][2]['value']
    assert drawdowns[1]['end'] == '2024-02-26'
    assert not drawdowns[1]['recovered'] and drawdowns[1]['recovery'] is None
    assert len(view['tables']['trades']['rows']) == 24
    assert view['verdict'][0]['scope'] == '2023-01-03 → 2024-02-26'
    assert view['verdict'][2]['compare']['value'] == drawdowns[0]['days'] == 110
    assert [item['days'] for item in drawdowns] == [110, 86, 49, 5, 1]
    assert view['verdict'][2]['compare']['label'] == '最长水下交易日'
    assert view['verdict'][5]['label'] == '成本/|收益|（倍）'
    assert view['verdict'][5]['guard']['reason'] == '区间收益为负，比值为成本/亏损'
    assert view['limitations']
    conclusions = {item['id']: item['conclusion'] for item in view['evidence']}
    assert '5 个为正、5 个为负、4 个持平' in conclusions['monthly']
    assert '成本翻倍后 -3.39%（较基准 -2.35 个百分点）' in conclusions['sensitivity']
    json.dumps(view, allow_nan=False)
    for figure in [view['primary_chart']['figure'], *(item['figure'] for item in view['evidence'])]:
        pio.from_json(json.dumps(figure))


def test_missing_benchmark_and_trades(tmp_path, monkeypatch):
    run = copy.deepcopy(seed_store(tmp_path, monkeypatch).get('run-full-demo'))
    payload = run['result']['result_payload']
    for point in payload['performance']['curve']:
        point.pop('benchmark_nav', None)
    payload['details']['trades'] = []
    verdict = {item['key']: item for item in make_view(run)['verdict']}
    assert verdict['excess_return']['value'] is None
    assert verdict['excess_return']['guard']['reason']
    assert verdict['win_rate']['value'] is None
    assert verdict['win_rate']['guard']['reason'] == '交易事件未提供已实现盈亏'
    assert verdict['win_rate']['compare']['value'] is None


def test_monthly_empty_cells_use_white_background():
    monthly = monthly_returns([
        {'date': '2023-12-29', 'daily_return': 0.02},
        {'date': '2024-01-02', 'daily_return': 0.01},
        {'date': '2024-02-01', 'daily_return': -0.01},
    ])
    figure = build_monthly_heatmap(monthly)

    assert figure['data'][0]['z'][1][2] is None
    assert figure['layout']['plot_bgcolor'] == '#FFFFFF'
    assert figure['layout']['paper_bgcolor'] == '#FFFFFF'
    assert figure['layout']['template']['layout']['plot_bgcolor'] == '#FFFFFF'


def test_cost_breakdown_and_nonfinite_figure():
    import plotly.graph_objects as go
    figure = figure_json(go.Figure(go.Scatter(x=[1, 2], y=[float('nan'), float('inf')])))
    json.dumps(figure, allow_nan=False)
    cost = build_cost_breakdown({'transaction_cost_total': .1, 'slippage_total': .2, 'total_cost': .3})
    assert list(cost['data'][0]['x']) == ['佣金', '滑点']
    total = build_cost_breakdown({'total_cost': .3})
    assert list(total['data'][0]['x']) == ['合计']
    assert '不可分解' in total['layout']['title']['text']


def test_private_provenance(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    run = seed_store(tmp_path, monkeypatch).get('run-full-demo')
    provenance = make_view(run)['provenance']
    assert all(provenance[key] for key in ('params_hash', 'engine_hash', 'data_hash', 'manifest_checksum'))
    assert all(item['sha256'] for item in provenance['artifacts'])


def test_drawdown_periods_require_an_observed_peak_and_recovery():
    from api.services.drawdowns import top_drawdowns

    def curve(values):
        return [{'date': f'2024-01-{index:02d}', 'drawdown': value}
                for index, value in enumerate(values, 1)]

    assert top_drawdowns([]) == []
    assert top_drawdowns(curve([-.03, 0, None, -.02, 0])) == []
    assert top_drawdowns(curve([0, 0, -.1, -.2, -.19, 0, -.3])) == [
        {'start': '2024-01-06', 'trough': '2024-01-07', 'end': '2024-01-07',
         'depth': -.3, 'days': 1, 'recovered': False, 'recovery': None},
        {'start': '2024-01-02', 'trough': '2024-01-04', 'end': '2024-01-06',
         'depth': -.2, 'days': 3, 'recovered': True, 'recovery': 2},
    ]
