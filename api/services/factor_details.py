"""Read-only presentations of archived factor observations."""
from collections import defaultdict
from statistics import NormalDist, mean

import plotly.graph_objects as go

from api.services.figures import figure_json

IC_COLUMNS = [{'key': key, 'label': label} for key, label in (
    ('symbol', '标的'), ('factor', '因子值'), ('forward_label', '前瞻标签'), ('rank', '截面排名'),
)]


def build_ic_qq(ic_values):
    if len(ic_values) < 10:
        return figure_json(go.Figure().add_annotation(text='样本不足', x=.5, y=.5,
                           xref='paper', yref='paper', showarrow=False))
    values = sorted(ic_values)
    normal = NormalDist()
    expected = [normal.inv_cdf((i + .5) / len(values)) for i in range(len(values))]
    # Both axes are in raw quantile units; the diagonal is y=x.
    bounds = [min(expected[0], values[0]), max(expected[-1], values[-1])]
    return figure_json(go.Figure([
        go.Scatter(x=expected, y=values, mode='markers', name='IC QQ',
                   marker={'size': 4}, hovertemplate='理论 %{x:.3f}<br>Rank IC %{y:.3f}<extra></extra>'),
        go.Scatter(x=bounds, y=bounds, mode='lines', name='45° 参考线',
                   line={'dash': 'dot', 'width': 1}, hoverinfo='skip'),
    ]))


def quantile_labels(quantiles):
    if quantiles == 3:
        return {1: '低组', 2: '中组', 3: '高组'}
    return {1: '低组', quantiles: '高组'} if isinstance(quantiles, int) and quantiles > 1 else {}


def group_daily_means(rows, quantiles, number):
    by_group = defaultdict(dict)
    for row in rows:
        group = row.get('factor_quantile')
        date = row.get('trade_date')
        value = number(row.get('mean_return'))
        if (type(group) is int and group > 0 and date and value is not None
                and row.get('horizon') in (None, 'forward')):
            by_group[group][date] = value
    labels = quantile_labels(quantiles)
    return [{'group': group, 'label': labels.get(group, f'第 {group} 组'),
             'value': mean(by_group[group].values()), 'days': len(by_group[group])} for group in sorted(by_group)]


def ic_section(result, day, limit, number):
    payload = result.get('result_payload') or result
    rows = [{'symbol': row['symbol'], 'factor': number(row.get('factor')),
             'forward_label': number(row.get('forward_label')), 'rank': None}
            for row in payload.get('detail') or []
            if row.get('trade_date') == day and isinstance(row.get('symbol'), str)]
    # The archive stores values and labels, so reproduce the descriptive
    # ascending average-tie rank over the same labelled cross-section.
    valid = sorted((row for row in rows if row['factor'] is not None and row['forward_label'] is not None),
                   key=lambda row: row['factor'])
    start = 0
    while start < len(valid):
        end = start + 1
        while end < len(valid) and valid[end]['factor'] == valid[start]['factor']:
            end += 1
        rank = (start + 1 + end) / 2
        for row in valid[start:end]:
            row['rank'] = rank
        start = end
    rows.sort(key=lambda row: (row['rank'] is None, row['rank'] or 0, row['symbol']))
    return {'columns': IC_COLUMNS, 'rows': rows[:limit], 'date': day}
