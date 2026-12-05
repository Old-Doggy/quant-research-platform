import copy
import json
import math

from api.services.portfolio_view import _waterfall, build_portfolio_view
from web_fixtures import seed_portfolio_store


def test_portfolio_snapshot_and_reconciled_attribution(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    run = seed_portfolio_store(tmp_path, monkeypatch).get('run-portfolio-demo')
    result = run['result']
    baseline = result['baseline']
    assert run['context']['source'] == 'portfolio_inputs'
    assert run['context']['as_of'] == baseline['ledger'][-1]['trade_date'] == '2024-02-26'
    assert len(run['context']['symbols']) == 4
    assert isinstance(baseline['positions'], list) and isinstance(baseline['symbol_contribution'], list)
    json.dumps(result, allow_nan=False)

    view = build_portfolio_view(run, result, run['manifest'], run['artifacts'])
    assert [item['key'] for item in view['verdict']] == [
        'total_return', 'max_drawdown', 'annual_volatility', 'turnover', 'cash_weight', 'concentration']
    account = view['reconciliation']
    assert account['status'] == account['attribution_status'] == 'ok'
    waterfall = view['evidence'][0]['figure']['data'][0]
    assert waterfall['type'] == 'waterfall'
    total_pct = run['result']['metrics']['total_return'] * 100
    assert math.isclose(math.fsum(waterfall['y']), total_pct, abs_tol=1e-6, rel_tol=0)
    assert waterfall['measure'][0] == 'absolute' and waterfall['measure'][-1] == 'total'
    assert waterfall['y'][0] == 0 and waterfall['y'][-1] == 0
    assert view['evidence'][0]['figure']['layout']['yaxis']['ticksuffix'] == '%'
    assert math.isclose(account['cash'] + account['market_value'], account['nav'], abs_tol=1e-6)
    assert math.isclose(account['attribution_delta'], 0, abs_tol=1e-6)
    assert len(view['primary_chart']['figure']['data']) == 2
    assert len(view['evidence']) == 4
    assert len(view['tables']['orders']['rows']) == 25
    assert all(row['trade_date'] == run['context']['as_of'] for row in view['tables']['positions']['rows'])
    assert view['provenance']['manifest_checksum']
    json.dumps(view, allow_nan=False)


def test_portfolio_incomplete_attribution_is_not_a_waterfall(tmp_path, monkeypatch):
    run = seed_portfolio_store(tmp_path, monkeypatch).get('run-portfolio-demo')
    baseline = copy.deepcopy(run['result']['baseline'])
    baseline['ledger'][-1]['cash'] += 10
    baseline['ledger'][-1]['cost'] += 10
    view = build_portfolio_view(run, {'result_payload': baseline}, run['manifest'], run['artifacts'])
    assert view['reconciliation']['status'] == 'mismatch'
    assert view['reconciliation']['delta'] == 10
    waterfall = view['evidence'][0]
    assert waterfall['status'] == 'mismatch'
    assert waterfall['figure']['data'][0]['type'] == 'bar'
    assert '未对账' in waterfall['conclusion']


def test_large_waterfall_keeps_the_top_eight_and_all_remaining_pnl():
    pnl = {f'S{i:02}': (-1) ** i * i for i in range(1, 31)}
    ledger = [{'cost': 2, 'cash_pnl': 3}]
    initial = 1000
    change = math.fsum(pnl.values()) - 2 + 3
    account = {'initial_cash': initial, 'nav': initial + change}
    evidence, _ = _waterfall(pnl, True, ledger, account, change / initial)
    figure = evidence['figure']
    trace = figure['data'][0]
    assert evidence['status'] == 'ok'
    assert trace['type'] == 'waterfall' and trace['base'] == 0
    assert '起始 0%' in evidence['conclusion']
    assert len(trace['x']) == 12
    assert trace['x'] == [*[f'S{i:02}' for i in range(30, 22, -1)], '其他 22 只', '费用', '现金收益', '期末']
    expected = math.fsum(pnl[f'S{i:02}'] for i in range(1, 23)) / initial * 100
    assert math.isclose(trace['y'][8], expected, abs_tol=1e-6, rel_tol=0)
    assert math.isclose(math.fsum(trace['y']), change / initial * 100, abs_tol=1e-6, rel_tol=0)
    assert len(figure['layout']['xaxis']['tickvals']) <= 12
    assert '其他 22 只' in figure['layout']['xaxis']['tickvals']
    assert figure['layout']['xaxis']['tickangle'] == -30
    assert figure['layout']['xaxis']['tickfont']['size'] == 9

    bad, _ = _waterfall(pnl, True, ledger, account, change / initial + .001)
    assert bad['status'] == 'mismatch' and '未对账' in bad['conclusion']
    assert bad['figure']['data'][0]['type'] == 'bar'


def test_portfolio_empty_archive_does_not_invent_metrics(tmp_path, monkeypatch):
    run = seed_portfolio_store(tmp_path, monkeypatch).get('run-portfolio-demo')
    view = build_portfolio_view(run, {'baseline': {}}, run['manifest'], run['artifacts'])
    assert all(metric['value'] is None and metric['guard'] for metric in view['verdict'])
    assert view['reconciliation']['status'] == 'unavailable'
    assert view['reconciliation']['attribution_delta'] is None
    assert view['tables']['positions']['rows'] == []
