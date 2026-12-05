from api.services.view_models import build_strategy_view
from web_fixtures import seed_store


def test_strategy_view_reads_archived_sortino(tmp_path, monkeypatch):
    run = seed_store(tmp_path, monkeypatch).get('run-full-demo')
    result = run['result']
    expected = result['result_payload']['performance']['metrics']['sortino']

    def sortino():
        view = build_strategy_view(run, result, run['manifest'], run['artifacts'])
        return view['verdict'][3]['compare']

    assert sortino() == {'label': 'Sortino', 'value': expected, 'format': 'ratio', 'guard': None}
    result['result_payload']['performance']['metrics'].pop('sortino')
    assert sortino()['value'] is None
    assert sortino()['guard']['reason'] == '指标未提供'
