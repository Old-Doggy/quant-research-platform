import re

from fastapi.testclient import TestClient

from api.main import app
from web_fixtures import seed_portfolio_store


def test_offline_portfolio_report_includes_the_archived_sharpe(tmp_path, monkeypatch):
    store = seed_portfolio_store(tmp_path, monkeypatch)
    run = store.get('run-portfolio-demo')
    sharpe = run['result']['baseline']['risk']['sharpe']
    with TestClient(app) as client:
        response = client.get('/api/runs/run-portfolio-demo/report.html')
    assert response.status_code == 200
    conclusion = response.text.split('aria-label="报告结论">', 1)[1].split('</section>', 1)[0]
    assert re.search(rf'夏普\s+{re.escape(f"{sharpe:.2f}")}(?=<)', conclusion)
