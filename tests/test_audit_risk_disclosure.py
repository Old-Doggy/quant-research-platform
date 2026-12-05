import pytest
from fastapi.testclient import TestClient

from api.main import app
from web_fixtures import seed_portfolio_store, seed_store


@pytest.mark.parametrize(('seed', 'run_id', 'first_day'), [
    (seed_store, 'run-full-demo', '首日 0 收益计入'),
    (seed_portfolio_store, 'run-portfolio-demo', '首日收益为 0 时剔除'),
])
def test_archived_risk_sampling_is_disclosed_in_view_and_report(tmp_path, monkeypatch, seed, run_id, first_day):
    store = seed(tmp_path, monkeypatch)
    before = store.get(run_id)['result']
    with TestClient(app) as client:
        view_response = client.get(f'/api/runs/{run_id}/view')
        report = client.get(f'/api/runs/{run_id}/report.html')
    assert view_response.status_code == report.status_code == 200
    view = view_response.json()
    note = next(line for line in view['limitations'] if 'ddof=0' in line)
    assert all(term in note for term in ('252 交易日', 'rf=0', first_day))
    assert note in report.text
    assert store.get(run_id)['result'] == before
