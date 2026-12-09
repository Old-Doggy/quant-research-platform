"""Plot reviewed annual observations and comparable cost scenarios."""
import plotly.graph_objects as go

from api.services.figures import style
from portfolio_app.design_tokens import COLOR_TOKENS
from portfolio_app.research_charts import DIRECTION_COLORS, PALETTE


def showcase_charts(project_id, evidence, artifacts):
    if not artifacts:
        return []
    if project_id == 'model3':
        if 'model3_annual_oos' not in artifacts:
            return []
        rows = [row for row in evidence['annual'] if 'annual_return' in row['metrics']]
        labels = [row['year'] + ('*' if row['incomplete'] else '') for row in rows]
        title = '年度样本外收益'
        note = '按公开摘要的原始年度观测展示。* 为不完整年度。'
    elif evidence['cost_comparable']:
        rows = evidence['layers']
        labels = [row['label'] for row in rows]
        title = '可比成本情景 · 年化收益'
        note = '同期间的公开成本情景。各情景为独立观测，单位为百分比。'
    else:
        return []
    if len(rows) < 2:
        return []
    values = [row['metrics']['annual_return'] for row in rows]
    annual = project_id == 'model3'
    tick_labels = labels
    if not annual and len(values) == 2:
        note = (f'较「{labels[0]}」，「{labels[1]}」的年化收益变化 '
                f'{(values[1] - values[0]) * 100:+.2f} 个百分点。两者采用同一期间。')
        # Keep the archive's labels in the hover and API payload.
        tick_labels = ['基线成本', '2 倍成本']
    if annual:
        tick_labels = [f'{row["year"]}*<br>未满年' if row['incomplete'] else row['year'] for row in rows]
    colors = [DIRECTION_COLORS['down' if v < 0 else 'up'] for v in values] if annual else list(PALETTE[:len(values)])
    plot = go.Figure(go.Bar(
        x=labels, y=values, marker_color=colors,
        marker_pattern_shape=['/' if row['incomplete'] else '' for row in rows] if annual else None,
        width=.52 if annual else .40,
        cliponaxis=False, showlegend=False,
        hovertemplate='%{x}<br>%{y:+.2%}<extra></extra>',
    ))
    plot.update_layout(template='plotly_white', height=250, margin=dict(l=16, r=54, t=24, b=55))
    # Plotly treats numeric year strings in annotations as category indices.
    for index, value in enumerate(values):
        plot.add_annotation(x=index, y=value, text=f'{value:+.2%}', showarrow=False,
                            yanchor='bottom' if value >= 0 else 'top', yshift=5 if value >= 0 else -5,
                            borderpad=0, font={'size': 11})
    plot.update_xaxes(type='category', tickmode='array', tickvals=labels, ticktext=tick_labels,
                     tickangle=0, tickfont={'size': 11}, ticklabelstandoff=5, automargin=True)
    lo, hi = min(0, *values), max(0, *values)
    span = hi - lo or .01
    plot.update_yaxes(title_text='年化收益（%）' if not annual else '年度收益（%）', tickformat='.0%', range=[lo - .20 * span if lo < 0 else 0, hi + .20 * span],
                      zerolinecolor=COLOR_TOKENS['divider'])
    return [{'id': 'annual-returns' if project_id == 'model3' else 'cost-scenarios',
             'title': title, 'note': note, 'figure': style(plot)}]
