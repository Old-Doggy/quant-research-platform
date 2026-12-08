"""Strategy and portfolio research workspace implementation and adapter."""
from __future__ import annotations
from portfolio_app.research_help import help_link

from collections.abc import Callable, Mapping
from typing import Any, TypeVar
import numpy as np
import plotly.graph_objects as go

from portfolio_app.research_audit_view import register_run
from portfolio_app.research_charts import build_performance_chart, CHART_CONFIG
from portfolio_app.research_charts import style_chart
from portfolio_app.design_tokens import COLOR_TOKENS
from portfolio_app.result_tearsheet import monthly_returns, return_histogram

T = TypeVar("T")


def tearsheet_availability(curve) -> dict[str, bool]:
    """Report whether archived returns support either result chart."""
    return {"monthly": not monthly_returns(curve).empty,
            "histogram": return_histogram(curve)["samples"] >= 60}


def _tearsheet_colorscale() -> list[list[object]]:
    surface = COLOR_TOKENS['surface']
    def tint(color):
        channels = [int(color[offset:offset + 2], 16) for offset in (1, 3, 5)]
        base = [int(surface[offset:offset + 2], 16) for offset in (1, 3, 5)]
        return '#' + ''.join(f'{round((component + background) / 2):02x}'
                             for component, background in zip(channels, base))

    return [[0.0, tint(COLOR_TOKENS['down'])], [0.5, surface], [1.0, tint(COLOR_TOKENS['up'])]]


_RESEARCH_GLOBALS = (
    "PUBLIC_MODE", "SAMPLE_ROOT", "STRATEGIES", "RunStatus", "json", "pd", "st",
    "build_data_fingerprint", "build_drawdown_chart", "build_equity_chart",
    "build_single_stock_performance", "build_single_stock_sensitivity_report",
    "build_strategy_result_cost_frame", "build_strategy_result_details",
    "build_strategy_result_position_frame", "build_strategy_result_trade_frame",
    "build_strategy_result_payload", "create_strategy_archive", "draft_payload",
    "format_research_status", "normalize_strategy_params", "read_market_file",
    "run_explicit", "run_portfolio_research", "run_single_stock_research",
    "show_safe_error", "sync_draft",
)


def render_research_workspace(route_state: Any, *, render_body: Callable[[Any], T]) -> T:
    """Render strategy or portfolio research only for its supported routes."""
    if getattr(route_state, "active_workspace", None) not in {"strategy", "portfolio"}:
        raise ValueError("research workspace requires strategy or portfolio route")
    return render_body(route_state)


def render_research_workspace_body(route_state: Any, *, app_globals: Mapping[str, Any]) -> None:
    """Render the extracted strategy/portfolio workspace with explicit dependencies."""
    module_globals = globals()
    from .workspace_dependencies import bind_workspace_dependencies
    bind_workspace_dependencies(module_globals, app_globals, _RESEARCH_GLOBALS)
    render_explicit_research_workspace(route_state)

def render_explicit_research_workspace(route_state) -> None:
    # Widget state is removed when its page is absent. Preserve strategy controls
    # separately so navigation does not silently replace a successful draft.
    if route_state.active_workspace != 'strategy':
        _render_explicit_research_workspace(route_state)
        return
    def is_control(key):
        return key in {'explicit_cost_strategy', 'explicit_strategy_strategy'} or key.startswith('explicit_strategy_')
    for key, value in st.session_state.get('_strategy_workspace_controls', {}).items():
        if st.session_state.get(key) is None and value is not None:
            st.session_state[key] = value
    try:
        _render_explicit_research_workspace(route_state)
    finally:
        saved = dict(st.session_state.get('_strategy_workspace_controls', {}))
        saved.update({key: st.session_state[key] for key in st.session_state
                      if is_control(key) and st.session_state[key] is not None})
        st.session_state['_strategy_workspace_controls'] = saved


def _render_single_strategy_result_payload(
    payload: dict[str, object],
    *,
    state,
    strategy,
    strategy_params: dict[str, object],
    is_current: bool,
) -> None:
    """Render the single-stock result as a summary followed by intentional detail layers."""
    from portfolio_app.research_audit_view import render_run_audit
    summary = payload.get("summary", {})
    summary = summary if isinstance(summary, dict) else {}
    performance = payload.get("performance", {})
    performance = performance if isinstance(performance, dict) else {}
    details = payload.get("details", {})
    details = details if isinstance(details, dict) else {}
    limitations = [str(item) for item in payload.get("limitations", [])]
    result_title = "当前运行结果" if is_current else "上次成功结果"
    st.subheader(result_title)
    status_text = "已完成 · 当前草案匹配" if is_current else "仅供查看 · 当前草案已改变"
    dataset = payload.get('archive', {}).get('manifest', {}).get('dataset', {})
    dataset_label = f"{dataset.get('dataset_id', '未记录数据集')} / {dataset.get('data_version', '未记录版本')}"
    st.caption(f"{status_text} · {dataset_label}")

    summary_columns = st.columns(4)
    for column, label, key in zip(
        summary_columns,
        ("区间收益", "最大回撤", "交易次数", "总成本"),
        ("total_return", "max_drawdown", "trades", "total_cost"),
    ):
        value = summary.get(key)
        if value is None:
            display = "—"
        elif key in {"total_return", "max_drawdown", "total_cost"}:
            display = f"{float(value):.2%}"
        else:
            display = f"{int(value):,}"
        column.metric(label, display)
    sharpe_value = summary.get("sharpe")
    sharpe_display = "—" if sharpe_value is None else f"{float(sharpe_value):.2f}"
    st.caption(
        f"信号 {int(summary.get('signals', 0) or 0):,} · "
        f"订单 {int(summary.get('orders', 0) or 0):,} · "
        f"成交 {int(summary.get('fills', 0) or 0):,} · "
        f"拒单 {int(summary.get('rejected_orders', 0) or 0):,} · "
        f"夏普 {sharpe_display}"
    )

    curve_tab, overview, trades_tab, costs_tab, params_tab, limits_tab, archive_tab = st.tabs(
        ["净值与回撤", "结果摘要", "买卖事件", "成交与成本", "参数敏感性", "研究限制", "归档与复现"]
    )
    with overview:
        metrics = performance.get("metrics", {}) if isinstance(performance, dict) else {}
        metrics = metrics if isinstance(metrics, dict) else {}
        st.write("研究状态：已完成离线研究模拟。")
        st.caption(
            f"研究区间：{payload.get('research_diagnostics', {}).get('date_start', '未提供')} 至 "
            f"{payload.get('research_diagnostics', {}).get('date_end', '未提供')} · "
            f"执行口径：{metrics.get('execution_policy_label', '下一交易日收盘（离线研究假设）')}"
        )
        diagnostics = payload.get("research_diagnostics", {})
        if isinstance(diagnostics, dict):
            quality = diagnostics.get("data_quality", {})
            quality_status = quality.get("status", "未知") if isinstance(quality, dict) else "未知"
            st.dataframe(pd.DataFrame([
                {"研究检查": "数据质量", "结果": quality_status},
                {"研究检查": "预热期", "结果": f"{int(diagnostics.get('warmup_bars', 0) or 0)} 根"},
                {"研究检查": "信号覆盖率", "结果": f"{float(diagnostics.get('signal_coverage', 0.0) or 0.0):.2%}"},
                {"研究检查": "研究限制", "结果": "；".join(limitations)},
            ]), width="stretch", hide_index=True)
    with curve_tab:
        archived_curve = performance.get("curve", [])
        curve = pd.DataFrame(archived_curve)
        if curve.empty:
            st.info("当前结果没有可展示的净值曲线。")
        else:
            curve["trade_date"] = pd.to_datetime(curve.pop("date"))
            curve["equity"] = curve.pop("nav")
            curve["benchmark_equity"] = curve.pop("benchmark_nav")
            curve["drawdown"] = pd.to_numeric(curve.get("drawdown"), errors="coerce")
            st.plotly_chart(build_performance_chart(curve, nav="equity", benchmark="benchmark_equity",
                revision=f"strategy-{state.run_id}"), width="stretch", config=CHART_CONFIG,
                key=f"explicit-performance-{state.run_id}")
            def _explain_141():
                st.write('净值已扣设定成本；灰线为同标的买入持有，回撤相对策略历史峰值。拖动框选缩放，双击复位，点击图例显隐。')
            help_link('图表与计算说明', _explain_141, key='research_workspace_help_141')
        availability = tearsheet_availability(archived_curve)
        monthly = monthly_returns(archived_curve)
        histogram = return_histogram(archived_curve, bins=31)
        st.caption('月度收益 · 含交易成本 · 由归档逐日收益连乘')
        if not availability['monthly']:
            st.info('有效月份不足 3 个，暂不展示月度收益热力图。')
        else:
            values = monthly.to_numpy(dtype=float)
            extent = float(np.nanmax(np.abs(values))) or 1.0
            text = [["" if pd.isna(value) else f"{value:.2%}" for value in row] for row in values]
            months = [f'{month}月' for month in range(1, 13)] + ['全年']
            figure = go.Figure(go.Heatmap(
                z=values, x=months, y=[str(year) for year in monthly.index],
                text=text, texttemplate='%{text}',
                textfont=dict(size=11, color=COLOR_TOKENS['text']),
                colorscale=_tearsheet_colorscale(), zmin=-extent, zmax=extent,
                xgap=2, ygap=2, showscale=False, hoverongaps=False,
                hovertemplate='%{y}年 · %{x}<br>收益 %{text}<extra></extra>',
            ))
            style_chart(figure, height=max(168, len(monthly) * 26 + 72), revision=f'monthly-{state.run_id}')
            figure.update_layout(margin=dict(l=58, r=12, t=12, b=40))
            figure.update_xaxes(type='category', tickmode='array', tickvals=months,
                                tickangle=0, tickfont=dict(size=11), fixedrange=True)
            figure.update_yaxes(type='category', tickmode='array', tickvals=figure.data[0].y,
                                showgrid=False, fixedrange=True)
            st.caption('空格表示缺测，窄屏可横滑查看全年。')
            with st.container(key='strategy-monthly-grid'):
                st.plotly_chart(figure, width='stretch', config=CHART_CONFIG,
                                key=f'monthly-returns-{state.run_id}')

        st.caption('日收益分布')
        if histogram['samples'] < 60:
            st.info('样本不足 60 个交易日，分布仅作描述')
        else:
            centers = histogram['x']
            colors = [COLOR_TOKENS['down'] if center < 0 else COLOR_TOKENS['up'] for center in centers]
            figure = go.Figure(go.Bar(
                x=centers, y=histogram['count'], marker_color=colors,
                hovertemplate='日收益 %{x:.2%}<br>交易日数 %{y}<extra></extra>',
            ))
            figure.add_vline(x=histogram['var5'], line_dash='dash', line_color=COLOR_TOKENS['warning'])
            st.caption(f"VaR 5% · {histogram['var5']:.2%}（图中虚线）")
            style_chart(figure, height=300, revision=f'histogram-{state.run_id}')
            figure.update_layout(margin=dict(l=66, r=18, t=16, b=60), bargap=.22, barcornerradius=3)
            figure.update_xaxes(title='日收益', tickformat='.1%', nticks=5, tickangle=0)
            figure.update_yaxes(title='交易日数', tickformat='d', rangemode='tozero')
            st.plotly_chart(figure, width='stretch', config=CHART_CONFIG,
                            key=f'daily-return-histogram-{state.run_id}')
    with trades_tab:
        trade_frame = build_strategy_result_trade_frame(details)
        if trade_frame.empty:
            st.info("当前参数和区间没有产生买卖事件。")
        else:
            st.caption("信号 → 订单 → 模拟成交")
            st.dataframe(trade_frame, width="stretch", hide_index=True)
        position_frame = build_strategy_result_position_frame(details)
        with st.expander("现金与持仓快照", expanded=False):
            if position_frame.empty:
                st.info("当前结果没有成交，因此没有现金与持仓快照。")
            else:
                st.dataframe(position_frame, width="stretch", hide_index=True)
    with costs_tab:
        cost_assumption = performance.get("cost_assumption", {})
        cost_assumption = cost_assumption if isinstance(cost_assumption, dict) else {}
        cost_metrics = performance.get("metrics", {})
        cost_metrics = cost_metrics if isinstance(cost_metrics, dict) else {}
        cost_columns = st.columns(3)
        cost_columns[0].metric("单次换手成本", f"{float(cost_assumption.get('transaction_cost', 0.0)):.2%}")
        cost_columns[1].metric("累计成本", f"{float(cost_metrics.get('total_cost', 0.0)):.2%}")
        cost_columns[2].metric("产生成本的交易日", str(int(performance.get("diagnostics", {}).get("cost_rows", 0) or 0)))
        st.caption("成本 = 持仓换手 × 设定费率")
        cost_frame = build_strategy_result_cost_frame(performance)
        if cost_frame.empty:
            st.info("当前结果没有产生成本记录。")
        else:
            for column in ("日收益", "日成本"):
                cost_frame[column] = cost_frame[column].map(lambda value: "—" if pd.isna(value) else f"{float(value):.2%}")
            st.dataframe(cost_frame, width="stretch", hide_index=True)
    with params_tab:
        st.subheader("当前运行参数")
        st.dataframe(pd.DataFrame([{"参数": key, "值": value} for key, value in strategy_params.items()]), width="stretch", hide_index=True)
        sensitivity = pd.DataFrame(payload.get("sensitivity", []))
        if sensitivity.empty:
            st.info("当前结果没有参数敏感性记录。")
        else:
            from .research_charts import build_metric_bars
            if {'scenario_id', 'total_return'}.issubset(sensitivity.columns):
                shown = sensitivity.copy()
                shown['场景'] = shown.scenario_id.map(lambda v: str(v).replace('baseline','基准').replace('transaction-cost-','费率 ').replace('slippage-bps-','滑点（基点） ').replace('parameter-neighbor-','参数邻域 ').replace('neighbor-','邻域 ').replace('fast_window','短期窗口').replace('slow_window','长期窗口').replace('execution-policy-next_day_open','次日开盘执行'))
                st.caption('窄屏可横滑查看完整场景，或展开下方表格。')
                with st.container(key='strategy-sensitivity-grid'):
                    st.plotly_chart(build_metric_bars(shown, category='场景', value='total_return',
                        title='参数与成本场景 · 区间收益', revision=f'sensitivity-{state.run_id}'),
                        width='stretch', config=CHART_CONFIG)
            with st.expander('场景数据明细'):
                st.dataframe(sensitivity, width="stretch", hide_index=True)
    with limits_tab:
        config = payload.get("strategy_config", {})
        config = config if isinstance(config, dict) else {}
        st.subheader("策略规则")
        for rule in config.get("rules", []):
            st.write(f"• {rule}")
        st.dataframe(pd.DataFrame([{"参数": key, "值": value} for key, value in strategy_params.items()]), width="stretch", hide_index=True)
        st.subheader("研究限制")
        for limitation in limitations:
            st.write(f"• {limitation}")
        render_run_audit(payload.get("run_manifest", {}), integrity=payload.get("integrity", {}), public_mode=PUBLIC_MODE)
    with archive_tab:
        archive = payload.get("archive")
        if archive is None:
            st.info("当前结果没有可下载归档。")
        else:
            st.write("归档包含运行口径、数据指纹、策略结果详情和限制说明，可用于本地复核。")
            st.download_button(
                "下载本地策略结果归档",
                data=json.dumps(archive, ensure_ascii=False, indent=2),
                file_name=f"{state.run_id}-strategy-result-archive.json",
                mime="application/json",
                key=f"download-explicit-strategy-archive-{state.run_id}",
            )


def _render_explicit_research_workspace(route_state) -> None:
    """Render strategy/portfolio research behind an explicit run boundary."""
    st.html('''<style>
      [data-testid="stMainBlockContainer"] h1 {font-size:1.7rem;}
      [data-testid="stMainBlockContainer"] h3 {font-size:1.1rem;}
      [data-testid="stMetricValue"] {font-size:1.45rem;overflow-wrap:anywhere;}
      .st-key-strategy-monthly-grid,
      .st-key-strategy-sensitivity-grid {overflow-x:auto;}
      .st-key-strategy-monthly-grid [data-testid="stElementContainer"] {min-width:780px;}
      .st-key-strategy-sensitivity-grid [data-testid="stElementContainer"] {min-width:540px;}
      @media(max-width:640px){[data-testid="stMainBlockContainer"]{padding:2.8rem 1rem 1rem;}}
    </style>''')
    is_portfolio = route_state.active_workspace == "portfolio"
    from portfolio_app.research_audit_view import register_run, render_run_audit
    from portfolio_app.research_dataset import selected_dataset, dataset_metadata, record_context
    if is_portfolio:
        from portfolio_app.portfolio_workspace_view import render_portfolio_workspace

        render_portfolio_workspace(selected_dataset(st.session_state, lambda: read_market_file(SAMPLE_ROOT / "quant_demo_multi_symbol.csv")),
            context_id=route_state.context.context_id, public_mode=PUBLIC_MODE)
        return
    title = "组合研究" if is_portfolio else "策略研究"
    st.title(title)
    settings_column, result_column = st.columns([1, 3.5], gap="large")
    if not PUBLIC_MODE:
        open_factor = st.session_state.pop('_open_factor_strategy', False)
        with settings_column:
            mode = st.radio('研究方式', ['单股模板', '因子选股'], horizontal=True,
                index=1 if open_factor else 0,
                key='explicit_strategy_mode')
        if mode == '因子选股':
            from .factor_rank_strategy_view import render_factor_strategy
            render_factor_strategy(context_id=route_state.context.context_id, public_mode=PUBLIC_MODE,
                settings_column=settings_column, result_column=result_column)
            return

    demo_name = "quant_demo_multi_symbol.csv" if is_portfolio else "quant_demo_single_symbol.csv"
    demo_frame = selected_dataset(st.session_state, lambda: read_market_file(SAMPLE_ROOT / demo_name))
    metadata = dataset_metadata(demo_frame)
    record_context(st.session_state, 'strategy', demo_frame)
    available_symbols = sorted(str(symbol) for symbol in demo_frame["symbol"].dropna().unique())
    strategy_keys = [item.key for item in STRATEGIES]
    strategy_labels = {item.key: item.name for item in STRATEGIES}
    previous = st.session_state.get(f"research_run_state_{route_state.active_workspace}")

    with settings_column:
        st.subheader("研究设置")
        st.caption(f"{metadata['dataset_id']} / {metadata['version']} · {len(demo_frame):,} 行")
        with st.container():
            strategy_key = st.selectbox("策略模板", strategy_keys, format_func=strategy_labels.get,
                index=0, filter_mode=None,
                key=f"explicit_strategy_{route_state.active_workspace}")
        with st.container():
            if is_portfolio:
                symbols = st.multiselect("组合标的", available_symbols, default=available_symbols[:3], key="explicit_portfolio_symbols", filter_mode=None)
            else:
                symbol = st.selectbox("标的", available_symbols,
                    index=0, key="explicit_strategy_symbol", filter_mode=None)
                symbols = [symbol]
        with st.expander('高级设置 · 参数与成本'):
            transaction_cost = st.number_input("单次换手成本", min_value=0.0, max_value=0.02,
                value=0.001,
                step=0.0005, format="%.4f", key=f"explicit_cost_{route_state.active_workspace}",
                help='0.001 表示每次换手扣除 0.1%，即 10 个基点。')

            strategy = next(item for item in STRATEGIES if item.key == strategy_key)
            strategy_params: dict[str, object] = {}
            parameter_columns = [st.container() for _ in strategy.parameters]
            for column, parameter in zip(parameter_columns, strategy.parameters):
                with column:
                    key = str(parameter["key"])
                    if parameter["type"] == "int":
                        strategy_params[key] = st.number_input(
                            str(parameter["label"]),
                            min_value=int(parameter["min"]),
                            max_value=int(parameter["max"]),
                            value=int(parameter["default"]),
                            step=int(parameter["step"]),
                            key=f"explicit_{route_state.active_workspace}_{key}",
                        )
                    else:
                        strategy_params[key] = st.number_input(
                            str(parameter["label"]),
                            min_value=float(parameter["min"]),
                            max_value=float(parameter["max"]),
                            value=float(parameter["default"]),
                            step=float(parameter["step"]),
                            key=f"explicit_{route_state.active_workspace}_{key}",
                        )
        st.caption("可直接使用默认参数运行；需要调整时展开高级设置。")
        start = st.button("运行研究", type="primary", key=f"run_explicit_{route_state.active_workspace}", width="stretch")
    result_area = result_column.container()
    try:
        normalize_strategy_params(strategy_key, strategy_params)
    except ValueError as exc:
        show_safe_error(exc, operation='configuration')
        return

    if not symbols:
        st.warning("请至少选择一个标的后再运行研究。")
        return
    draft = draft_payload(
        context_id=route_state.context.context_id,
        workspace=route_state.active_workspace,
        dataset_id=metadata['dataset_id'],
        symbols=symbols,
        as_of=str(route_state.context.as_of),
        strategy_key=strategy_key,
        strategy_params=strategy_params,
        analysis_mode="portfolio" if is_portfolio else "single",
        transaction_cost=float(transaction_cost),
    )
    draft['input_revision'] = build_data_fingerprint(demo_frame.loc[demo_frame.symbol.isin(symbols)])
    state = sync_draft(previous, draft)
    st.session_state[f"research_run_state_{route_state.active_workspace}"] = state

    status_labels = {
        RunStatus.DRAFT: format_research_status("draft"),
        RunStatus.STALE: format_research_status("stale"),
        RunStatus.RUNNING: format_research_status("running", phase="queued"),
        RunStatus.RESULT: format_research_status("succeeded"),
        RunStatus.FAILED: format_research_status("failed", recoverable=state.last_success is not None),
    }
    def compute(token) -> dict[str, object]:
        if is_portfolio:
            frames = {code: demo_frame.loc[demo_frame["symbol"].eq(code)].copy() for code in symbols}
            weights = {code: 1.0 / len(frames) for code in frames}
            research = run_portfolio_research(
                frames,
                strategy_key=strategy_key,
                target_weights=weights,
                cash_weight=0.0,
                params=strategy_params,
                transaction_cost=float(transaction_cost), token=token,
            )
            metrics = research.diagnostics["metrics"]
        else:
            selected = demo_frame.loc[demo_frame["symbol"].eq(symbols[0])].copy()
            research = run_single_stock_research(
                selected,
                strategy_key=strategy_key,
                params=strategy_params,
                transaction_cost=float(transaction_cost), token=token,
            )
            metrics = research.metrics
        if is_portfolio:
            result_payload = None
        else:
            performance = build_single_stock_performance(
                research.frame,
                transaction_cost=float(transaction_cost),
            )
            details = build_strategy_result_details(
                research.trade_events,
                initial_cash=100_000.0,
            )
            limitations = [
                "离线历史研究模拟，不代表实时行情或真实成交",
                "不连接 QMT、券商、账户或实盘提交系统",
                "初始资金和成交数量为展示口径，不是账户资产记录",
            ]
            sensitivity_records = build_single_stock_sensitivity_report(
                selected,
                strategy_key,
                params=strategy_params,
                transaction_cost=float(transaction_cost),
                transaction_costs=(0.0, float(transaction_cost), min(0.02, float(transaction_cost) * 2)),
                slippage_bps=(0.0, 5.0, 10.0),
                execution_policies=("next_day_close", "next_day_open"),
                start_date=selected["trade_date"].min(),
                end_date=selected["trade_date"].max(),
            ).to_dict("records")
            archive = create_strategy_archive(
                strategy={"strategy_id": strategy_key, "config": research.strategy_config},
                dataset={
                    "dataset_id": metadata['dataset_id'],
                    "data_version": metadata['version'],
                    "symbol": str(symbols[0]),
                    "rows": int(len(selected)),
                    "coverage_start": str(selected["trade_date"].min().date()),
                    "coverage_end": str(selected["trade_date"].max().date()),
                    "content_hash": build_data_fingerprint(selected),
                },
                execution={
                    "mode": "offline_research_simulation",
                    "execution_lag_days": int(research.strategy_config["execution_lag_days"]),
                    "execution_policy": str(research.strategy_config["execution_policy"]),
                    "transaction_cost": float(transaction_cost),
                    "slippage_bps": 0.0,
                    "initial_cash": 100_000.0,
                },
                result={
                    "performance": performance,
                    "details": details,
                    "sensitivity": sensitivity_records,
                },
                limitations=limitations,
            )
            result_payload = build_strategy_result_payload(
                metrics=metrics,
                performance=performance,
                details=details,
                strategy_config=research.strategy_config,
                research_diagnostics=research.diagnostics,
                run_manifest=research.diagnostics["run_manifest"],
                integrity=research.diagnostics["integrity"],
                limitations=limitations,
                sensitivity=sensitivity_records,
            )
            result_payload["archive"] = archive
        return {
            "data_mode": "seeded_demo" if metadata['source_kind'] == 'synthetic' else metadata['source_kind'],
            "workspace": route_state.active_workspace,
            "strategy_key": strategy_key,
            "symbols": tuple(symbols),
            "metrics": {key: float(value) for key, value in metrics.items() if isinstance(value, (int, float))},
            'run_manifest': research.diagnostics['run_manifest'],
            'integrity': research.diagnostics['integrity'],
            'result_payload': result_payload,
        }

    from portfolio_app.research_task_view import background_run, previous_run_view
    state = background_run(state, compute, workspace="strategy", start=start, public_mode=PUBLIC_MODE)
    st.session_state[f"research_run_state_{route_state.active_workspace}"] = state

    with result_area:
        # Render the status after the task coordinator has accepted a submission or
        # delivered a terminal result, so RESULT is never shown as RUNNING.
        st.caption(status_labels[state.status])
        if state.last_success is not None and state.status in {RunStatus.STALE, RunStatus.FAILED}:
            st.caption(f"上次成功结果保留：{state.last_success_run_id}；当前配置不会混用该结果。")

        state = previous_run_view(state, workspace='strategy')
        if state.status is RunStatus.RESULT and state.result:
            result = state.result
            metrics = result.get("metrics", {})
            register_run(run_id=state.run_id, label='单股策略', manifest=result['run_manifest'],
                         metrics=metrics, public_mode=PUBLIC_MODE)
            result_payload = result.get("result_payload")
            if isinstance(result_payload, dict):
                _render_single_strategy_result_payload(
                    result_payload,
                    state=state,
                    strategy=strategy,
                    strategy_params=strategy_params,
                    is_current=st.session_state[f"research_run_state_{route_state.active_workspace}"].status is RunStatus.RESULT,
                )
            else:
                st.warning("该运行结果缺少新的分层展示载荷，请重新运行当前配置后查看完整结果。")
                st.subheader("当前运行结果")
                st.json(metrics)
            with st.expander('固定参数样本外验证', expanded=st.session_state.get('_validation_open', False)):
                if st.session_state[f"research_run_state_{route_state.active_workspace}"].status is not RunStatus.RESULT:
                    st.info('正在查看旧结果；请重新运行当前配置后再做样本外验证。')
                    return
                validation_start = st.button('检查样本外稳健性', key='locked_validation_run')
                if validation_start:
                    st.session_state['_validation_open'] = True
                from portfolio_app.validation import locked_validation_report
                from portfolio_app.research_task_view import background_task
                def validate(token):
                    return locked_validation_report(
                        demo_frame.loc[demo_frame.symbol.eq(symbols[0])], strategy_key,
                        params=strategy_params, transaction_cost=float(transaction_cost), token=token)
                validation_task, report = background_task(workspace='strategy-validation',
                    identity=state.draft_fingerprint, compute=validate, start=validation_start, public_mode=PUBLIC_MODE)
                if report is not None:
                    st.session_state['locked_validation_result'] = (state.run_id, report)
                saved = st.session_state.get('locked_validation_result')
                if saved and saved[0] == state.run_id:
                    report = saved[1]
                    from portfolio_app.result_presentations import render_validation_results
                    render_validation_results(report)
        elif state.status is RunStatus.FAILED:
            st.error(f"本次研究失败：{state.error}")
        else:
            st.html('<div class="quant-empty"><strong>查看策略表现</strong>'
                '选择标的与策略，点击“运行研究”。</div>')

