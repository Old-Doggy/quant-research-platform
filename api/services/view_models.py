"""Strategy result presentation derived from a persisted run."""
import math

import pandas as pd

from api.deps import run_metadata
from api.services.drawdowns import longest_underwater as _underwater, top_drawdowns
from api.services.figures import (add_bar_value_column, build_cost_breakdown, build_monthly_heatmap,
                                  build_return_histogram, empty_figure, figure_json)
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.research_charts import DIRECTION_COLORS, PALETTE, build_metric_bars, build_performance_chart
from portfolio_app.result_tearsheet import monthly_returns, return_histogram


def _number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return value
    return None


def _metric(key, label, value, fmt, n, reason, secondary_label, secondary_value, secondary_format):
    return {'key': key, 'label': label, 'value': value, 'format': fmt,
            'scope': '本次运行', 'n': n,
            'compare': {'label': secondary_label, 'value': secondary_value,
                        'format': secondary_format,
                        'guard': None if secondary_value is not None else
                        {'level': 'warn', 'reason': reason}},
            'guard': None if value is not None else {'level': 'warn', 'reason': reason}}


def _primary_chart(curve, trades, drawdowns):
    frame = pd.DataFrame(curve)
    if frame.empty or not {'date', 'nav', 'drawdown'}.issubset(frame.columns):
        return empty_figure(profile='result-primary')
    benchmark = 'benchmark_nav' if 'benchmark_nav' in frame and frame['benchmark_nav'].notna().any() else None
    fig = build_performance_chart(frame, date='date', benchmark=benchmark)
    if drawdowns:
        worst = drawdowns[0]
        fig.add_shape(type='rect', x0=worst['start'], x1=worst['end'], xref='x', y0=0, y1=1,
                      yref='y2 domain', fillcolor='rgba(82,108,147,.12)',
                      line_width=1, line_color=PALETTE[4], layer='below')
        fig.add_annotation(x=worst['trough'], xref='x', y=0, yref='y2 domain',
                           yanchor='bottom', text=f"最大回撤 {worst['depth']:.1%}<br>{worst['trough']}", showarrow=False,
                           font={'size': 11})
    nav_by_date = {row['date']: _number(row['nav']) for row in curve}
    for side, label, color, symbol in (
        ('BUY', '买入成交', DIRECTION_COLORS['up'], 'triangle-up'),
        ('SELL', '卖出成交', DIRECTION_COLORS['down'], 'triangle-down'),
    ):
        events = [(index, row['effective_date']) for index, row in enumerate(trades)
                  if row.get('side') == side and row.get('status') == 'FILLED'
                  and nav_by_date.get(row.get('effective_date')) is not None]
        if events:
            fig.add_scatter(x=[date for _, date in events], y=[nav_by_date[date] for _, date in events],
                            customdata=[index for index, _ in events], name=label, mode='markers',
                            marker={'color': color, 'symbol': symbol, 'size': 9},
                            hovertemplate='%{x|%Y-%m-%d} · %{fullData.name}<extra></extra>', row=1, col=1)
    return figure_json(fig, profile='result-primary')


def _table(trades):
    labels = {'symbol': '标的', 'side': '方向', 'decision_date': '决策日期',
              'effective_date': '成交日期', 'status': '状态', 'quantity': '数量',
              'price': '价格', 'reason_text_public': '原因'}
    fields = [key for key in labels if any(key in row for row in trades)]
    return {'columns': [{'key': key, 'label': labels[key]} for key in fields],
            'rows': [{key: row.get(key) for key in fields} for row in trades[:25]],
            'page_size': 25}


def build_strategy_view(run, result, manifest, artifacts):
    payload = result.get('result_payload') or {}
    metrics = result.get('metrics') or {}
    performance = payload.get('performance') or {}
    curve = performance.get('curve') or []
    sortino = _number((performance.get('metrics') or {}).get('sortino'))
    if sortino is None:
        sortino = _number(metrics.get('sortino'))
    trades = (payload.get('details') or {}).get('trades') or []
    drawdowns = top_drawdowns(curve)
    meta = run_metadata(run)
    public = resolve_capability_mode() is CapabilityMode.PUBLIC
    context = meta['context']
    symbols = context.get('symbols') or []
    n = len(curve)
    total = _number(metrics.get('total_return'))
    first = _number(curve[0].get('benchmark_nav')) if curve else None
    last = _number(curve[-1].get('benchmark_nav')) if curve else None
    benchmark = last / first - 1 if first not in (None, 0) and last is not None else None
    excess = total - benchmark if total is not None and benchmark is not None else None
    cost = _number(metrics.get('total_cost'))
    drag = cost / abs(total) if cost is not None and total not in (None, 0) else None
    verdict = [
        _metric('total_return', '区间收益', total, 'percent', n, '收益数据不足', '年化收益', _number(metrics.get('annual_return')), 'percent'),
        _metric('excess_return', '超额收益', excess, 'percent', n, '缺少同期基准收益', '基准收益', benchmark, 'percent'),
        _metric('max_drawdown', '最大回撤', _number(metrics.get('max_drawdown')) if curve else None, 'percent', n, '缺少回撤曲线', '最长水下交易日', _underwater(curve), 'int'),
        _metric('sharpe', '夏普', _number(metrics.get('sharpe')), 'ratio', n, '指标未提供', 'Sortino', sortino, 'ratio'),
        _metric('win_rate', '胜率', None, 'percent', len(trades), '交易事件未提供已实现盈亏', '盈亏比', None, 'ratio'),
        _metric('cost_drag', '成本/|收益|（倍）', drag, 'ratio', n, '成本或非零区间收益不可用', '累计成本', cost, 'percent'),
    ]
    if drag is not None and total < 0:
        verdict[-1]['guard'] = {'level': 'warn', 'reason': '区间收益为负，比值为成本/亏损'}
    scope = f"{curve[0].get('date')} → {curve[-1].get('date')}" if curve and curve[0].get('date') and curve[-1].get('date') else '日期区间不可用'
    for item in verdict:
        item['scope'] = scope
    strategy = ((payload.get('archive') or {}).get('manifest') or {}).get('strategy') or {}
    title = (strategy.get('config') or {}).get('display_name') or meta['run_id']
    if excess is not None and verdict[2]['value'] is not None:
        judgement = (f"扣除成本后{'跑赢' if excess >= 0 else '跑输'}基准 {abs(excess) * 100:.2f} 个百分点，"
                     f"最大回撤 {verdict[2]['value']:.2%}。但仅 {len(symbols)} 只标的、无样本外验证，"
                     '结论只能证明链路跑通，不能证明策略有效。')
    else:
        judgement = '样本不足，仅供流程演示；但结论尚未验证。'
    sensitivity = pd.DataFrame(payload.get('sensitivity') or [])
    if {'scenario_id', 'total_return'}.issubset(sensitivity.columns) and not sensitivity.empty:
        names = {
            'baseline': '基准', 'transaction-cost-0': '费率 0',
            'transaction-cost-0.002': '费率 0.2%', 'slippage-bps-5': '滑点 5bp',
            'slippage-bps-10': '滑点 10bp', 'execution-policy-next_day_open': '次日开盘',
        }
        sensitivity['scenario_id'] = [
            names.get(key, f'场景 {index}') for index, key in enumerate(sensitivity['scenario_id'], 1)
        ]
        sensitivity_chart = build_metric_bars(sensitivity, category='scenario_id', value='total_return')
        sensitivity_chart.update_layout(height=max(300, 140 + 55 * len(sensitivity)))
        sensitivity_chart.update_xaxes(nticks=4, tickformat='.0%')
        trace = sensitivity_chart.data[0]
        trace.textposition = 'none'
        trace.marker.color = [PALETTE[4] if label == '基准' else color
                              for label, color in zip(trace.y, trace.marker.color)]
        sensitivity_chart.update_yaxes(side='left', automargin=True)
        baseline_value = next((value for label, value in zip(trace.y, trace.x) if label == '基准'), None)
        if baseline_value is not None:
            sensitivity_chart.add_vline(x=baseline_value, line_color=PALETTE[4],
                                        line_dash='dot', line_width=1, layer='below')
            trace.customdata = [(value - baseline_value) * 100 for value in trace.x]
            trace.hovertemplate = '%{y}<br>区间收益 %{x:+.2%}<br>较基准 %{customdata:+.2f} 个百分点<extra></extra>'
        add_bar_value_column(sensitivity_chart, trace.y, [f'{value:+.2%}' for value in trace.x])
        sensitivity_fig = figure_json(sensitivity_chart)
    else:
        sensitivity_fig = empty_figure()
    monthly = monthly_returns(curve)
    values = monthly.drop(columns=['全年'], errors='ignore').stack().dropna()
    monthly_text = (f"{len(values)} 个有效月中 {int((values > 0).sum())} 个为正、{int((values < 0).sum())} 个为负、{int((values == 0).sum())} 个持平，最差月 {values.min():.2%}。"
                    if len(values) >= 3 else '有效月份不足 3 个')
    monthly_text += ' ○ 表示零收益，— 表示无观测。'
    histogram = return_histogram(curve)
    distribution_text = (f"左尾 VaR 5% {histogram['var5']:.2%}，{histogram['samples']} 个交易日。"
                         if histogram['samples'] else '日收益样本不足。')
    scenarios = payload.get('sensitivity') or []
    baseline = next((s for s in scenarios if s.get('is_baseline')), None)
    base_cost = _number(baseline.get('transaction_cost')) if baseline else None
    doubled = next((s for s in scenarios if base_cost is not None and base_cost > 0
                    and s.get('changed_assumption') == 'transaction_cost'
                    and _number(s.get('transaction_cost')) is not None
                    and math.isclose(s['transaction_cost'], base_cost * 2)), None)
    base_return = _number(baseline.get('total_return')) if baseline else None
    doubled_return = _number(doubled.get('total_return')) if doubled else None
    if base_return is None:
        sensitivity_text = '暂无敏感性场景' if not scenarios else '基准场景收益不可用。'
    elif doubled_return is None:
        sensitivity_text = f'基准场景收益 {base_return:.2%}，成本翻倍场景不可用。'
    else:
        sensitivity_text = f'基准场景 {base_return:.2%}，成本翻倍后 {doubled_return:.2%}（较基准 {(doubled_return - base_return) * 100:+.2f} 个百分点）。'
    commission = _number(metrics.get('transaction_cost_total'))
    slippage = _number(metrics.get('slippage_total'))
    cost_text = f"累计成本 {cost:.2%}" if cost is not None else '累计成本不可用'
    cost_text += f"，佣金 {commission:.2%}" if commission is not None else '，佣金不可用'
    cost_text += f"，滑点 {slippage:.2%}。" if slippage is not None else '，滑点不可用。'
    evidence = [
        ('monthly', '月度收益', monthly_text, build_monthly_heatmap(monthly)),
        ('distribution', '收益分布', distribution_text, build_return_histogram(histogram)),
        ('sensitivity', '敏感性', sensitivity_text, sensitivity_fig),
        ('cost', '成本拆解', cost_text, build_cost_breakdown(metrics)),
    ]
    quality = (payload.get('research_diagnostics') or {}).get('data_quality') or {}
    limitations = list(payload.get('limitations') or [])
    if curve:
        limitations.append('年化按 252 交易日，波动使用 ddof=0，夏普使用 rf=0。首日 0 收益计入风险样本。')
    if quality:
        limitations.append(f"数据质量状态：{quality.get('status', '未提供')}，记录行数：{quality.get('rows', '未提供')}。")
    provenance = {'dataset': context, 'artifacts': []}
    if public:
        provenance['manifest'] = meta.get('manifest')
        provenance['artifacts'] = [{'id': item.get('id'), 'bytes': item.get('bytes')}
                                   for item in (artifacts or {}).get('items', [])]
    else:
        hashes = (manifest or {}).get('hashes') or {}
        provenance.update({'params_hash': hashes.get('parameters'), 'engine_hash': hashes.get('engine'),
                           'data_hash': hashes.get('data'), 'manifest_checksum': (manifest or {}).get('checksum'),
                           'artifacts': [{key: item.get(key) for key in ('id', 'path', 'sha256', 'bytes')}
                                         for item in (artifacts or {}).get('items', [])]})
    return {'schema': 'result-view.v1',
            'run': {**{key: meta.get(key) for key in ('run_id', 'kind', 'status', 'created_at', 'duration_ms')}, 'title': title},
            'title': title, 'context': context, 'verdict': verdict, 'judgement': judgement,
            'badges': [{'kind': 'sample', 'level': 'warn' if len(symbols) < 20 else 'ok', 'text': f'{len(symbols)} 只标的'},
                       {'kind': 'oos', 'level': 'warn', 'text': '无样本外'},
                       {'kind': 'comparable', 'level': 'warn', 'text': '单 run'}],
            'primary_chart': {'type': 'nav_drawdown', 'figure': _primary_chart(curve, trades, drawdowns)},
            'side': {'drawdowns': drawdowns},
            'evidence': [{'id': item[0], 'title': item[1], 'conclusion': item[2], 'layout': 'half', 'figure': item[3]} for item in evidence],
            'tables': {'trades': _table(trades)}, 'limitations': limitations, 'provenance': provenance}
