from api.services.portfolio_view import build_portfolio_view
from web_fixtures import seed_portfolio_store


def test_portfolio_fee_evidence_discloses_model_scope(tmp_path, monkeypatch):
    run = seed_portfolio_store(tmp_path, monkeypatch).get('run-portfolio-demo')
    result = run['result']
    view = build_portfolio_view(run, result, run['manifest'], run['artifacts'])
    fees = next(item for item in view['evidence'] if item['id'] == 'risk')
    assert '模型费用：佣金 10bp / 滑点 0bp，未含印花税与最低佣金' in fees['conclusion']
    assert view['verdict'][3]['compare']['value'] == result['baseline']['metrics']['total_cost']
