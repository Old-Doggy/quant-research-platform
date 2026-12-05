from html.parser import HTMLParser
import json
import re

from fastapi.testclient import TestClient
import pytest

from api.main import app
from api.routers import runs
from web_fixtures import seed_factor_store, seed_portfolio_store, seed_store


class ReportDocument(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.resources = []
        self.figures = []
        self.in_figure = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        self.resources.extend(value for key, value in attrs if key in {'src', 'href', 'srcset'})
        self.in_figure = tag == 'script' and 'data-figure' in fields

    def handle_data(self, data):
        if self.in_figure:
            self.figures.append(json.loads(data))

    def handle_endtag(self, tag):
        if tag == 'script':
            self.in_figure = False


@pytest.mark.parametrize(('seed', 'run_id', 'kind', 'rows'), [
    (seed_store, 'run-full-demo', 'strategy', [10]),
    (seed_factor_store, 'run-factor-demo', 'factor', [10]),
    (seed_portfolio_store, 'run-portfolio-demo', 'portfolio', [10, 2]),
])
def test_offline_reports_match_disclosed_view(tmp_path, monkeypatch, seed, run_id, kind, rows):
    store = seed(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    with TestClient(app) as client:
        response = client.get(f'/api/runs/{run_id}/report.html')
        assert response.status_code == 200
        assert response.headers['content-type'] == 'text/html; charset=utf-8'
        assert f'filename="{kind}-{run_id}-' in response.headers['content-disposition']
        assert len(response.content) > 4_000_000
        document = ReportDocument(response.text)
        assert document.resources == []
        view = client.get(f'/api/runs/{run_id}/view').json()
        assert len(document.figures) == 5
        assert document.figures == [view['primary_chart']['figure'], *(item['figure'] for item in view['evidence'] if item.get('report', True))]
        assert response.text.count('class="metric"') == 6
        assert [table.count('<tr>') for table in re.findall(r'<tbody>(.*?)</tbody>', response.text)] == rows
        provenance = response.text.partition('aria-label="报告溯源"')[2].partition('</section>')[0]
        assert 'public_redacted' in provenance
        for item in store.get(run_id)['artifacts']['items']:
            assert item['sha256'] not in provenance
        assert re.search(r'[A-Za-z]:[\\/]|/(?:home|Users|tmp)/', provenance) is None


def test_report_errors_and_local_provenance(tmp_path, monkeypatch):
    store = seed_store(tmp_path, monkeypatch)
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    assert store.save('unsupported', kind='unsupported', payload={})
    with TestClient(app) as client:
        root = '/api/runs'
        assert client.get(root + '/missing/report.html').json()['error']['code'] == 'RUN_NOT_FOUND'
        assert client.get(root + '/unsupported/report.html').status_code == 422
        report = client.get(root + '/run-full-demo/report.html').text
        artifact = store.get('run-full-demo')['artifacts']['items'][0]
        assert artifact['sha256'] in report
        assert '相对路径' not in report

        def missing_bundle():
            raise FileNotFoundError

        monkeypatch.setattr(runs, 'plotly_source', missing_bundle)
        response = client.get(root + '/run-full-demo/report.html')
        assert response.status_code == 503
        assert response.json()['error']['code'] == 'PLOTLY_UNAVAILABLE'


def test_offline_decay_report_adds_only_the_decay_figure(tmp_path, monkeypatch):
    store = seed_factor_store(tmp_path, monkeypatch)
    source = store.get('run-factor-demo')
    payload = source['result']
    ic_rows = payload['analysis']['ic_series']
    ic_rows[-1]['ic'] = 0.314349276974416
    ic_rows[-2]['ic'] = None
    payload['ic_decay'] = {
        'horizons': [1, 5, 10, 20],
        'rows': [{'horizon': 5, 'valid_sessions': 50, 'ic_mean': .1}],
        'note': '重叠前瞻标签仅作描述。',
    }
    assert store.save('factor-decay', kind='factor', payload=payload, context=source['context'])
    client = TestClient(app)
    response = client.get('/api/runs/factor-decay/report.html')
    assert response.status_code == 200
    document = ReportDocument(response.text)
    assert document.resources == []
    assert len(document.figures) == 6
    view = client.get('/api/runs/factor-decay/view').json()
    decay = next(item for item in view['evidence'] if item['id'] == 'ic_decay')
    assert document.figures[-1] == decay['figure']
    assert document.figures[-1]['data'][0]['x'] == [5]
    ic_table = response.text.partition('<h3>IC 明细</h3>')[2].partition('</table>')[0]
    assert '<td>0.3143</td>' in ic_table
    assert '0.314349276974416' not in ic_table
    assert '<td>—</td>' in ic_table
