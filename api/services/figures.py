"""Plotly figures for archived strategy results."""
import json

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

from api.services.chart_theme import SURFACE, TEXT, ZERO, apply_theme, direction_tone, empty_annotation_style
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


def annotate_drawdown(fig, start, trough, end, depth):
    fig.add_shape(type='rect', x0=start, x1=end, xref='x', y0=0, y1=1,
                  yref='y2 domain', fillcolor='rgba(82,108,147,.12)',
                  line_width=1, line_color=PALETTE[4], layer='below')
    # Leave the dates on the time axis and the trough visible above the caption.
    fig.add_annotation(x=0, xref='paper', y=0, yref='paper', xanchor='left',
                       yanchor='top', yshift=-21, borderpad=0,
                       text=f'最大回撤 <b>{depth:.1%}</b> · 谷底 {trough}',
                       showarrow=False, font={'size': 11})


def add_bar_value_column(fig, categories, labels):
    """Reserve room for values outside a horizontal chart's plotting area."""
    column_width = max((len(label) for label in labels), default=0) * 8 + 20
    fig.update_layout(margin={'r': column_width})
    for category, label in zip(categories, labels):
        fig.add_annotation(x=1, xref='paper', y=category, yref='y', xanchor='right',
                           xshift=column_width - 9, text=label, showarrow=False, font={'size': 12})


def build_monthly_heatmap(monthly, *, text_format='.1%'):
    if monthly is None or monthly.empty:
        return empty_figure()
    rows = [[None if pd.isna(value) else float(value) for value in row]
            for row in monthly.to_numpy()]
    labels = [str(x) for x in monthly.columns]
    years = [str(x) for x in monthly.index]
    peak = max((abs(value) for row in rows for label, value in zip(labels, row)
                if label != '全年' and value is not None), default=0) or 1
    down, up = DIRECTION_COLORS['down'], DIRECTION_COLORS['up']

    def tint(color, fraction):
        return '#' + ''.join(f'{round(255 + (int(color[i:i + 2], 16) - 255) * fraction):02X}'
                             for i in (1, 3, 5))

    minimum = min((abs(value) for row in rows for value in row if value), default=peak)
    center = min(.001, minimum / (4 * peak))
    scale = [[0, down], [.28, tint(down, .55)], [.5 - center, tint(down, .18)], [.5, '#FFFFFF'],
             [.5 + center, tint(up, .18)], [.72, tint(up, .55)], [1, up]]
    fig = go.Figure(go.Heatmap(
        x=labels, y=years, z=rows, zmin=-peak, zmax=peak, xgap=1, ygap=1, colorscale=scale,
        showscale=False, hovertemplate=f'%{{y}} · %{{x}}<br>%{{z:{text_format}}}<extra></extra>',
    ))
    # Category axes position annotations by their zero-based category coordinates.
    for row_index, row in enumerate(rows):
        for column_index, value in enumerate(row):
            zero = value == 0
            if value is None:
                text = '—'
            elif zero:
                text = '○'
            else:
                text = format(value, '+' + text_format)
                if float(text.rstrip('%')) == 0:
                    precision = int(text_format[1:-1]) + (2 if text_format.endswith('%') else 0)
                    text = ('+' if value > 0 else '−') + '&lt;' + format(10 ** -precision, text_format)
            fig.add_annotation(x=column_index, y=row_index, text=text,
                               showarrow=False, captureevents=False,
                               font={'size': 11, 'color': TEXT if value is None or zero else '#000000'})
    fig.update_layout(
        template='plotly_white',
        plot_bgcolor='#FFFFFF',
        paper_bgcolor='#FFFFFF',
        margin={'l': 50, 'r': 12, 't': 20, 'b': 45},
        dragmode=False,
        height=max(220, 92 + len(years) * 36),
        uirevision='monthly-matrix',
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
    centers = list(histogram['x'])
    counts = list(histogram['count'])
    var = float(histogram['var5'])
    tail = [(center, count) for center, count in zip(centers, counts) if center <= var]
    bin_width = centers[1] - centers[0] if len(centers) > 1 else None
    extent = max(map(abs, centers), default=0)
    colors = [direction_tone(center, extent) for center in centers]
    fig = make_subplots(rows=2, cols=1, vertical_spacing=.24, row_heights=[.56, .44]) if tail else go.Figure()
    bounds = [[center - bin_width / 2, center + bin_width / 2] for center in centers] if bin_width else None
    bin_hover = ('%{customdata[0]:.2%} 至 %{customdata[1]:.2%}' if bounds else '箱中心 %{x:.2%}')
    bin_hover += '<br><b>%{y:d}</b> 个交易日<extra></extra>'
    fig.add_trace(go.Bar(x=centers, y=counts, marker_color=colors, customdata=bounds,
                         showlegend=False, hovertemplate=bin_hover))
    fig.update_layout(bargap=.28, height=460 if tail else 280, hovermode='closest',
                      uirevision='strategy-return-distribution' if tail else None,
                      meta={'var': var, 'samples': int(histogram['samples'])})
    fig.update_xaxes(tickformat='.1%', ticklabelstandoff=4, title_text='日收益率（%）')
    fig.update_yaxes(title_text='交易日数（日）', rangemode='tozero', tickformat='d', nticks=4)
    fig.add_vline(x=var, line_color=PALETTE[4], line_dash='dash', line_width=1.5,
                  **({'row': 1, 'col': 1} if tail else {}))
    fig.add_annotation(x=0, xref='x domain', y=1, yref='y domain', xanchor='left',
                       yanchor='bottom', yshift=5,
                       text=f'VaR 5% · <b>{var:.2%}</b>', showarrow=False,
                       bgcolor=SURFACE, bordercolor=ZERO, borderwidth=1, borderpad=4, font={'size': 12})
    if tail:
        x, y = zip(*tail)
        fig.add_trace(go.Bar(x=list(x), y=list(y), width=bin_width * .72 if bin_width else None,
                             marker_color=colors[:len(x)], customdata=bounds[:len(x)] if bounds else None,
                             text=[str(value) if value else '' for value in y],
                             textposition='outside', textfont={'size': 11}, cliponaxis=False,
                             showlegend=False, hovertemplate=bin_hover), row=2, col=1)
        fig.update_xaxes(tickformat='.1%', ticklabelstandoff=5, title_text='左尾收益率（%）', row=2, col=1)
        fig.update_yaxes(title_text='交易日数（日）', tickformat='d',
                         ticklabelstandoff=5, range=[0, max(y) * 1.25 + 1], row=2, col=1)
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
    labels = [label for label, _ in values]
    percentages = [value * 100 for _, value in values]
    fig = go.Figure(go.Bar(x=labels, y=percentages, width=.25, marker_color=PALETTE[4],
                           text=[f'{value:.2%}' for _, value in values], textposition='outside',
                           cliponaxis=False, showlegend=False,
                           hovertemplate='%{x}<br>%{y:.2f}%<extra></extra>'))
    zeros = [label for label, value in values if value == 0]
    if zeros:
        fig.add_scatter(x=zeros, y=[0] * len(zeros), mode='markers',
                        marker={'symbol': 'line-ew', 'size': 12, 'color': PALETTE[4],
                                'line': {'width': 2}}, showlegend=False, hoverinfo='skip')
    low, high = min(0, *percentages), max(0, *percentages)
    headroom = (high - low or 1) * .2
    fig.update_layout(height=220, uirevision='strategy-cost', hovermode='closest',
                      margin={'l': 20, 'r': 62, 't': 25 if title == '成本拆解' else 46, 'b': 42})
    if title != '成本拆解':
        fig.update_layout(title={'text': title, 'font': {'size': 13}, 'x': .05})
    tick_values = [0] if not any(percentages) else None
    fig.update_xaxes(type='category', categoryorder='array', categoryarray=labels, tickfont={'size': 12})
    fig.update_yaxes(ticksuffix='%', range=[low - headroom * .4, high + headroom],
                     tickvals=tick_values, tickformat='.2~f')
    return style(fig)
