"""Read-only comparison of same-kind archived runs."""

import json
import math
from html import escape

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from api.services.figures import empty_figure, figure_json
from api.services.factor_view import factor_metrics
from api.services.portfolio_view import portfolio_baseline, portfolio_curve
from api.services.run_integrity import archive_restriction
from portfolio_app.research_charts import PALETTE, style_chart
from portfolio_app.research_manifest import compare_run_manifests


METRICS = (
    ('total_return', '区间收益', 'percent'), ('annual_return', '年化收益', 'percent'),
    ('max_drawdown', '最大回撤', 'percent'), ('sharpe', '夏普', 'ratio'),
    ('turnover', '换手（倍）', 'multiple'), ('total_cost', '累计成本', 'percent'),
)
POINT_LIMIT = 2000
PORTFOLIO_METRICS = (
    ('total_return', '区间收益', 'percent'), ('max_drawdown', '最大回撤', 'percent'),
    ('annual_volatility', '年化波动', 'percent'), ('sharpe', '夏普', 'ratio'),
    ('total_cost', '累计成本（元）', 'money'), ('fills', '成交笔数', 'int'),
)


def strategy_title(run):
    result = run['result']
    payload = result.get('result_payload') or {}
    config = payload.get('strategy_config') or {}
    symbol = (run['context'].get('symbols') or [None])[0]
    base = config.get('display_name')
    return result.get('title') or (' · '.join(filter(None, (base, symbol))) if base else run['run_id'])


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _parameters(run):
    result = run['result']
    payload = result.get('result_payload') or {}
    if run['kind'] == 'factor':
        config = (payload or result).get('config') or {}
        return {key: config[key] for key in ('factor_id', 'quantiles', 'label_horizon_sessions',
                'min_assets_per_date', 'max_missing_ratio') if key in config}
    if run['kind'] == 'portfolio':
        config = (portfolio_baseline(result) or {}).get('config') or {}
        selection = (config.get('factor_source') or {}).get('selection') or {}
        recipe = config.get('recipe') or {}
        execution = config.get('execution') or {}
        return {'strategy_key': config.get('strategy_key'),
                **(config.get('params') or {}),
                **{key: selection[key] for key in ('top_k', 'rebalance_frequency') if key in selection},
                **{key: recipe[key] for key in ('cash_weight', 'lot_size') if key in recipe},
                **{key: execution[key] for key in ('policy_id', 'commission_bps', 'slippage_bps') if key in execution}}
    config = payload.get('strategy_config') or {}
    return config.get('parameters') or payload.get('strategy_params') or result.get('strategy_params') or {}


def _comparison_data(run):
    result = run['result']
    payload = result.get('result_payload') or {}
    if run['kind'] == 'factor':
        verdict, rows, *_ = factor_metrics(payload or result)
        return ([(item['key'], item['label'], item['format']) for item in verdict],
                {item['key']: item['value'] for item in verdict},
                {row['trade_date']: _number(row.get('ic')) if row.get('status') == 'ok' else None for row in rows})
    if run['kind'] == 'portfolio':
        baseline = portfolio_baseline(result) or {}
        metrics = {'annual_volatility': (baseline.get('risk') or {}).get('annual_volatility'),
                   **(baseline.get('metrics') or result.get('metrics') or {})}
        rows = portfolio_curve(baseline)
        definitions = PORTFOLIO_METRICS
    else:
        rows = (payload.get('performance') or {}).get('curve') or []
        metrics = result.get('metrics') or {}
        definitions = METRICS
    return definitions, metrics, {row['date']: _number(row.get('nav')) for row in rows if isinstance(row.get('date'), str)}


def _align(runs, labels, series):
    dates = sorted(set().union(*series))
    downsample = len(dates) > POINT_LIMIT
    if downsample:
        last = len(dates) - 1
        dates = [dates[i * last // (POINT_LIMIT - 1)] for i in range(POINT_LIMIT)]
    return [
        {'run_id': run['run_id'], 'label': label, 'downsample': downsample,
         'points': [{'x': date, 'y': values.get(date)} for date in dates]}
        for run, label, values in zip(runs, labels, series, strict=True)
    ]


def _overlay(curves, axis_label):
    visible = [curve for curve in curves if any(point['y'] is not None for point in curve['points'])]
    if not visible:
        return empty_figure()
    factor = axis_label == 'Rank IC'
    chart = (make_subplots(rows=len(visible), cols=1, shared_xaxes=True, shared_yaxes='columns',
                           vertical_spacing=.11)
             if factor else go.Figure())
    for index, curve in enumerate(visible):
        dates = [point['x'] for point in curve['points']]
        values = [point['y'] for point in curve['points']]
        label = f'曲线 {index + 1}'
        chart.add_scatter(
            name=label, x=dates, y=values, mode='lines', connectgaps=False,
            line={'color': PALETTE[index], 'dash': ('solid', 'dash', 'dot', 'dashdot')[index], 'width': 2},
            hovertemplate=f'{label} · {escape(curve["label"])}<br>%{{x|%Y-%m-%d}} · %{{y:.4f}}<extra></extra>',
            **({'row': index + 1, 'col': 1} if factor else {}),
        )
    style_chart(chart, height=max(380, len(visible) * 155) if factor else 380, revision='experiment-comparison')
    chart.update_xaxes(type='date', tickformat='%Y-%m', nticks=4, tickangle=0,
                       tickfont={'size': 11}, ticklabelstandoff=4)
    chart.update_yaxes(title_text=axis_label, side='right', tickformat='.2f', ticklabelstandoff=5)
    if factor:
        values = [abs(point['y']) for curve in visible for point in curve['points'] if point['y'] is not None]
        extent = max(.1, max(values) * 1.04)
        chart.update_yaxes(range=[-extent, extent], nticks=4)
        chart.update_layout(legend={'entrywidthmode': 'fraction', 'entrywidth': .5})
        for index, axis in enumerate(chart.select_yaxes()):
            chart.add_annotation(
                x=0, y=1, xref='paper', yref=f'{axis.plotly_name.replace("axis", "")} domain',
                text=f'曲线 {index + 1}', xanchor='left', yanchor='bottom',
                showarrow=False, font={'size': 11},
            )
    else:
        chart.add_hline(y=1, line={'dash': 'dot', 'color': PALETTE[4], 'width': 1})
    chart.update_layout(meta={'series_labels': [curve['label'] for curve in visible]})
    return figure_json(chart)


def compare_strategies(runs):
    return compare_archives(runs, 'strategy')


def compare_archives(runs, kind):
    verdict = compare_run_manifests([run.get('manifest') for run in runs])
    # The field and reason explain comparability without publishing manifest fingerprints.
    differences = [{key: item[key] for key in ('field', 'reason')} for item in verdict['differences']]
    restrictions = {restriction[0] for run in runs if (restriction := archive_restriction(run))}
    if 'ARCHIVE_BLOCKED' in restrictions:
        differences.append({'field': 'integrity', 'reason': '含冻结运行，结论不可引用或排名'})
    if 'ARCHIVE_STALE' in restrictions:
        differences.append({'field': 'freshness', 'reason': '含已过期运行，无法排名'})
    comparability = {'ranking_allowed': not differences and verdict['ranking_allowed'],
                     'differences': differences}
    labels = [strategy_title(run) if kind == 'strategy' else run['title'] for run in runs]
    parameters = [_parameters(run) for run in runs]
    params_diff = []
    for key in sorted(set().union(*parameters)):
        values = [item.get(key) for item in parameters]
        if any(key in item for item in parameters) and (
            not all(key in item for item in parameters)
            or len({json.dumps(value, sort_keys=True) for value in values}) > 1
        ):
            params_diff.append({'key': key, 'values': values})
    definitions, metrics, series = zip(*(_comparison_data(run) for run in runs), strict=True)
    curves = _align(runs, labels, series)
    return {
        'runs': [{**{key: run[key] for key in ('run_id', 'kind', 'created_at')}, 'title': label}
                 for run, label in zip(runs, labels, strict=True)],
        'comparability': comparability,
        'metrics': [{'key': key, 'label': label, 'format': fmt,
                     'values': [_number(values.get(key)) for values in metrics]}
                    for key, label, fmt in definitions[0]],
        'params_diff': params_diff, 'curves': curves, 'figure': _overlay(curves, 'Rank IC' if kind == 'factor' else '净值'),
    }
