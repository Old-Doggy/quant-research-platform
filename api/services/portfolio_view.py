"""Presentation of the archived portfolio ledger and its reconciliation."""

from collections import defaultdict
import math

import pandas as pd
import plotly.graph_objects as go

from api.deps import run_metadata
from api.services.figures import add_bar_value_column, annotate_drawdown, empty_figure, figure_json
from api.services.view_models import _metric, _number, _underwater
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.portfolio_workspace import ENGINE, LIMITATIONS
from portfolio_app.research_charts import DIRECTION_COLORS, PALETTE, build_performance_chart, build_time_series_chart, style_chart


TOLERANCE = 1e-6
TIME_TICKS = {'nticks': 4, 'tickangle': 0, 'tickfont': {'size': 11}}
TABLE_FIELDS = {
    'orders': {'symbol': '标的', 'side': '方向', 'decision_date': '决策日', 'effective_date': '成交日',
               'status': '状态', 'requested_quantity': '委托数量', 'filled_quantity': '成交数量',
               'price': '成交价', 'reason': '拒单或余单原因'},
    'positions': {'trade_date': '快照日期', 'symbol': '标的', 'quantity': '数量',
                  'close': '收盘价', 'market_value': '市值'},
}


def portfolio_baseline(result):
    baseline = result.get('baseline')
    if isinstance(baseline, dict):
        return baseline
    payload = result.get('result_payload')
    if not isinstance(payload, dict):
        return None
    nested = payload.get('baseline')
    return nested if isinstance(nested, dict) else payload


def portfolio_curve(baseline):
    """Normalize archived NAV against initial funding, including that peak in drawdown."""
    initial = _number((baseline.get('config') or {}).get('initial_cash'))
    peak = initial
    curve = []
    for row in baseline.get('ledger') or []:
        date = row.get('trade_date')
        nav = _number(row.get('nav'))
        if not date:
            continue
        if initial is not None and initial > 0 and nav is not None and nav > 0:
            peak = max(peak, nav)
            curve.append({'date': date, 'nav': nav / initial, 'drawdown': nav / peak - 1})
        else:
            curve.append({'date': date, 'nav': None, 'drawdown': None})
    return curve


def portfolio_table_rows(baseline, name):
    rows = baseline.get(name) or []
    if name == 'positions':
        ledger = baseline.get('ledger') or []
        # A liquidated portfolio has an empty terminal snapshot.
        last_date = ledger[-1].get('trade_date') if ledger else max(
            (row.get('trade_date') or '' for row in rows), default=None)
        rows = [row for row in rows if row.get('trade_date') == last_date]
    return rows


def _complete_sum(values):
    numbers = [_number(value) for value in values]
    return math.fsum(numbers) if numbers and all(value is not None for value in numbers) else None


def _reconciliation(last, initial):
    cash = _number(last.get('cash'))
    market = _number(last.get('positions_value'))
    nav = _number(last.get('nav'))
    delta = cash + market - nav if None not in (cash, market, nav) else None
    status = 'unavailable' if delta is None else 'ok' if abs(delta) <= TOLERANCE else 'mismatch'
    return {'initial_cash': initial, 'cash': cash, 'market_value': market,
            'nav': nav, 'delta': delta, 'status': status}


def _primary(curve):
    frame = pd.DataFrame(curve)
    if frame.empty or not frame['nav'].notna().any():
        return empty_figure(profile='result-primary')
    chart = build_performance_chart(frame, date='date', label='组合净值', revision='portfolio-nav')
    chart.update_xaxes(**TIME_TICKS)
    chart.update_xaxes(ticklabelstep=1, row=1, col=1)

    drawdowns = frame['drawdown']
    if drawdowns.min() < 0:
        trough = drawdowns.idxmin()
        peaks = drawdowns.loc[:trough].eq(0)
        start = peaks[peaks].index[-1] if peaks.any() else frame.index[0]
        recovered = drawdowns.loc[trough:].eq(0)
        end = recovered[recovered].index[0] if recovered.any() else frame.index[-1]
        annotate_drawdown(chart, frame.at[start, 'date'], frame.at[trough, 'date'],
                          frame.at[end, 'date'], drawdowns.at[trough])
    return figure_json(chart, profile='result-primary')


def _symbol_pnl(baseline, ledger, initial, symbols):
    # Each archived contribution is daily gross P&L divided by the preceding NAV.
    previous_nav = initial
    denominators = {}
    for day in ledger:
        denominators[day.get('trade_date')] = previous_nav
        previous_nav = _number(day.get('nav'))

    daily = defaultdict(list)
    complete = isinstance(baseline.get('symbol_contribution'), list)
    for row in baseline.get('symbol_contribution') or []:
        symbol = row.get('symbol')
        value = _number(row.get('contribution'))
        denominator = denominators.get(row.get('trade_date'))
        if not symbol or value is None or denominator is None:
            complete = False
        else:
            daily[symbol].append(value * denominator)
    if complete:
        for symbol in symbols:
            daily.setdefault(symbol, [])
    return {symbol: math.fsum(values) for symbol, values in sorted(daily.items())}, complete


def _waterfall(pnl, complete, ledger, account, total_return, *, horizontal=False):
    fees = _complete_sum(row.get('cost') for row in ledger)
    carry = _complete_sum(row.get('cash_pnl') for row in ledger)
    start, end = account['initial_cash'], account['nav']
    delta = None
    if complete and None not in (start, end, fees, carry):
        delta = math.fsum([*pnl.values(), -fees, carry]) - (end - start)
    contributions = list(pnl.items())
    grouped = len(contributions) > 8
    if grouped:
        ranked = sorted(contributions, key=lambda item: (-abs(item[1]), item[0]))
        rest = ranked[8:]
        contributions = [*ranked[:8], (f'其他 {len(rest)} 只', math.fsum(amount for _, amount in rest))]
    labels = [label for label, _ in contributions]
    parts = []
    if delta is not None and start > 0:
        amounts = [amount for _, amount in contributions] + [-fees, carry]
        parts = [amount / start * 100 for amount in amounts]
    pct_delta = math.fsum(parts) - total_return * 100 if parts and total_return is not None else None
    if delta is not None and abs(delta) <= TOLERANCE and pct_delta is not None and abs(pct_delta) <= TOLERANCE:
        # Show the starting value in the caption when the zero-height bar would make 13 ticks.
        start_step = [] if grouped else [0]
        cumulative = [math.fsum(parts[:index + 1]) for index in range(len(parts))]
        readout = [*zip([*start_step, *parts], [*start_step, *cumulative]),
                   (cumulative[-1], cumulative[-1])]
        chart = go.Figure(go.Waterfall(
            base=0,
            x=[*([] if grouped else ['起始']), *labels, '费用', '现金收益', '期末'],
            y=[*([] if grouped else [0]), *parts, 0],
            measure=[*([] if grouped else ['absolute']), *(['relative'] * len(parts)), 'total'],
            increasing={'marker': {'color': DIRECTION_COLORS['up']}},
            decreasing={'marker': {'color': DIRECTION_COLORS['down']}},
            totals={'marker': {'color': PALETTE[4]}},
            connector={'line': {'color': PALETTE[4], 'dash': 'dot', 'width': 1}},
            customdata=readout,
            hovertemplate='%{x}<br>本段 %{customdata[0]:+.2f} 个百分点<br>'
                          '累计 %{customdata[1]:+.2f} 个百分点<extra></extra>',
        ))
        status, title = 'ok', '收益归因瀑布'
        scope = '百分点 · 各段除以初始资金'
        conclusion = f'各段合计 {math.fsum(parts):+.2f} 个百分点，与组合区间收益对账。'
        if grouped:
            conclusion = f'起始 0%。{conclusion}'
    else:
        chart = go.Figure(go.Bar(x=labels, y=[amount for _, amount in contributions])) if pnl else None
        status, title = 'mismatch', '标的贡献条形'
        scope = '元 · 标的毛损益'
        if delta is not None and abs(delta) > TOLERANCE:
            conclusion = f'未对账。归因与净值变化相差 {delta:+,.6f} 元。'
        elif pct_delta is not None:
            conclusion = f'未对账。归因与区间收益相差 {pct_delta:+,.6f} 个百分点。'
        else:
            conclusion = '未对账。缺少归因、资金或区间收益数据。'
    if chart is not None and horizontal and status == 'ok':
        trace = chart.data[0]
        categories, changes = list(trace.x), list(trace.y)
        total = math.fsum(parts)
        values = [*changes[:-1], total]
        endpoints = [math.fsum(changes[:index + 1]) for index in range(len(changes) - 1)] + [total]
        starts = [0, *endpoints[:-2], 0]
        labels = [f'{value:+.2f}' if value else '0.00' for value in values]
        indices = list(range(len(categories)))
        zeros = [index for index, value in enumerate(values) if value == 0]
        custom = [[name, label, f'{endpoint:+.2f}'] for name, label, endpoint in zip(categories, labels, endpoints)]
        hover = '%{customdata[0]}<br>本段 %{customdata[1]} 个百分点<br>累计 %{customdata[2]} 个百分点<extra></extra>'
        chart = go.Figure(go.Bar(
            x=[abs(value) for value in values], y=indices,
            base=[min(start, end) for start, end in zip(starts, endpoints)],
            orientation='h', width=.58, customdata=custom, hovertemplate=hover,
            marker_color=[DIRECTION_COLORS['up' if value >= 0 else 'down'] for value in values[:-1]] + [PALETTE[4]],
        ))
        chart.add_trace(go.Scatter(
            x=[endpoints[index] for index in zeros], y=zeros, mode='markers',
            marker={'symbol': 'circle-open', 'color': PALETTE[4], 'size': 6, 'line': {'width': 1.2}},
            customdata=[custom[index] for index in zeros], hovertemplate=hover,
        ))
        for index, endpoint in enumerate(endpoints[:-1]):
            chart.add_shape(type='line', x0=endpoint, x1=endpoint, y0=index + .29, y1=index + .71,
                            line={'color': PALETTE[4], 'dash': 'dot', 'width': 1}, layer='below')
        style_chart(chart, height=max(280, 24 * len(categories) + 74), revision='portfolio-attribution-horizontal')
        chart.update_layout(margin={'l': 84, 't': 18, 'b': 45}, showlegend=False, hovermode='closest')
        chart.update_xaxes(title_text='累计贡献（百分点）', tickformat='.1f', nticks=5, rangemode='tozero')
        chart.update_yaxes(tickvals=indices, ticktext=categories, range=[len(indices) - .52, -.52],
                           side='left', showgrid=False, automargin=True)
        add_bar_value_column(chart, indices, labels)
        chart.layout.annotations[-1].text = f'<b>{labels[-1]}</b>'
    elif chart is not None:
        style_chart(chart, height=280, revision='portfolio-attribution')
        chart.update_layout(hovermode='closest', waterfallgap=.36, bargap=.36,
                            margin={'l': 46, 'r': 16, 't': 26, 'b': 42})
        chart.update_xaxes(tickangle=-30, tickfont={'size': 9}, tickmode='array',
                           tickvals=list(chart.data[0].x))
        if status == 'ok':
            chart.update_yaxes(side='left', ticksuffix='%', tickformat='.1~f', title_text='累计收益（%）')
        else:
            chart.update_yaxes(side='left', tickformat=',.0f', title_text='毛损益（元）')
    return (
        _evidence('waterfall', title, scope, conclusion, chart,
                  status=status, delta=delta),
        fees,
    )


def _evidence(identifier, title, scope, conclusion, chart, **extra):
    return {'id': identifier, 'title': title, 'scope': scope, 'conclusion': conclusion, 'layout': 'half',
            'figure': figure_json(chart) if chart is not None else empty_figure(), **extra}


def _contribution(pnl, holdings, account):
    end, market = account['nav'], account['market_value']
    values = {row['symbol']: _number(row.get('market_value')) for row in holdings or [] if row.get('symbol')}
    weights_known = (holdings is not None and market is not None and None not in values.values()
                     and abs(math.fsum(values.values()) - market) <= TOLERANCE)
    chart = None
    if pnl and end is not None and end > 0 and weights_known:
        chart = go.Figure(go.Scatter(
            x=[values.get(symbol, 0) / end for symbol in pnl], y=list(pnl.values()), text=list(pnl),
            mode='markers', marker={'size': 10, 'line': {'width': 1.5},
                    'symbol': ['triangle-up-open' if value > 0 else 'triangle-down-open' if value < 0 else 'circle-open'
                               for value in pnl.values()],
                    'color': [DIRECTION_COLORS['up'] if value > 0 else DIRECTION_COLORS['down'] if value < 0 else PALETTE[4]
                              for value in pnl.values()]},
            hovertemplate='%{text}<br>期末权重 %{x:.2%}<br>毛损益 %{y:,.2f} 元<extra></extra>'))
        style_chart(chart, height=280, revision='portfolio-contribution')
        chart.update_layout(hovermode='closest')
        chart.update_xaxes(tickformat='.1~%', title_text='期末权重')
        chart.update_yaxes(side='right', tickformat=',.0f', ticklabelstandoff=4,
                           automargin=True, zeroline=True, title_text='毛损益（元）')
    conclusion = '缺少权重或贡献数据。'
    if chart is not None:
        highest, lowest = max(pnl, key=pnl.get), min(pnl, key=pnl.get)
        conclusion = f'区间毛损益最高 {highest} {pnl[highest]:+,.2f} 元，最低 {lowest} {pnl[lowest]:+,.2f} 元。'
    return _evidence('contribution', '个股贡献与权重', '期末账户权重 · 区间毛损益', conclusion, chart)


def _exposure(ledger, positions, symbols, *, max_series=10):
    by_date = defaultdict(dict)
    for row in positions:
        by_date[row.get('trade_date')][row.get('symbol')] = _number(row.get('market_value'))
    chart = None
    if ledger and symbols:
        last_date = ledger[-1].get('trade_date')
        ranked_symbols = sorted(
            symbols,
            key=lambda symbol: (-(_number(by_date[last_date].get(symbol)) or 0), symbol),
        )
        limit = max_series - 2 if len(ranked_symbols) >= max_series else len(ranked_symbols)
        visible_symbols = ranked_symbols[:limit]
        other_symbols = ranked_symbols[limit:]
        series_names = ['现金', *visible_symbols]
        if other_symbols:
            series_names.append('其他')
        weights = defaultdict(list)
        dates = []
        for row in ledger:
            date, nav, cash = row.get('trade_date'), _number(row.get('nav')), _number(row.get('cash'))
            market = _number(row.get('positions_value'))
            values = [by_date[date].get(symbol, 0) for symbol in symbols]
            if (not date or nav is None or nav <= 0 or None in [cash, market, *values]
                    or abs(math.fsum(values) - market) > TOLERANCE or abs(cash + market - nav) > TOLERANCE):
                break
            dates.append(date)
            visible_values = [by_date[date].get(symbol, 0) for symbol in visible_symbols]
            plotted_values = [cash, *visible_values]
            if other_symbols:
                plotted_values.append(math.fsum(by_date[date].get(symbol, 0) for symbol in other_symbols))
            for label, value in zip(series_names, plotted_values):
                weights[label].append(value / nav)
        if len(dates) == len(ledger):
            if max_series == 6:
                noncash = [math.fsum(parts) for parts in zip(*(weights[label] for label in series_names[1:]))]
                display = [('现金', weights['现金']), ('非现金', noncash),
                           *((label, weights[label]) for label in series_names[1:])]
                chart = go.Figure([go.Scatter(
                    x=dates, y=values, name=label, mode='lines', visible=i < 2, showlegend=i < 2,
                    line={'color': PALETTE[i % len(PALETTE)], 'width': 2, 'dash': 'dash' if i == 1 else 'solid'},
                    hovertemplate='%{y:.1%}<extra>%{fullData.name}</extra>',
                ) for i, (label, values) in enumerate(display)])
            else:
                traces = []
                for index, (label, values) in enumerate(weights.items()):
                    neutral = label in ('现金', '其他')
                    color = PALETTE[4] if neutral else PALETTE[(index - 1) % len(PALETTE)]
                    alpha = '.42' if label == '现金' else '.54'
                    rgb = ','.join(str(int(color[offset:offset + 2], 16)) for offset in (1, 3, 5))
                    dash = 'solid' if index <= len(PALETTE) else 'dot'
                    traces.append(go.Scatter(
                        x=dates, y=values, name=label, stackgroup='allocation',
                        line={'color': color, 'width': 1.4, 'dash': dash},
                        fillcolor=f'rgba({rgb},{alpha})',
                        hovertemplate='%{y:.1%}<extra>%{fullData.name}</extra>',
                    ))
                chart = go.Figure(traces)
            style_chart(chart, height=300, revision='portfolio-exposure')
            if max_series == 6 and len(display) > 2:
                selectors = [{'label': '现金与非现金', 'method': 'update',
                              'args': [{'visible': [True, True] + [False] * (len(display) - 2)}]}]
                for index, (label, _) in enumerate(display[2:], start=2):
                    selectors.append({'label': label, 'method': 'update',
                                      'args': [{'visible': [i in (1, index) for i in range(len(display))]}]})
                chart.update_layout(
                    margin={'t': 90},
                    legend={'y': 1.07, 'yanchor': 'bottom'},
                    updatemenus=[{'buttons': selectors, 'x': 1, 'xanchor': 'right',
                                  'y': 1, 'yanchor': 'bottom', 'pad': {'b': 32}, 'font': {'size': 11}}],
                )
            if max_series != 6:
                # Reserve five rows at narrow report widths. The web card can reduce this on wider screens.
                chart.update_layout(height=344, margin={'t': 116}, legend={'traceorder': 'normal'})
                chart.update_yaxes(title_text='占净值比例（%）')
            chart.update_xaxes(tickformat='%Y-%m', **TIME_TICKS)
            chart.update_yaxes(range=[0, 1], tickformat='.0%', side='right')
    conclusion = '缺少可核对的持仓与现金快照。'
    if chart is not None:
        conclusion = '现金和标的实际权重合计 100%。'
        if max_series == 6:
            conclusion += '使用图上菜单查看单个标的或「其他」的权重。'
    return _evidence('exposure', '现金与标的暴露', '每日市值 ÷ 当日净值', conclusion, chart)


def _cost(ledger, fees, execution=None):
    chart = None
    if fees is not None:
        frame = pd.DataFrame(ledger)
        frame['running_cost'] = frame['cost'].cumsum()
        chart = build_time_series_chart(frame, {'running_cost': '累计费用'}, unit='amount',
                                        height=280, revision='portfolio-cost')
        chart.update_traces(line_shape='hv', customdata=frame['cost'].tolist(),
                            hovertemplate='当日费用 %{customdata:,.2f} 元<br>'
                                          '累计费用 %{y:,.2f} 元<extra></extra>')
        chart.update_xaxes(**TIME_TICKS)
        chart.update_yaxes(side='right', tickformat=',.0f', ticklabelstandoff=4,
                          automargin=True, zeroline=True, title_text='累计费用（元）')
        if not frame.empty:
            chart.add_annotation(x=frame['trade_date'].iloc[-1], y=frame['running_cost'].iloc[-1],
                                 text=f'{fees:,.2f} 元', xanchor='right', yanchor='bottom', yshift=6, showarrow=False,
                                 font={'size': 11})
    conclusion = f'区间累计交易费用 {fees:,.2f} 元。' if fees is not None else '缺少费用记录。'
    if execution:
        commission = _number(execution.get('commission_bps'))
        slippage = _number(execution.get('slippage_bps'))
        if commission is not None and slippage is not None:
            conclusion += f'模型费用：佣金 {commission:g}bp / 滑点 {slippage:g}bp，未含印花税与最低佣金。'
    return _evidence('risk', '累计交易费用', '元 · 账本已记费用', conclusion, chart)


def _provenance(meta, manifest, artifacts):
    items = (artifacts or {}).get('items') or []
    if resolve_capability_mode() is CapabilityMode.PUBLIC:
        return {'dataset': meta['context'], 'manifest': meta.get('manifest'),
                'artifacts': [{key: item.get(key) for key in ('id', 'bytes')} for item in items]}
    manifest = manifest or {}
    hashes = manifest.get('hashes') or {}
    return {'dataset': meta['context'], 'manifest_checksum': manifest.get('checksum'),
            'params_hash': hashes.get('parameters'), 'data_hash': hashes.get('data'),
            'engine_hash': hashes.get('engine'),
            'artifacts': [{key: item.get(key) for key in ('id', 'path', 'sha256', 'bytes')} for item in items]}


def build_portfolio_view(run, result, manifest, artifacts):
    baseline = portfolio_baseline(result) or {}
    meta = run_metadata(run)
    inputs = baseline.get('inputs') or {}
    config = baseline.get('config') or {}
    metrics = baseline.get('metrics') or result.get('metrics') or {}
    risk = baseline.get('risk') or {}
    ledger = baseline.get('ledger') or []
    positions = baseline.get('positions') or []
    symbols = inputs.get('symbols') or meta['context'].get('symbols') or []
    last = ledger[-1] if ledger else {}
    initial = _number(config.get('initial_cash'))
    account = _reconciliation(last, initial)
    curve = portfolio_curve(baseline)
    holdings = portfolio_table_rows(baseline, 'positions')
    pnl, complete = _symbol_pnl(baseline, ledger, initial, symbols)
    total = _number(metrics.get('total_return'))
    verified = (baseline.get('integrity') or {}).get('status') == 'VERIFIED'
    waterfall, fees = _waterfall(pnl, complete, ledger, account, total, horizontal=verified)
    account['attribution_status'] = waterfall['status']
    account['attribution_delta'] = waterfall['delta']
    drawdown = _number(metrics.get('max_drawdown'))
    n = len(ledger)
    verdict = [
        _metric('total_return', '组合收益', total, 'percent', n, '缺少组合收益', '期末净值（元）', account['nav'], 'money'),
        _metric('max_drawdown', '最大回撤', drawdown, 'percent', n, '缺少回撤曲线', '最长水下交易日', _underwater(curve), 'int'),
        _metric('annual_volatility', '年化波动', _number(risk.get('annual_volatility')), 'percent', risk.get('observations', n),
                '风险样本不足', '夏普', _number(risk.get('sharpe')), 'ratio'),
        _metric('turnover', '区间换手', _complete_sum(row.get('turnover') for row in ledger), 'percent', n,
                '换手记录不完整', '累计费用（元）', fees, 'money'),
        _metric('cash_weight', '期末现金权重', _number(last.get('cash_weight')), 'percent', n, '缺少期末账本',
                '期末股票暴露', _number(last.get('gross_exposure')), 'percent'),
        _metric('concentration', '集中度（HHI）', _number(risk.get('concentration_hhi')), 'ratio', n,
                '无股票持仓或风险记录', '期末持仓数', len(holdings) if isinstance(baseline.get('positions'), list) and ledger else None, 'int'),
    ]
    for metric in verdict:
        metric['scope'] = f"{curve[0]['date']} → {curve[-1]['date']}" if curve else '本次运行'
    tables = {}
    for name, labels in TABLE_FIELDS.items():
        rows = portfolio_table_rows(baseline, name)
        tables[name] = {'columns': [{'key': key, 'label': label} for key, label in labels.items()],
                        'rows': [{key: row.get(key) for key in labels} for row in rows[:25]], 'page_size': 25}

    account_text = {'ok': '现金与市值已对账', 'mismatch': '现金与市值未对账', 'unavailable': '账本数据不足'}[account['status']]
    return_text = f'组合区间收益 {total:+.2%}。' if total is not None else '组合收益不可用。'
    limitations = list(baseline.get('limitations') or LIMITATIONS)
    provenance = _provenance(meta, manifest, artifacts)
    is_workspace = inputs.get('engine') == ENGINE
    sessions = inputs.get('sessions')
    if is_workspace and isinstance(sessions, list) and sessions:
        provenance.update({'执行口径': '下一共同观测日', '共同观测日数': len(sessions)})
        limitations = [line.replace('下一会话', '下一共同观测日') for line in limitations]
    limitations.extend(['区间换手为账本每日换手之和。集中度按期末股票市值权重计算。', '未配置基准时，超额收益不可用。'])
    annualization = risk.get('annualization_sessions')
    if is_workspace and type(annualization) is int and annualization > 0:
        limitations.append(f'年化按 {annualization} 交易日，波动使用 ddof=0，夏普使用 rf=0。'
                           '首日收益为 0 时剔除（绝对值 ≤ 1e-15，且有后续观测），非零首日收益计入。')
    badges = [
        {'kind': 'reconciliation', 'level': 'ok' if account['status'] == 'ok' else 'warn', 'text': account_text},
        {'kind': 'sample', 'level': 'info', 'text': f'{len(symbols)} 只标的' if symbols else '标的覆盖未知'},
    ]
    if (baseline.get('integrity') or {}).get('status') == 'BLOCKED':
        badges.append({'kind': 'factor-availability', 'level': 'warn',
                       'text': '因子可得时点未证明，本运行的收益/成本/可交易性结论不可引用'})
    return {
        'schema': 'result-view.v1', 'run': {key: meta.get(key) for key in
                   ('run_id', 'kind', 'status', 'title', 'created_at', 'duration_ms')},
        'title': meta['title'], 'context': meta['context'], 'verdict': verdict,
        'judgement': f'{return_text}{account_text}。本结果为离线模拟。',
        'badges': badges,
        'primary_chart': {'type': 'nav_drawdown', 'figure': _primary(curve)}, 'reconciliation': account,
        'evidence': [waterfall, _contribution(pnl, holdings if isinstance(baseline.get('positions'), list) else None, account),
                     _exposure(ledger, positions, symbols, max_series=6 if verified else 10),
                     _cost(ledger, fees, config.get('execution') if is_workspace else None)],
        'tables': tables, 'limitations': limitations, 'provenance': provenance,
    }
