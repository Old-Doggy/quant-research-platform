import json
import re

from fastapi.testclient import TestClient

from api.main import app
from api.routers.showcase import evidence_root
from tests.evidence_fixture import client_with_evidence


def test_public_catalog_and_evidence(monkeypatch, client_with_evidence):
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    with client_with_evidence as client:
        response = client.get('/api/showcase')
        assert response.status_code == 200
        items = response.json()['items']
        assert [item['project_id'] for item in items] == [f'model{i}' for i in range(1, 8)]
        assert [item['evidence_count'] for item in items] == [2, 1, 1, 1, 2, 2, 3]
        assert [item['status'] for item in items] == [
            'validated', 'review_required', 'validated', 'validated_with_limitations',
            'validated', 'review_required', 'validated',
        ]
        for item in items:
            assert item['disclosure'] == 'public_redacted'
            assert item['summary_available'] is True
            response = client.get('/api/showcase/' + item['project_id'])
            assert response.status_code == 200
            detail = response.json()
            assert detail['question'] == item['question']
            assert len(detail['evidence']) == item['evidence_count']
            assert len(detail['claims']) == 1 and detail['claims'][0]['text']
            assert detail['limitations']
            assert detail['method']['data'] and detail['method']['steps']
            assert set(detail['claims'][0]['evidence_ids']) <= {e['id'] for e in detail['evidence']}
            assert all(set(artifact) == {'label', 'available', 'filename', 'size', 'download_url'}
                       for artifact in detail['artifacts'])
            assert item['evidence_series'] == bool(detail['charts'])
            assert len(detail['charts']) <= 2
            if not detail['charts']:
                assert detail['artifacts'] == []
            for artifact in detail['artifacts']:
                assert artifact['available'] is True
                assert artifact['size'] > 0
                assert artifact['download_url'] == (
                    f"/api/showcase/{item['project_id']}/artifacts/{artifact['filename']}")
            text = json.dumps(detail, ensure_ascii=False, allow_nan=False)
            assert not re.search(r'"[^"]*(?:path|params|account|sha256|holdings)[^"]*"\s*:', text, re.I)
            assert not re.search(r'[A-Za-z]:[\\/]|/(?:home|Users|mnt|tmp)/|[a-f\d]{64}', text, re.I)
            assert 'public_evidence/' not in text
            assert 'output/' not in text

        assert [item['project_id'] for item in items if item['evidence_series']] == [
            'model1', 'model3', 'model5', 'model6',
        ]
        model1 = client.get('/api/showcase/model1').json()
        assert model1['charts'][0]['figure']['data'][0]['y'] == [0.1989598274, 0.1254034042]
        assert model1['evidence'][0]['metrics'][0] == {
            'key': 'annual_return', 'label': '年化收益', 'value': 0.1989598274, 'format': 'percent',
            'display': '19.90%',
        }
        model3 = client.get('/api/showcase/model3').json()
        assert [artifact['label'] for artifact in model3['artifacts']] == ['公开摘要', '年度样本外']
        trace = model3['charts'][0]['figure']['data'][0]
        assert trace['x'] == ['2022', '2023', '2024', '2025', '2026*']
        assert trace['y'] == [-0.0640592474, 0.0880615743, 0.2714001566, 0.4095619819, 0.2784321934]
        annual = model3['artifacts'][1]
        download = client.get(annual['download_url'])
        assert download.status_code == 200
        assert download.headers['content-type'] == 'text/csv; charset=utf-8'
        assert download.headers['content-disposition'] == 'attachment; filename="model3_annual_oos.csv"'
        assert len(download.content) == annual['size']
        assert download.content == (evidence_root() / 'public_evidence/model3_annual_oos.csv').read_bytes()
        for name in ('%2e%2e%2fmodel1_summary.csv', '..%5Cmodel1_summary.csv', 'folder%2Fmodel3_summary.csv'):
            invalid = client.get('/api/showcase/model3/artifacts/' + name)
            assert invalid.status_code == 400
            assert invalid.json()['error']['code'] == 'INVALID_ARTIFACT_NAME'
        for path in ('model3/artifacts/model1_summary.csv', 'model2/artifacts/model2_summary.csv'):
            assert client.get('/api/showcase/' + path).json()['error']['code'] == 'ARTIFACT_NOT_FOUND'
        model7 = client.get('/api/showcase/model7').json()
        assert [e['id'] for e in model7['evidence']] == ['selection_validation', 'latest_local_backtest', 'runtime_state']
        assert model7['evidence'][-1]['status'] == 'runtime_only'
        assert model7['evidence'][-1]['metrics'] == []


def test_missing_public_bundle_never_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    app.dependency_overrides[evidence_root] = lambda: tmp_path
    try:
        with TestClient(app) as client:
            items = client.get('/api/showcase').json()['items']
            assert len(items) == 7
            assert all(item['status'] == 'unavailable' and not item['summary_available'] for item in items)
            detail = client.get('/api/showcase/model1').json()
            assert detail['evidence'] == detail['artifacts'] == detail['charts'] == []
            assert client.get('/api/showcase/model1/artifacts/model1_summary.csv').status_code == 404
            assert detail['claims'] == [{'text': '此副本暂无经过审查的公开结果。', 'evidence_ids': []}]
            assert detail['limitations']
            response = client.get('/api/showcase/model8')
            assert response.status_code == 404
            assert response.json()['error']['code'] == 'PROJECT_NOT_FOUND'
    finally:
        app.dependency_overrides.pop(evidence_root, None)
