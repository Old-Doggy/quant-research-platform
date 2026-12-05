"""Local upload preview, registration and version selection."""
from hashlib import file_digest
import json
from pathlib import PureWindowsPath
import shutil
from time import time
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from api.routers.datasets import registry_records
from api.services import dataset_imports as imports
from portfolio_app.capability_mode import CapabilityMode, InvalidCapabilityMode, resolve_capability_mode
from portfolio_app.data_catalog import preview_market_import
from portfolio_app.data_center import DataCenter
from portfolio_app.dataset_registry import preview_dataset_update
from portfolio_app.market_update.storage import MarketStorage, UpdateBusy, atomic_json
from portfolio_app.state_paths import state_root


router = APIRouter(prefix='/api/datasets')
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
WINDOWS_RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{prefix}{index}' for prefix in ('COM', 'LPT') for index in range(1, 10)}


def error(status, code, message):
    return HTTPException(status, detail={'code': code, 'message': message})


def allow_import(request: Request):
    if not imports.enabled():
        raise error(403, 'IMPORT_DISABLED', '当前模式禁止导入和切换版本。')
    loopback = {'localhost', '127.0.0.1', '::1'}
    try:
        origin = request.headers.get('origin')
        local_request = request.url.hostname in loopback and (not origin or urlsplit(origin).hostname in loopback)
    except ValueError:
        local_request = False
    if not local_request:
        raise error(403, 'IMPORT_DISABLED', '请从本机工作台导入。')


@router.get('/import/status')
def import_status():
    return {'enabled': imports.enabled(), 'max_bytes': MAX_UPLOAD_BYTES}


async def bounded_body(request):
    received = 0
    async for chunk in request.stream():
        received += len(chunk)
        if received > MAX_UPLOAD_BYTES + 64 * 1024:
            raise error(413, 'IMPORT_TOO_LARGE', '文件不能超过 100 MB。')
        yield chunk


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def save_preview(file):
    name = file.filename or ''
    extension = PureWindowsPath(name).suffix.lower()
    if any(char in name for char in ('/', '\\', ':', '\x00')) or len(name) > 255 or extension not in imports.EXTENSIONS:
        raise error(422, 'INVALID_IMPORT_FILE', '请选择 CSV、XLSX、XLS 或 Parquet 文件。')
    if file.size is None or file.size > MAX_UPLOAD_BYTES:
        raise error(413, 'IMPORT_TOO_LARGE', '文件不能超过 100 MB。')
    imports.cleanup_expired()
    token = uuid4().hex
    directory = imports.contained(imports.imports_root() / token)
    directory.mkdir(parents=True, exist_ok=False)
    target = directory / f'source{extension}'
    with target.open('xb') as handle:
        shutil.copyfileobj(file.file, handle, length=1024 * 1024)
    preview = preview_market_import(target, max_file_bytes=MAX_UPLOAD_BYTES)
    frame = preview['frame']
    quality = preview['quality']
    fields = preview['columns']
    view = frame.reindex(columns=fields).head(20)
    if 'trade_date' in view and not view.empty:
        view['trade_date'] = view['trade_date'].dt.strftime('%Y-%m-%d')
    reason = None
    if not preview['can_import']:
        reason = ('日期与标的主键重复，请修正源文件。' if quality.get('duplicate_key_rows') else
                  '请检查文件格式、必需字段、交易日、OHLC 和表格大小。')
    summary = {
        'filename': name, 'fields': fields, 'rows': json.loads(view.to_json(orient='records', date_format='iso')),
        'symbols': sorted(frame['symbol'].unique().tolist()) if 'symbol' in frame else [],
        'quality': quality, 'can_import': preview['can_import'],
        'reason': reason,
        'raw_rows': preview['raw_rows'],
        'manifest': {'start_date': quality.get('start'), 'end_date': quality.get('end'),
                     'row_count': preview['normalised_rows'], 'symbol_count': quality.get('symbols', 0),
                     'quality_status': ('passed' if quality.get('status') == '通过' else
                                        'warning') if preview['can_import'] else 'failed'},
    }
    expires_at = time() + imports.TOKEN_TTL
    atomic_json(directory / 'preview.json', {'extension': extension, 'expires_at': expires_at,
                                             'sha256': digest(target), 'summary': summary})
    return {**summary, 'token': token, 'expires_at': expires_at}


@router.post('/import/preview', dependencies=[Depends(allow_import)])
async def preview(request: Request):
    if not request.headers.get('content-type', '').lower().startswith('multipart/form-data;'):
        raise error(422, 'INVALID_IMPORT_FILE', '请上传一个 multipart 文件。')
    length = request.headers.get('content-length', '')
    if length.isdecimal() and int(length) > MAX_UPLOAD_BYTES + 64 * 1024:
        raise error(413, 'IMPORT_TOO_LARGE', '文件不能超过 100 MB。')
    try:
        form = await MultiPartParser(request.headers, bounded_body(request), max_files=1, max_fields=0).parse()
    except MultiPartException:
        raise error(422, 'INVALID_IMPORT_FILE', '请检查上传格式，并只上传一个文件。') from None
    try:
        file = form.get('file')
        if not isinstance(file, UploadFile):
            raise error(422, 'INVALID_IMPORT_FILE', '请选择一个行情文件。')
        return await run_in_threadpool(save_preview, file)
    except OSError:
        raise error(503, 'IMPORT_STORAGE_UNAVAILABLE', '暂存目录不可用。') from None
    finally:
        await form.close()


class Registration(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    token: str = Field(pattern=r'^[0-9a-f]{32}$')
    dataset_id: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=128)
    license_note: str = Field(min_length=1, max_length=512)


def staged(token):
    try:
        directory = imports.contained(imports.imports_root() / token)
        ticket = imports.read_json(directory / 'preview.json')
        extension = ticket['extension']
        if extension not in imports.EXTENSIONS:
            raise ValueError('invalid extension')
        path = imports.contained(directory / f'source{extension}')
        if time() >= ticket['expires_at']:
            raise error(410, 'IMPORT_EXPIRED', '上传凭证已过期，请重新上传。')
        if ticket['sha256'] != digest(path):
            raise error(409, 'IMPORT_CHANGED', '暂存文件已变化，请重新上传。')
    except (OSError, ValueError, KeyError, TypeError):
        raise error(404, 'IMPORT_NOT_FOUND', '上传凭证不存在，请重新上传。') from None
    return path, ticket


@router.post('/import/register', status_code=201, dependencies=[Depends(allow_import)])
def register(body: Registration):
    dataset_id = body.dataset_id
    if (not imports.DATASET_ID.fullmatch(dataset_id) or dataset_id.endswith('.') or
            dataset_id.split('.')[0].upper() in WINDOWS_RESERVED or dataset_id.lower() in {'local-daily', 'seeded-demo', 'import'}):
        raise error(422, 'INVALID_DATASET_ID', '数据集 ID 须为字母或数字开头，且为有效的本地标识。')
    source, ticket = staged(body.token)
    summary = ticket['summary']
    if not summary['can_import']:
        raise error(422, 'IMPORT_QUALITY_BLOCKED', summary['reason'])
    try:
        imports.cleanup_expired(keep=body.token)
        root = imports.registry_root()
        center = DataCenter(root)
        manifest = imports.upload_manifest(summary, dataset_id, body.display_name, body.license_note)
        with MarketStorage(root / 'datasets', imports.contained(root / '.locks')).lock(recover=False):
            imports.contained(root / 'index.json')
            if any(isinstance(row.get('dataset_id'), str) and row['dataset_id'] != dataset_id
                   and row['dataset_id'].casefold() == dataset_id.casefold() for row in center.catalog()['datasets']
                   if isinstance(row, dict)):
                raise error(409, 'DATASET_VERSION_EXISTS', '已有同名数据集，请使用原有大小写。')
            plan = preview_dataset_update(root, manifest, source)
            target = imports.version_directory(root, dataset_id, plan.proposed_version)
            if plan.status == 'duplicate' or target.exists():
                raise error(409, 'DATASET_VERSION_EXISTS', '已有相同内容或同名版本。')
            target.mkdir(parents=True, exist_ok=False)
            stored = target / source.name
            try:
                shutil.copyfile(source, stored)
                if digest(stored) != ticket['sha256']:
                    raise error(409, 'IMPORT_CHANGED', '暂存文件已变化，请重新上传。')
                atomic_json(target / 'import-preview.json', {'extension': ticket['extension'], 'summary': summary})
                registration = center.register_import(stored, manifest, confirm=True)
            finally:
                if not (target / 'manifest.json').exists():
                    stored.unlink(missing_ok=True)
                    (target / 'import-preview.json').unlink(missing_ok=True)
                    target.rmdir()
            version = registration.proposed_version
    except UpdateBusy:
        raise error(409, 'REGISTRY_BUSY', '登记目录正忙，请重试。') from None
    except (ValueError, OSError):
        raise error(503, 'IMPORT_STORAGE_UNAVAILABLE', '登记目录不可用。') from None
    return {'dataset_id': dataset_id, 'version': version, 'rows': manifest.row_count,
            'symbols': manifest.symbol_count, 'quality': summary['quality'], 'run_links': []}


@router.get('/{dataset_id}/versions')
def versions(dataset_id: str):
    try:
        local_mode = resolve_capability_mode() is CapabilityMode.LOCAL
    except InvalidCapabilityMode:
        local_mode = False
    if not local_mode:
        raise error(403, 'IMPORT_DISABLED', '当前模式禁止访问登记版本。')
    records = [row for row in registry_records() if row.get('dataset_id') == dataset_id
               and isinstance(row.get('manifest'), dict) and isinstance(row.get('version'), str)]
    if not records:
        raise error(404, 'DATASET_NOT_FOUND', '数据集不存在。')
    records.sort(key=lambda row: imports.version_key(row['version']), reverse=True)
    items = [{'version': row['version'], **{key: row['manifest'].get(key) for key in (
        'display_name', 'start_date', 'end_date', 'row_count', 'symbol_count', 'quality_status', 'source_kind', 'generated_at',
    )}} for row in records]
    active = imports.active_versions(state_root() / 'dataset_registry').get(dataset_id)
    default = next((row['version'] for row in items if row['source_kind'] == imports.SOURCE_KIND), items[0]['version'])
    return {'dataset_id': dataset_id, 'items': items,
            'active_version': active if any(row['version'] == active for row in items) else default}


@router.post('/{dataset_id}/versions/{version}/activate', dependencies=[Depends(allow_import)])
def activate(dataset_id: str, version: str):
    if not imports.DATASET_ID.fullmatch(dataset_id) or not imports.VERSION.fullmatch(version):
        raise error(422, 'INVALID_DATASET_VERSION', '数据集或版本格式无效。')
    try:
        root = imports.registry_root()
        with MarketStorage(root / 'datasets', imports.contained(root / '.locks')).lock(recover=False):
            if not any(row.get('dataset_id') == dataset_id and row.get('version') == version for row in registry_records()):
                raise KeyError(version)
            imports.select_active(root, dataset_id, version)
    except KeyError:
        raise error(404, 'DATASET_VERSION_NOT_FOUND', '数据版本不存在。') from None
    except UpdateBusy:
        raise error(409, 'REGISTRY_BUSY', '登记目录正忙，请重试。') from None
    except (ValueError, OSError):
        raise error(503, 'IMPORT_STORAGE_UNAVAILABLE', '登记目录不可用。') from None
    return {'dataset_id': dataset_id, 'active_version': version}
