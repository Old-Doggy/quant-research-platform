"""Plotly figures for archived strategy results."""
import json

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from api.services.chart_theme import apply_theme, empty_annotation_style
from portfolio_app.research_charts import DIRECTION_COLORS, PALETTE


def figure_json(fig, *, profile=None):
    result = json.loads(pio.to_json(apply_theme(fig, profile=profile)))
    json.dumps(result, allow_nan=False)
    return result


def empty_figure(profile=None):
    fig = go.Figure()
    fig.add_annotation(text='暂无数据', x=.5, y=.5, xref='paper', yref='paper', showarrow=False,
                       **empty_annotation_style())
    return figure_json(fig, profile=profile)


def style(fig):
    fig.update_xaxes(showgrid=False, nticks=5, zeroline=True)
    fig.update_yaxes(side='right', nticks=5, zeroline=True)
    return figure_json(fig)


def build_monthly_heatmap(monthly, *, text_format='.1%'):
    if monthly is None or monthly.empty:
        return empty_figure()
    rows = [[None if pd.isna(value) else float(value) for value in row]
            for row in monthly.to_numpy()]
    labels = [str(x) for x in monthly.columns]
    years = [str(x) for x in monthly.index]
    peak = max((abs(value) for row in rows for value in row if value is not None), default=0) or 1
    small = min((abs(value) for row in rows for value in row if value), default=peak)
    center_band = min(.001, small / (4 * peak))
    down, up = DIRECTION_COLORS['down'], DIRECTION_COLORS['up']
    fig = go.Figure(go.Heatmap(
        x=labels, y=years, z=rows, zmin=-peak, zmax=peak, xgap=1, ygap=1,
        colorscale=[[0, down], [.5-center_band, down], [.5, '#FFFFFF'],
                    [.5+center_band, up], [1, up]],
        showscale=False, hovertemplate=f'%{{y}} · %{{x}}<br>%{{z:{text_format}}}<extra></extra>',
    ))
    # Category axes position annotations by their zero-based category coordinates.
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            if value is None:
                continue
            zero = value == 0
            fig.add_annotation(x=column_index, y=row_index,
                               text='○ ' + format(value, text_format) if zero else format(value, text_format),
                               showarrow=False, captureevents=False,
                               font={'size': 11, 'color': '#16233A' if zero else '#000000'},
                               **({'bordercolor': PALETTE[4], 'borderwidth': 1, 'borderpad': 1} if zero else {}))
    fig.update_layout(
        template='plotly_white',
        plot_bgcolor='#FFFFFF',
        paper_bgcolor='#FFFFFF',
        margin={'l': 50, 'r': 12, 't': 20, 'b': 45},
        dragmode=False,
    )
    fig.layout.template.layout.plot_bgcolor = '#FFFFFF'
    fig.update_xaxes(type='category', tickmode='array', tickvals=labels,
                     ticktext=labels, tickfont={'size': 11}, tickangle=0, showgrid=False)
    fig.update_yaxes(type='category', tickmode='array', tickvals=years,
                     ticktext=years, side='left', showgrid=False,
                     categoryorder='array', categoryarray=years)
    fig.update_xaxes(categoryorder='array', categoryarray=labels)
    return figure_json(fig)


def build_return_histogram(histogram):
    if not histogram.get('samples'):
        return empty_figure()
    fig = go.Figure(go.Bar(x=list(histogram['x']), y=list(histogram['count'])))
    var = float(histogram['var5'])
    fig.update_xaxes(tickformat='.1%', title_text='日收益率')
    fig.update_yaxes(title_text='交易日数（日）')
    fig.add_vline(x=var, line_color=PALETTE[4])
    fig.add_annotation(x=var, xref='x', y=1.08, yref='paper', xanchor='right',
                       text=f'VaR 5% · {var:.1%}', showarrow=False)
    return style(fig)


def build_cost_breakdown(metrics):
    values = [(label, metrics.get(key)) for label, key in
              [('佣金', 'transaction_cost_total'), ('滑点', 'slippage_total')]]
    values = [(label, value) for label, value in values if value is not None]
    total = metrics.get('total_cost')
    if not values and total is not None:
        values = [('合计', total)]
        title = '不可分解'
    elif len(values) < 2:
        title = '仅可分解部分'
    else:
        title = '成本拆解'
    if not values:
        return empty_figure()
    fig = go.Figure(go.Bar(x=[v[0] for v in values], y=[v[1] * 100 for v in values]))
    if total is not None and len(values) > 0:
        title += f' · 合计 {total * 100:.2f}%'
    fig.update_layout(title=title)
    fig.update_yaxes(ticksuffix='%')
    return style(fig)
