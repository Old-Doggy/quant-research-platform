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
    plot = go.Figure(go.Bar(
        x=labels, y=values, marker_color=[DIRECTION_COLORS['down' if v < 0 else 'up'] for v in values]
        if project_id == 'model3' else PALETTE[0],
        hovertemplate='%{x}<br>%{y:+.2%}<extra></extra>',
    ))
    plot.update_layout(template='plotly_white', height=230, margin=dict(l=10, r=46, t=10, b=46))
    plot.update_xaxes(type='category', tickangle=0, tickfont={'size': 11}, automargin=True)
    plot.update_yaxes(tickformat='.0%', rangemode='tozero', zerolinecolor=COLOR_TOKENS['divider'])
    return [{'id': 'annual-returns' if project_id == 'model3' else 'cost-scenarios',
             'title': title, 'note': note, 'figure': style(plot)}]
