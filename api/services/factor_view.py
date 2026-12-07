"""Presentation of archived factor research and descriptive summaries."""

import math
from statistics import mean, median, stdev

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from api.services.chart_theme import ACCENT
from api.services.factor_details import build_ic_qq, group_daily_means, quantile_labels

from api.deps import run_metadata
from api.services.figures import build_monthly_heatmap, empty_figure, figure_json
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.research_charts import (
    DIRECTION_COLORS, PALETTE, build_ic_chart, build_time_series_chart, build_turnover_chart, style_chart,
)


MIN_DISPLAY_ASSETS = 20
WINDOW = 20
PAGE_SIZE = 25
DEMO_NOTICE = '样本不足，仅供流程演示'
TIME_AXIS_TICKS = {'nticks': 4, 'tickangle': 0, 'tickfont': {'size': 11}}


def _number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return value
    return None


def _series(rows, field):
    frame = pd.DataFrame(rows, columns=['trade_date', field])
    frame[field] = frame[field].map(_number).astype(float)
    return frame.dropna(subset=['trade_date']).sort_values('trade_date')


def _metric(key, label, value, fmt, n, scope, sample_guard, missing,
            secondary_label=None, secondary_value=None, secondary_format=None):
    guard = '；'.join(filter(None, (sample_guard, missing if value is None else None)))
    return {
        'key': key, 'label': label, 'value': value, 'format': fmt, 'n': n, 'scope': scope,
        'guard': {'level': 'warn', 'reason': guard} if guard else None,
        'compare': {
            'label': secondary_label, 'value': secondary_value, 'format': secondary_format,
            'guard': {'level': 'warn', 'reason': missing} if secondary_label and secondary_value is None else None,
        } if secondary_label else None,
    }


def _evidence(identifier, title, scope, conclusion, figure, sample_guard):
    if sample_guard:
        conclusion = f'{conclusion}{DEMO_NOTICE}。'
    return {'id': identifier, 'title': title, 'conclusion': conclusion, 'scope': scope, 'layout': 'half', 'figure': figure}


def _ic_evidence(ic, values, average, positive_ratio, sample_guard):
    combined = make_subplots(rows=2, cols=1, subplot_titles=('IC 直方图', 'IC QQ'), vertical_spacing=.23)
    if values:
        combined.add_trace(go.Histogram(
            x=values, nbinsx=20, marker_color=ACCENT,
            hovertemplate='IC 区间 %{x}<br>%{y:d} 个交易日<extra></extra>',
        ), row=1, col=1)
        distribution_text = f'IC 均值 {average:+.3f}，正 IC 占比 {positive_ratio:.1%}，有效样本 {len(values)} 日。'
    else:
        combined.add_annotation(text='暂无有效 IC', x=.5, y=.5, xref='x domain', yref='y domain', showarrow=False)
        distribution_text = '暂无有效 IC。'
    qq = build_ic_qq(values)
    for trace in qq['data']:
        combined.add_trace(trace, row=2, col=1)
    if not qq['data']:
        combined.add_annotation(text='样本不足', x=.5, y=.5, xref='x2 domain', yref='y2 domain', showarrow=False)
    else:
        extent = max(.25, max(abs(value) for value in values) * 1.12)
        combined.update_yaxes(range=[-extent, extent], row=2, col=1)
        distribution_text += ' QQ 虚线表示原坐标 y=x，横纵刻度不同。'
    style_chart(combined, height=490, revision='factor-ic-distribution-qq')
    combined.update_layout(bargap=.28, hovermode='closest', showlegend=False,
                           meta={'samples': len(values)},
                           margin={'l': 54, 'r': 24, 'b': 50, 't': 38})
    combined.update_annotations(selector={'xref': 'paper'}, x=0, xanchor='left',
                                font={'size': 13}, yshift=5)
    combined.update_xaxes(title_text='Rank IC', nticks=4, tickformat='.1f', row=1, col=1)
    combined.update_xaxes(title_text='理论正态分位', nticks=4, row=2, col=1)
    if qq['data']:
        combined.add_annotation(x=1, y=1, xref='x2 domain', yref='y2 domain',
                                xanchor='right', yanchor='bottom', text='虚线 y=x',
                                showarrow=False, font={'size': 11})
    combined.update_yaxes(title_text='交易日数', nticks=4, tickformat='d', rangemode='tozero', row=1, col=1)
    combined.update_yaxes(title_text='Rank IC', nticks=4, row=2, col=1)
    if values:
        combined.add_vline(x=0, row=1, col=1, line_color=PALETTE[4])
    distribution = figure_json(combined)

    monthly = pd.DataFrame()
    if values:
        dates = pd.to_datetime(ic['trade_date'], errors='coerce')
        monthly = (ic.assign(year=dates.dt.year, month=dates.dt.month)
                   .dropna(subset=['ic', 'year', 'month'])
                   .pivot_table(index='year', columns='month', values='ic', aggfunc='mean')
                   .reindex(columns=range(1, 13)))
    months = int(monthly.notna().sum().sum())
    monthly_text = f'{months} 个有效月，按月对每日 Rank IC 取均值。○ 表示零，— 表示无观测。' if months else '暂无有效月度 IC。'
    return [
        _evidence('ic_distribution', 'IC 分布', '每日 Rank IC', distribution_text, distribution, sample_guard),
        _evidence('monthly_ic', '月度 IC', '按自然月平均', monthly_text,
                  build_monthly_heatmap(monthly, text_format='.2f'), sample_guard),
    ]


def _group_evidence(rows, quantiles, sample_guard):
    frame = pd.DataFrame(rows, columns=['trade_date', 'factor_quantile', 'cumulative_return'])
    frame['cumulative_return'] = frame['cumulative_return'].map(_number).astype(float)
    frame = frame[frame['factor_quantile'].gt(0) & frame['trade_date'].notna()]
    if frame['cumulative_return'].notna().any():
        by_group = (frame.pivot(index='trade_date', columns='factor_quantile', values='cumulative_return')
                    .sort_index())
        endpoint_labels = quantile_labels(quantiles)
        series = {group: endpoint_labels.get(group, f'第 {group} 组') for group in by_group.columns}
        chart = build_time_series_chart(by_group.reset_index(), series, height=280, revision='factor-groups')
        chart.update_yaxes(side='right', zeroline=True)
        for index, trace in enumerate(chart.data):
            trace.line.dash = ('solid', 'dash', 'dot', 'dashdot')[index % 4]
        chart.update_xaxes(**TIME_AXIS_TICKS)
        endpoints = by_group[[1, quantiles]].dropna() if quantiles and {1, quantiles} <= series.keys() else pd.DataFrame()
        if endpoints.empty:
            conclusion = '高组与低组缺少同日累计值。'
        else:
            spread = endpoints.iloc[-1][quantiles] - endpoints.iloc[-1][1]
            values = endpoints.iloc[-1]
            conclusion = (f'{endpoints.index[-1]} 高组 {values[quantiles]:+.2%}，低组 {values[1]:+.2%}，'
                          f'同日高组较低组累计收益差 {spread * 100:+.2f} 个百分点。')
        figure = figure_json(chart)
    else:
        figure = empty_figure()
        conclusion = '暂无有效分组累计收益。'
    return _evidence('quantile_returns', '分组累计', '等权分组 · 重叠标签', conclusion, figure, sample_guard)


def _ic_decay_evidence(decay, sample_guard):
    rows = decay.get('rows') if isinstance(decay, dict) else None
    rows = rows if isinstance(rows, list) else []
    valid = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        horizon = row.get('horizon')
        ic_mean = _number(row.get('ic_mean'))
        if isinstance(horizon, int) and horizon > 0 and ic_mean is not None:
            valid.append(row)
    valid.sort(key=lambda row: row['horizon'])
    horizons = [1, 5, 10, 20]
    valid = [row for row in valid if row['horizon'] in horizons]
    missing = sorted(set(horizons) - {row['horizon'] for row in valid})
    note = decay.get('note') or '重叠前瞻标签，t 值仅作描述性统计。'
    if valid:
        figure = go.Figure(go.Scatter(
            x=[row['horizon'] for row in valid], y=[row['ic_mean'] for row in valid],
            mode='markers+text', name='IC 均值',
            marker={'size': 8, 'color': [DIRECTION_COLORS['up'] if row['ic_mean'] > 0
                                       else DIRECTION_COLORS['down'] if row['ic_mean'] < 0 else PALETTE[4]
                                       for row in valid]},
            hovertemplate='标签期 %{x} 日<br>IC 均值 %{y:.3f}<br>%{hovertext}<extra></extra>',
            hovertext=[_decay_hover(row) for row in valid],
            text=[f"{row['ic_mean']:+.3f}" for row in valid],
            textposition=['bottom center' if row['horizon'] == 5 else 'top center' for row in valid],
            textfont={'size': 12}, cliponaxis=False,
        ))
        style_chart(figure, height=280, revision='factor-ic-decay')
        figure.update_layout(hovermode='closest', showlegend=False, margin={'l': 16, 'r': 66, 't': 30, 'b': 48})
        low = min(0, *(row['ic_mean'] for row in valid))
        high = max(0, *(row['ic_mean'] for row in valid))
        padding = (high - low or .01) * .18
        figure.update_xaxes(title_text='前瞻标签（日）', tickmode='array', tickvals=horizons,
                            type='category', categoryorder='array', categoryarray=horizons,
                            range=[-.5, len(horizons) - .5])
        figure.update_yaxes(title_text='IC 均值', side='right', zeroline=True, range=[low - padding, high + padding],
                            tickformat='.3f', ticklabelstandoff=5)
        values = ' → '.join(f"{row['horizon']}日 {row['ic_mean']:.3f}" for row in valid)
        conclusion = f'IC 均值 {values}。{note}'
        figure = figure_json(figure)
    else:
        figure = empty_figure()
        conclusion = note
    if missing:
        conclusion += ' 缺少有效 IC：' + '、'.join(f'{horizon} 日' for horizon in missing) + '。'
    return _evidence('ic_decay', 'IC 衰减', '1/5/10/20 日标签', conclusion, figure, sample_guard)


def _decay_hover(row):
    values = []
    for key, label, fmt in (('icir', 'ICIR', '.3f'), ('positive_ratio', '正 IC 占比', '.1%'),
                            ('valid_sessions', '有效日', 'g')):
        value = _number(row.get(key))
        values.append(f'{label} {format(value, fmt) if value is not None else "—"}')
    return '<br>'.join(values)


def _provenance(meta, manifest, artifacts):
    items = (artifacts or {}).get('items') or []
    if resolve_capability_mode() is CapabilityMode.PUBLIC:
        return {
            'dataset': meta['context'],
            'manifest': meta.get('manifest'),
            'artifacts': [{key: item.get(key) for key in ('id', 'bytes')} for item in items],
        }
    manifest = manifest or {}
    hashes = manifest.get('hashes') or {}
    return {
        'dataset': meta['context'], 'manifest_checksum': manifest.get('checksum'),
        'params_hash': hashes.get('parameters'), 'engine_hash': hashes.get('engine'), 'data_hash': hashes.get('data'),
        'artifacts': [{key: item.get(key) for key in ('id', 'path', 'sha256', 'bytes')} for item in items],
    }


def factor_metrics(result):
    config = result.get('config') or {}
    analysis = result.get('analysis') or {}
    preflight = result.get('preflight') or {}
    rows = sorted((row for row in analysis.get('ic_series') or [] if row.get('trade_date')),
                  key=lambda row: row['trade_date'])
    valid = [row for row in rows if row.get('status') == 'ok' and _number(row.get('ic')) is not None]
    ic = _series([{**row, 'ic': row.get('ic') if row.get('status') == 'ok' else None} for row in rows], 'ic')
    values = [row['ic'] for row in valid]
    counts = [row['valid_n'] for row in valid if _number(row.get('valid_n')) is not None]
    assets = _number(preflight.get('effective_assets'))
    typical = median(counts) if counts else None
    coverage = _number((result.get('overview') or {}).get('valid_ic_sessions'))
    average = mean(values) if values else None
    std = stdev(values) if len(values) > 1 else None
    icir = average / std if std else None
    t_value = icir * math.sqrt(len(values)) if icir is not None else None
    positive = sum(value > 0 for value in values) / len(values) if values else None
    sample_guard = None
    if assets is not None and assets < MIN_DISPLAY_ASSETS:
        sample_guard = f'样本不足（{assets:g} 只标的）'
    elif assets is None and (typical is None or typical < MIN_DISPLAY_ASSETS):
        sample_guard = (f'样本不足（中位有效截面 {typical:g} 只）' if typical is not None
                        else '样本不足（有效截面不可用）')

    turnover = _series((analysis.get('turnover') or {}).get('rows') or [], 'turnover')
    recent = turnover['turnover'].tail(WINDOW)
    turnover_avg = float(recent.mean()) if recent.count() == WINDOW else None
    last_turnover = _number(recent.iloc[-1]) if not recent.empty else None
    turnover_n = int(recent.count())
    scope = (f"{config['date_start']} → {config['date_end']}"
             if config.get('date_start') and config.get('date_end') else '本次运行')
    missing_ic = '缺少有效 IC'
    n = len(values)
    verdict = [
        _metric('coverage', '有效交易日', coverage, 'int', n, scope, sample_guard, '缺少覆盖记录',
                '中位有效截面', typical, 'number'),
        _metric('ic_mean', 'IC 均值', average, 'ratio', n, scope, sample_guard, 'IC 样本不足以计算均值或标准差',
                'IC 标准差', std, 'ratio'),
        _metric('icir', 'ICIR', icir, 'ratio', n, scope, sample_guard, 'IC 标准差为零或不可用',
                't 值（描述性）', t_value, 'ratio'),
        _metric('positive_ratio', '正 IC 占比', positive, 'percent', n, scope, sample_guard, missing_ic),
        _metric('turnover', '换手 · 20 日均值', turnover_avg, 'percent', turnover_n, '最近 20 个记录交易日',
                sample_guard, '缺少连续 20 个交易日的换手记录', '最新记录', last_turnover, 'percent'),
        _metric('sample', '中位有效截面', typical, 'number', n, scope, sample_guard, '有效截面不可用',
                '覆盖标的数', assets, 'int'),
    ]
    return verdict, rows, ic, values, turnover, sample_guard


def build_factor_view(run, result, manifest, artifacts):
    meta = run_metadata(run)
    result = result.get('result_payload') or result
    config = result.get('config') or {}
    analysis = result.get('analysis') or {}
    verdict, rows, ic, values, turnover, sample_guard = factor_metrics(result)
    metrics = {item['key']: item['value'] for item in verdict}
    average, positive, turnover_avg, icir, typical = (
        metrics[key] for key in ('ic_mean', 'positive_ratio', 'turnover', 'icir', 'sample'))
    assets = _number((result.get('preflight') or {}).get('effective_assets'))
    horizon, quantiles = config.get('label_horizon_sessions'), config.get('quantiles')

    primary = empty_figure()
    if values:
        chart = build_ic_chart(ic, window=WINDOW)
        chart.data[0].update(visible=True, name='每日 Rank IC')
        chart.update_layout(title_text='', height=380, margin={'l': 22, 'r': 60, 't': 54, 'b': 44})
        chart.update_yaxes(range=None, autorange=True, side='right', tickformat='.2f')
        chart.update_xaxes(**TIME_AXIS_TICKS)
        primary = figure_json(chart)
    evidence = _ic_evidence(ic, values, average, positive, sample_guard)
    evidence.append(_group_evidence((analysis.get('group_returns') or {}).get('cumulative') or [], quantiles, sample_guard))

    turnover_figure = empty_figure()
    if turnover['turnover'].notna().any():
        chart = build_turnover_chart(turnover, window=WINDOW)
        chart.data[0].update(visible=True, name='每日退出比例', marker={'size': 3})
        chart.update_xaxes(**TIME_AXIS_TICKS)
        chart.update_yaxes(title_text='退出比例', tickformat='.0%')
        turnover_figure = figure_json(chart)
    turnover_text = f'最近 20 个交易日平均退出比例 {turnover_avg:.1%}。' if turnover_avg is not None else '最近 20 日的换手数据不足。'
    evidence.append(_evidence('turnover', '换手', '每日退出比例 · 20 日均值', turnover_text, turnover_figure, sample_guard))
    groups = group_daily_means((analysis.get('group_returns') or {}).get('daily') or [], quantiles, _number)
    group_figure = empty_figure()
    if groups:
        bars = go.Figure(go.Bar(
            x=[group['label'] for group in groups], y=[group['value'] for group in groups],
            text=[f"{group['value']:.2%}" for group in groups], textposition='outside', textfont={'size': 12}, cliponaxis=False,
            customdata=[group['days'] for group in groups],
            hovertemplate='%{x}<br>平均收益 %{y:.3%}<br>有效交易日 %{customdata}<extra></extra>',
        ))
        style_chart(bars, height=280, revision='factor-quantile-average')
        bars.update_traces(width=.52,
                           marker_color=[DIRECTION_COLORS['up'] if group['value'] > 0
                                         else DIRECTION_COLORS['down'] if group['value'] < 0 else PALETTE[4]
                                         for group in groups],
                           text=[f"{group['value']:+.2%}" for group in groups])
        low = min(0, *(group['value'] for group in groups))
        high = max(0, *(group['value'] for group in groups))
        headroom = (high - low or .001) * .2
        bars.update_xaxes(ticklabelstandoff=6)
        bars.update_yaxes(tickformat='.2%', title_text='平均前瞻收益', side='right',
                          range=[low - headroom, high + headroom])
        group_figure = figure_json(bars)
    evidence.append({**_evidence('quantile_bar', '分位平均收益', '按观察日等权平均 · 前瞻标签',
                    '各组对有记录交易日的分组平均前瞻收益取均值。' if groups else '暂无有效分位收益。',
                    group_figure, sample_guard), 'groups': groups, 'report': False})
    decay = result.get('ic_decay')
    if isinstance(decay, dict):
        evidence.append(_ic_decay_evidence(decay, sample_guard))

    judgement = f'IC 均值 {average:+.3f}，' if average is not None else '有效 IC 不可用，'
    judgement += f'ICIR {icir:+.3f}。' if icir is not None else 'ICIR 不可用。'
    if sample_guard:
        size = f'仅 {assets} 只标的、{quantiles} 组。' if assets is not None and quantiles else ''
        judgement += f'{size}{DEMO_NOTICE}。'
    else:
        judgement += '重叠标签的结果仅作描述性比较。'

    integrity = result.get('integrity') or {}
    input_audit = integrity.get('input') or {}
    label_audit = integrity.get('labels') or {}
    pit_checked = input_audit.get('status') == 'DECLARED_TIMING_CHECKED'
    limitations = list(input_audit.get('limitations') or [])
    limitations.append('t 值仅为描述性比值。重叠标签不支持独立样本显著性推断。')
    limitations.append('分组累计使用归档的等权分组与重叠前瞻收益，属于研究统计。')
    if horizon is not None:
        limitations.append(f'标签口径为观察日收盘到未来第 {horizon} 个交易日收盘，保留尾部缺失。')
    if label_audit.get('status') == 'CHECKED':
        limitations.append('标签时点已检查，尾部缺失标签保留。')
    if quantiles:
        limitations.append(f'分组数 {quantiles}，每日最低有效截面要求 {config.get("min_assets_per_date", "—")} 只。')
    if sample_guard:
        limitations.insert(0, f'{DEMO_NOTICE}。{sample_guard}。')

    table = {
        'columns': [{'key': key, 'label': label} for key, label in
                    [('date', '交易日'), ('ic', 'Rank IC'), ('status', '状态'), ('valid_assets', '有效标的数')]],
        'rows': [{'date': row['trade_date'], 'ic': _number(row.get('ic')),
                  'status': row.get('status'), 'valid_assets': _number(row.get('valid_n'))}
                 for row in reversed(rows[-PAGE_SIZE:])],
        'page_size': PAGE_SIZE,
    }
    sample_text = sample_guard
    if sample_text is None:
        if assets is not None:
            sample_text = f'{assets:g} 只标的'
            if typical is not None:
                sample_text += f' · 中位有效截面 {typical:g} 只'
        else:
            sample_text = (f'中位有效截面 {typical:g} 只' if typical is not None
                           else '中位有效截面不可用')
    return {
        'schema': 'result-view.v1',
        'run': {key: meta.get(key) for key in ('run_id', 'kind', 'status', 'created_at', 'duration_ms', 'title')},
        'title': meta['title'], 'context': meta['context'], 'verdict': verdict, 'judgement': judgement,
        'badges': [
            {'kind': 'sample', 'level': 'warn' if sample_guard else 'ok', 'text': sample_text},
            {'kind': 'label', 'level': 'info', 'text': f'{horizon} 日标签' if horizon else '标签期未提供'},
            *([{'kind': 'decay', 'level': 'info', 'text': '1/5/10/20日'}]
              if isinstance(decay, dict) else []),
            {'kind': 'pit', 'level': 'ok' if pit_checked else 'warn', 'text': '声明时点已检查' if pit_checked else 'PIT 未验证'},
        ],
        'primary_chart': {'type': 'ic_series', 'figure': primary},
        'evidence': evidence, 'tables': {'ic': table}, 'limitations': limitations,
        'provenance': _provenance(meta, manifest, artifacts),
    }
