from __future__ import annotations
from portfolio_app.research_help import help_link

import hashlib
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from portfolio_app.indicators import INDICATOR_REGISTRY
from portfolio_app.workbench_theme import apply_workbench_theme, render_sidebar_brand
from portfolio_app.research_charts import build_performance_chart, build_ic_chart, build_metric_bars, CHART_CONFIG
from .chart import build_chart_payload, render_chart_html
from .data import generate_demo_frame, read_uploaded_frame, single_symbol
from .factors import FACTORS, run_factor_demo
from .strategies import STRATEGIES, run_strategy_demo


def validate_public_query(query) -> None:
    if any(key not in {"workspace"} for key in query):
        raise ValueError("Public mode does not accept file paths or capability overrides")
    if "workspace" in query and query["workspace"] not in {"watch", "strategy", "factor"}:
        raise ValueError("Unknown public workspace")


def _frame():
    source = st.sidebar.radio("数据来源", ["合成演示", "上传文件"])
    if source == "合成演示":
        st.caption("合成数据 · 6 个标的 × 300 个交易日")
        return generate_demo_frame(rows=300, symbols=6)
    upload = st.sidebar.file_uploader("上传 CSV / Excel / Parquet", type=["csv", "xlsx", "xls", "parquet", "pq"])
    st.sidebar.caption("最多 10 MiB、20,000 行、100 个标的；仅读取你上传的文件内容。")
    if upload is None:
        st.info("请上传日线行情文件。字段：trade_date、symbol、open、high、low、close；可选 vol、amount、roe、pb。")
        return None
    try:
        return read_uploaded_frame(upload)
    except Exception:
        st.error("文件未通过验证。请检查格式、日期、价格关系和重复行情；错误详情不会回显文件内容。")
        return None


def _watch(frame):
    st.subheader("个股看盘")
    left, right = st.columns([2, 1])
    symbol = left.selectbox("标的", sorted(frame["symbol"].unique()), filter_mode=None)
    period = right.selectbox("周期", ["1d", "1w", "1m"], format_func={"1d": "日线", "1w": "周线", "1m": "月线"}.get, filter_mode=None)
    selections = st.multiselect("技术指标", list(INDICATOR_REGISTRY), default=["MA", "MACD"], max_selections=4, filter_mode=None)
    data = single_symbol(frame, symbol)
    last = data.iloc[-1]
    columns = st.columns(4)
    for column, label, value in zip(columns, ["收盘", "开盘", "最高", "最低"], [last.close, last.open, last.high, last.low]):
        column.metric(label, f"{value:,.2f}")
    payload = build_chart_payload(data, period=period, indicator_config=[{"key": key} for key in selections])
    panel_count = sum(item.get('pane') == 'panel' for item in payload['indicators'])
    chart_height = max(660, 440 + 150 * panel_count)
    components.html(render_chart_html(payload, height=chart_height - 10), height=chart_height, scrolling=False)
    st.caption(f"{payload['bounds']['start']} → {payload['bounds']['end']} · 共 {len(payload['bars'])} 根 K 线；缩放限制在当前数据范围。周/月末尾可能是不完整周期。")
    with st.expander("查看最近 20 条行情"):
        st.dataframe(data.tail(20), hide_index=True, width="stretch")


def _strategy(frame):
    st.subheader("公开模板回测")
    settings, results = st.columns([1, 3.5], gap='large')
    with settings, st.form("strategy_run"):
        symbol = st.selectbox("回测标的", sorted(frame["symbol"].unique()), filter_mode=None)
        strategy = st.selectbox("公开模板", list(STRATEGIES), format_func=STRATEGIES.get, filter_mode=None)
        with st.expander("高级设置 · 交易成本与成交"):
            cost = st.number_input("单边交易成本（基点）", 0.0, 100.0, 10.0, 1.0)
            slippage = st.number_input("滑点（基点）", 0.0, 100.0, 0.0, 1.0)
            policy = st.selectbox("离线执行假设", ["next_day_close", "next_day_open"], format_func={"next_day_close": "信号次日收盘", "next_day_open": "信号次日开盘"}.get, filter_mode=None)
        submitted = st.form_submit_button("运行回测", type="primary")
    if submitted:
        try:
            st.session_state["strategy_result"] = run_strategy_demo(frame, strategy, symbol=symbol,
                transaction_cost=cost / 10000, slippage_bps=slippage, execution_policy=policy)
        except ValueError:
            st.warning("该模板无法使用当前数据运行。质量动量需要 roe 和 pb，缺失基本面不会自动补造。")
    with results:
        _strategy_result()


def _strategy_result():
    result = st.session_state.get("strategy_result")
    if not result:
        st.info("选择标的、模板和成本后，点击运行。")
        return
    st.caption(f"已完成结果 · {result['strategy']['name']} · {result['strategy']['execution']} · {result['mode']}；修改草案后需重新运行。")
    columns = st.columns(3)
    for column, label, key in zip(columns, ["累计收益", "最大回撤", "累计成本扣减（逐期相加）"], ["total_return", "max_drawdown", "cost_drag_sum"]):
        column.metric(label, f"{result['metrics'][key]:.2%}")
    series = pd.DataFrame(result["series"])
    series['trade_date'] = pd.to_datetime(series['trade_date'])
    st.plotly_chart(build_performance_chart(series, nav='equity', benchmark='benchmark_equity',
        revision='public-strategy'), width='stretch', config=CHART_CONFIG)
    def _explain_94():
        st.write("净值已扣交易费用与滑点。灰线为同标的买入持有，买卖事件为历史离线模拟。")
    help_link('数据与方法', _explain_94, key='app_help_94')
    with st.expander('买卖事件与模拟成交'):
        st.dataframe(pd.DataFrame(result["events"]), hide_index=True, width="stretch")


def _factor(frame):
    st.subheader("横截面因子诊断")
    settings, results = st.columns([1, 3.5], gap='large')
    with settings, st.form("factor_run"):
        factor = st.selectbox("基础因子", list(FACTORS), format_func=FACTORS.get, filter_mode=None)
        horizon = st.selectbox("观察未来几天", [1, 5, 20], index=1, filter_mode=None, help="比较今天因子排名与未来这些交易日的收益排名。")
        submitted = st.form_submit_button("计算因子诊断", type="primary")
    if submitted:
        try:
            st.session_state["factor_result"] = run_factor_demo(frame, factor, horizon=horizon)
        except ValueError:
            st.warning("所选因子缺少必要行情字段或数据不满足计算条件，请检查 vol、amount 等输入。")
    with results:
        _factor_result()


def _factor_result():
    result = st.session_state.get("factor_result")
    if not result:
        st.info("选择因子与收益跨度后，点击计算。单标的数据不会显示横截面 IC。")
        return
    st.caption(f"已完成结果 · {result['factor']} · {result['rows']} 条观测 · {result['mode']}；修改草案后需重新计算。")
    st.metric("平均每日 Rank IC", "样本不足" if result["ic"] is None else f"{result['ic']:.3f}")
    st.caption("IC 衡量同一天各标的因子排序与未来收益排序的关联；正值表示方向一致。")
    daily = pd.DataFrame(result["ic_series"])
    daily['trade_date'] = pd.to_datetime(daily['trade_date'])
    st.plotly_chart(build_ic_chart(daily, revision='public-ic'), width='stretch', config=CHART_CONFIG)
    st.caption('蓝线为20日均值；点击“每日 Rank IC”图例查看原始散点。')
    groups = pd.DataFrame(result["groups"])
    if not groups.empty:
        groups['分组'] = groups['quantile'].map(lambda value: f'第 {value} 组')
        st.plotly_chart(build_metric_bars(groups, category='分组', value='mean_forward_return',
            title='分组未来收益均值', revision='public-groups'), width='stretch', config=CHART_CONFIG)
        st.caption("分组1为低因子组，分组2为高因子组；横条表示等日期权重的未来收益均值。")
    for limitation in result["limitations"]:
        st.caption(limitation)


def main():
    st.set_page_config(page_title="量化研究 · 公开演示", page_icon="📈", layout="wide")
    try:
        validate_public_query(st.query_params)
    except ValueError:
        st.error("公共模式不接受路径、权限切换或未知入口参数，请移除地址中的参数后重试。")
        st.stop()
    apply_workbench_theme()
    with st.sidebar:
        render_sidebar_brand()
    pages = {"个股看盘": _watch, "策略回测": _strategy, "因子研究": _factor}
    page = st.sidebar.radio("研究工作区", list(pages), width="stretch")
    st.title("量化研究工作台 · 公开演示")
    st.caption("Public Research Workbench · 离线研究 / Synthetic data · 不含实时行情与交易连接")
    frame = _frame()
    if frame is None:
        return
    fingerprint = hashlib.sha256(pd.util.hash_pandas_object(frame, index=True).values.tobytes()).hexdigest()
    if st.session_state.get("input_digest") != fingerprint:
        st.session_state.pop("strategy_result", None)
        st.session_state.pop("factor_result", None)
        st.session_state["input_digest"] = fingerprint
    pages[page](frame)


if __name__ == "__main__":
    main()
