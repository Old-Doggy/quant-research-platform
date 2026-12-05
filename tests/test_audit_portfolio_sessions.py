from api.services.portfolio_view import build_portfolio_view
from web_fixtures import seed_portfolio_store


def test_portfolio_execution_discloses_common_sessions(tmp_path, monkeypatch):
    run = seed_portfolio_store(tmp_path, monkeypatch).get('run-portfolio-demo')
    result = run['result']
    view = build_portfolio_view(run, result, run['manifest'], run['artifacts'])
    sessions = result['baseline']['inputs']['sessions']
    assert view['provenance']['执行口径'] == '下一共同观测日'
    assert view['provenance']['共同观测日数'] == len(sessions)
    assert any('下一共同观测日' in line for line in view['limitations'])
    assert view['verdict'][0]['value'] == result['baseline']['metrics']['total_return']
