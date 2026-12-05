from io import BytesIO
import json
import re
from struct import pack
from time import time

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from api.main import app
from api.routers import datasets


CSV = b'trade_date,symbol,open,high,low,close,vol\n20240102,000001.SZ,10,12,9,11,100\n20240103,000001.SZ,11,13,10,12,110\n'
ROOT = '/api/datasets'


@pytest.fixture
def local(tmp_path, monkeypatch):
    for name, subdir in {'PORTFOLIO_STATE_DIR': 'state', 'PORTFOLIO_DATA_IMPORT_DIR': 'imports',
                         'PORTFOLIO_LOCAL_DATA_DIR': 'data', 'PORTFOLIO_WEB_STATE_DIR': 'runs'}.items():
        monkeypatch.setenv(name, str(tmp_path / subdir))
    monkeypatch.setenv('PORTFOLIO_MODE', 'local')
    monkeypatch.delenv('PORTFOLIO_READ_ONLY', raising=False)
    monkeypatch.setattr(datasets, 'FALLBACK_REGISTRY', tmp_path / 'fallback')
    with TestClient(app, base_url='http://127.0.0.1') as client:
        yield client, tmp_path
    assert not (tmp_path / 'data').exists()


def upload(client, name='prices.csv', data=CSV):
    return client.post(ROOT + '/import/preview', files={'file': (name, data)})


def legacy_excel():
    # Small BIFF4 worksheet, written without an Excel writer dependency.
    def record(code, body=b''):
        return pack('<HH', code, len(body)) + body

    result = record(0x0409, pack('<2H', 0x0400, 0x0010)) + record(0x0042, pack('<H', 1252))
    for i, line in enumerate(CSV.decode().splitlines()):
        for j, value in enumerate(line.split(',')):
            cell = pack('<3H', i, j, 0)
            result += (record(0x0203, cell + pack('<d', float(value))) if i and j >= 2
                       else record(0x0204, cell + pack('<H', len(value)) + value.encode()))
    return result + record(0x000A)


@pytest.mark.parametrize('extension', ['csv', 'xlsx', 'xls', 'parquet'])
def test_preview_keeps_registry_unwritten(local, extension):
    client, root = local
    buffer = BytesIO()
    if extension == 'xlsx':
        pd.read_csv(BytesIO(CSV)).to_excel(buffer, index=False, engine='openpyxl')
    elif extension == 'xls':
        buffer.write(legacy_excel())
    elif extension == 'parquet':
        pd.read_csv(BytesIO(CSV)).to_parquet(buffer, index=False)
    response = upload(client, f'prices.{extension}', buffer.getvalue() or CSV)
    assert response.status_code == 200, response.text
    preview = response.json()
    assert re.fullmatch('[0-9a-f]{32}', preview['token'])
    assert preview['can_import'] and preview['quality']['status'] == '通过'
    assert preview['fields'] == ['trade_date', 'ts_code', 'open', 'high', 'low', 'close', 'vol']
    assert [row['close'] for row in preview['rows']] == [11, 12]
    assert preview['symbols'] == ['000001.SZ']
    assert (preview['manifest']['start_date'], preview['manifest']['end_date']) == ('2024-01-02', '2024-01-03')
    assert (root / 'imports' / preview['token'] / f'source.{extension}').is_file()
    assert not (root / 'state').exists()


def test_register_and_activate_keep_immutable_versions(local, monkeypatch):
    client, root = local
    path = ROOT + '/market-fixture'

    def register(data):
        token = upload(client, data=data).json()['token']
        return client.post(ROOT + '/import/register', json={
            'token': token, 'dataset_id': 'market-fixture', 'display_name': '研究样本', 'license_note': '本地使用',
        })

    first = register(CSV)
    assert first.status_code == 201, first.text
    assert first.json()['version'] == 'v001'
    registry = root / 'state' / 'dataset_registry'
    original = registry / 'datasets/market-fixture/v001/source.csv'
    assert original.read_bytes() == CSV
    assert register(CSV).status_code == 409
    second = register(CSV.replace(b',12,110', b',11,110'))
    assert second.json()['version'] == 'v002'
    assert original.read_bytes() == CSV
    versions = client.get(path + '/versions').json()
    assert [item['version'] for item in versions['items']] == ['v002', 'v001']
    assert versions['active_version'] == 'v002'
    assert client.post(path + '/versions/v999/activate', json={}).status_code == 404
    assert client.post(path + '/versions/v001/activate', json={}).json()['active_version'] == 'v001'
    detail = client.get(path).json()
    assert detail['version'] == 'v001' and detail['data_available'] is True
    assert detail['import_preview']['rows'][-1]['close'] == 12
    assert detail['quality']['status'] == '通过' and detail['symbols'] == ['000001.SZ']
    assert str(root) not in json.dumps(detail)
    monkeypatch.setenv('PORTFOLIO_MODE', 'public')
    assert client.get(path).status_code == 404


def test_preview_rejects_extension_traversal_and_large_body(local, monkeypatch):
    from api.routers import data_import

    client, root = local
    assert upload(client, 'prices.exe').status_code == 422
    assert upload(client, '../prices.csv').status_code == 422
    response = client.post(ROOT + '/import/preview', files={'file': ('prices.csv', CSV)},
                           headers={'origin': 'https://example.invalid'})
    assert (response.status_code, response.json()['error']['code']) == (403, 'IMPORT_DISABLED')
    assert client.post(ROOT + '/import/register', json={'token': '../x', 'dataset_id': 'safe',
                       'display_name': 'Sample', 'license_note': 'Local'}).status_code == 422
    monkeypatch.setattr(data_import, 'MAX_UPLOAD_BYTES', 1024)
    assert upload(client, data=b'x' * 1025).status_code == 413
    def chunks():
        yield b'--data\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'
        for _ in range(70):
            yield b'x' * 1024

    response = client.post(ROOT + '/import/preview', content=chunks(),
                           headers={'content-type': 'multipart/form-data; boundary=data'})
    assert response.status_code == 413
    assert not (root / 'state').exists()


def test_bad_content_and_expired_token_cannot_register(local):
    client, root = local
    bad = upload(client, data=CSV + CSV.splitlines()[-1] + b'\n').json()
    assert not bad['can_import'] and bad['quality']['duplicate_key_rows'] == 2
    params = {'dataset_id': 'prices', 'display_name': '样本', 'license_note': '本地使用'}
    assert client.post(ROOT + '/import/register', json={**params, 'token': bad['token']}).status_code == 422
    token = upload(client).json()['token']
    ticket = root / 'imports' / token / 'preview.json'
    saved = json.loads(ticket.read_text(encoding='utf-8'))
    ticket.write_text(json.dumps({**saved, 'expires_at': time() - 1}), encoding='utf-8')
    assert client.post(ROOT + '/import/register', json={**params, 'token': token}).status_code == 410
    assert client.post(ROOT + '/import/register', json={**params, 'token': 'a' * 32}).status_code == 404
    assert not (root / 'state').exists()


def test_normalized_duplicate_cannot_register(local):
    client, _ = local
    source = CSV.replace(b'000001.SZ', b'000001').replace(b'20240103,000001', b'20240102,1')
    result = upload(client, data=source).json()
    assert not result['can_import'] and result['quality']['duplicate_key_rows'] == 1


def test_preview_cleanup_keeps_live_upload_and_registered_original(local):
    client, root = local
    token = upload(client).json()['token']
    output = client.post(ROOT + '/import/register', json={
        'token': token, 'dataset_id': 'archived', 'display_name': '样本', 'license_note': '本地',
    })
    assert output.status_code == 201
    recent = upload(client).json()['token']
    expired = root / 'imports' / token
    ticket = expired / 'preview.json'
    metadata = json.loads(ticket.read_text(encoding='utf-8'))
    ticket.write_text(json.dumps({**metadata, 'expires_at': time() - 1}), encoding='utf-8')
    assert upload(client).status_code == 200
    assert not expired.exists() and (root / 'imports' / recent).is_dir()
    assert (root / 'state/dataset_registry/datasets/archived/v001/source.csv').read_bytes() == CSV


@pytest.mark.parametrize('mode,read_only', [('public', '0'), ('local', '1')])
def test_import_disabled_in_public_and_read_only(local, monkeypatch, mode, read_only):
    client, root = local
    monkeypatch.setenv('PORTFOLIO_MODE', mode)
    monkeypatch.setenv('PORTFOLIO_READ_ONLY', read_only)
    for path, kwargs in (('/import/preview', {'files': {'file': ('prices.csv', CSV)}}),
                         ('/import/register', {'json': {}}), ('/prices/versions/v001/activate', {'json': {}})):
        response = client.post(ROOT + path, **kwargs)
        assert (response.status_code, response.json()['error']['code']) == (403, 'IMPORT_DISABLED')
    assert not (root / 'imports').exists() and not (root / 'state').exists()
