from streamlit.testing.v1 import AppTest
import pytest

from portfolio_app.research_audit_view import (
    build_run_comparison_differences,
    build_run_comparison_rows,
)


APP = '''
from portfolio_app.data import read_market_file
from portfolio_app.research import run_single_stock_research
from portfolio_app.research_audit_view import (
    build_run_comparison_rows,
    register_run,
    render_run_audit,
    render_run_comparison,
)
import streamlit as st
frame = read_market_file('portfolio_app/sample_data/quant_demo_single_symbol.csv')
public_mode = st.checkbox('public')
cost = st.number_input('cost', value=.001, step=.001)
if st.button('run'):
    result = run_single_stock_research(frame, strategy_key='trend', transaction_cost=cost)
    st.session_state['last_result'] = result
    register_run(run_id=str(cost), label='示例研究', manifest=result.diagnostics['run_manifest'],
                 metrics=result.metrics, public_mode=public_mode)
if 'last_result' in st.session_state:
    render_run_audit(st.session_state['last_result'].diagnostics['run_manifest'],
                     integrity=st.session_state['last_result'].diagnostics['integrity'], public_mode=public_mode)
render_run_comparison(public_mode=public_mode)
'''


def test_build_run_comparison_rows_reports_metric_changes_from_first_run():
    records = {
        "run-a": {"label": "基准", "metrics": {
            "total_return": 0.10, "max_drawdown": -0.08,
            "total_cost": 100.0, "trades": 12, "turnover": 1.4, "sharpe": 1.1,
        }},
        "run-b": {"label": "提高成本", "metrics": {
            "total_return": 0.07, "max_drawdown": -0.10,
            "total_cost": 160.0, "trades": 15, "turnover": 1.8, "sharpe": 0.8,
        }},
    }

    rows = build_run_comparison_rows(records, ["run-a", "run-b"])

    assert rows[0]["基准"] == "是"
    assert rows[0]["区间收益变化"] is None
    assert rows[1]["基准"] == "否"
    assert rows[1]["区间收益变化"] == -0.03
    assert rows[1]["最大回撤变化"] == pytest.approx(-0.02)
    assert rows[1]["累计费用变化"] == 60.0
    assert rows[1]["交易次数变化"] == 3
    assert rows[1]["区间换手变化"] == pytest.approx(0.4)
    assert rows[1]["夏普变化"] == pytest.approx(-0.3)


def test_build_run_comparison_rows_keeps_missing_metrics_as_unknown():
    records = {
        "run-a": {"label": "基准", "metrics": {"total_return": 0.1}},
        "run-b": {"label": "因子", "metrics": {"total_return": 0.2}},
    }

    rows = build_run_comparison_rows(records, ["run-a", "run-b"])

    assert rows[1]["区间收益"] == 0.2
    assert rows[1]["最大回撤"] is None
    assert rows[1]["最大回撤变化"] is None


def test_build_run_comparison_differences_is_readable_and_hides_fingerprints():
    manifest = {
        'basis': {'cost': 'a', 'data': 'same', 'period': {'start': '2024-01-01', 'end': '2024-02-01'},
                  'engine': 'same', 'runtime': 'same', 'label': 'same', 'execution': 'same',
                  'processing': 'same', 'evaluation': 'same', 'universe': 'same'},
        'hashes': {}, 'schema_version': 'run-manifest.v1', 'disclosure': 'private_local',
        'runtime': {'python': '3.12'}, 'checksum': 'bad',
    }
    other = {**manifest, 'basis': {**manifest['basis'], 'cost': 'b'}}
    records = {'a': {'manifest': manifest, 'label': 'A', 'metrics': {}},
               'b': {'manifest': other, 'label': 'B', 'metrics': {}}}

    rows = build_run_comparison_differences(records, ['a', 'b'])

    assert rows
    assert rows[0]['差异项'] == '清单有效性'
    assert rows[0]['状态'] == '不可直接比较'
    assert 'a' not in rows[0]['说明'] and 'b' not in rows[0]['说明']


def test_actual_ui_records_once_and_mixed_cost_blocks_ranking_without_recompute():
    app = AppTest.from_string(APP, default_timeout=60).run()
    app.button[0].click().run()
    assert not app.exception
    assert len(app.session_state['research_manifest_records']) == 1
    app.run()
    assert len(app.session_state['research_manifest_records']) == 1
    app.number_input[0].set_value(.002).run()
    app.button[0].click().run()
    assert not app.exception
    assert len(app.session_state['research_manifest_records']) == 2
    app.multiselect(key='audit_selected_runs').set_value(['0.001', '0.002']).run()
    assert any('禁止直接排名' in item.value for item in app.warning)
    assert any('信息时点未核验' in item.value for item in app.warning)
    assert not any('rank' in table.value.columns for table in app.dataframe)


def test_public_view_cannot_register_or_download_private_manifests():
    app = AppTest.from_string(APP, default_timeout=60).run()
    app.checkbox[0].check().run()
    app.button[0].click().run()
    assert not app.exception
    assert 'research_manifest_records' not in app.session_state
    assert not app.get('download_button')
    assert not app.get('file_uploader')


def test_factor_page_executes_actual_job_and_downloads_local_archive():
    app = AppTest.from_string('''
from portfolio_app.data import read_market_file
from portfolio_app.factor_research_view import render_factor_research
render_factor_research(read_market_file('portfolio_app/sample_data/quant_demo_multi_symbol.csv'), public_mode=False)
''', default_timeout=60).run()
    app.button(key='factor_research_run').click().run()
    import time
    deadline = time.monotonic() + 45
    while app.session_state['_research_runner'].snapshot()['status'] == 'running' and time.monotonic() < deadline:
        time.sleep(.03)
    app.run()
    assert not app.exception
    assert len(app.session_state['research_manifest_records']) == 1
    # The local archive is immediate; methodology/audit downloads open separately.
    assert len(app.get('download_button')) == 1
    previous = app.session_state['factor_research_current'][1]['run_id']
    app.selectbox(key='factor_research_horizon').set_value(10).run()
    assert app.session_state['factor_research_current'][1]['run_id'] == previous
    assert any('配置已改变' in item.value for item in app.info)
    app.button(key='factors_previous_result').click().run()
    assert not app.exception
    assert app.session_state['factor_research_current'][1]['run_id'] == previous
    assert any('仅供查看' in item.value for item in app.warning)
    assert len(app.session_state['research_manifest_records']) == 1
