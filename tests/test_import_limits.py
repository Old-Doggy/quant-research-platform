from io import BytesIO

import pandas as pd
import pytest

from public_workbench.data import read_uploaded_frame
from portfolio_app.data_catalog import preview_market_import
from portfolio_app.workspace_dependencies import bind_workspace_dependencies


def test_public_csv_reads_only_one_row_over_limit(monkeypatch):
    seen = {}
    def read(source, **kwargs):
        seen.update(kwargs)
        return pd.DataFrame({'x': range(20001)})
    monkeypatch.setattr(pd, 'read_csv', read)
    source = BytesIO(b'x\n1\n')
    source.name = 'large.csv'
    with pytest.raises(ValueError):
        read_uploaded_frame(source)
    assert seen['nrows'] == 20001


def test_local_csv_limit_preserves_stream_and_reports_safe_failure(monkeypatch):
    monkeypatch.setattr(pd, 'read_csv', lambda *a, **k: pd.DataFrame({'x':range(150001)}))
    source = BytesIO(b'x\n1\n')
    source.name = 'large.csv'
    source.seek(2)
    result = preview_market_import(source)
    assert not result['can_import']
    assert source.tell() == 2


def test_parquet_row_limit_checked_before_dataframe_allocation(monkeypatch):
    import pyarrow.parquet as pq
    from types import SimpleNamespace
    monkeypatch.setattr(pq, 'ParquetFile', lambda source: SimpleNamespace(metadata=SimpleNamespace(
        num_rows=20001, num_columns=6)))
    monkeypatch.setattr(pd, 'read_parquet', lambda *a, **k: pytest.fail('allocated oversized parquet'))
    source = BytesIO(b'PAR1fake')
    source.name = 'large.parquet'
    with pytest.raises(ValueError, match='limits'):
        read_uploaded_frame(source)


def test_workspace_bridge_validates_before_mutating_namespace():
    target = {'existing':1}
    with pytest.raises(ValueError, match='dependencies'):
        bind_workspace_dependencies(target, {'ok':2}, ['ok','missing'])
    assert target == {'existing':1}


def test_task_journal_respects_configured_state_directory(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv('PORTFOLIO_STATE_DIR', str(tmp_path))
    app = AppTest.from_string('''
from portfolio_app.research_task_view import session_runner
import streamlit as st
runner = session_runner(public_mode=False)
st.session_state['journal_path'] = str(runner.journal.path)
''').run()
    assert not app.exception
    assert app.session_state['journal_path'] == str(tmp_path / 'workbench_tasks' / 'tasks.sqlite')
