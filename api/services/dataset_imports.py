"""Local upload storage and immutable registry version metadata."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from shutil import rmtree
from time import time

from portfolio_app.capability_mode import CapabilityMode, InvalidCapabilityMode, resolve_capability_mode
from portfolio_app.contracts import DatasetManifest
from portfolio_app.market_update.storage import atomic_json
from portfolio_app.state_paths import state_root


ROOT = Path(__file__).resolve().parents[2]
EXTENSIONS = {'.csv', '.xlsx', '.xls', '.parquet'}
DATASET_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}')
VERSION = re.compile(r'v[0-9]{3,}')
SOURCE_KIND = 'web_upload'
TOKEN_TTL = 24 * 60 * 60


def enabled():
    try:
        return resolve_capability_mode() is CapabilityMode.LOCAL and os.getenv('PORTFOLIO_READ_ONLY', '').lower().strip() not in {'1', 'true', 'yes', 'on'}
    except InvalidCapabilityMode:
        return False


def protected_root(path):
    path = path.resolve()
    protected = [ROOT / name for name in ('data', '.local_state', 'public_evidence', 'tmp')]
    if configured := os.getenv('PORTFOLIO_LOCAL_DATA_DIR'):
        protected.append(Path(configured).expanduser())
    if any(path.is_relative_to(root.resolve()) for root in protected):
        raise PermissionError('存储目录为只读')
    return path


def imports_root():
    return protected_root(Path(os.getenv('PORTFOLIO_DATA_IMPORT_DIR') or ROOT / 'runtime_io/market_update/imports').expanduser())


def cleanup_expired(*, keep=None, now=None):
    root = imports_root()
    registry = (state_root() / 'dataset_registry').resolve()
    if root.is_relative_to(registry) or registry.is_relative_to(root):
        raise PermissionError('暂存与登记目录必须独立')
    now = time() if now is None else now
    removed = 0
    if not root.is_dir():
        return removed
    for directory in root.iterdir():
        if directory.name == keep or not re.fullmatch(r'[0-9a-f]{32}', directory.name):
            continue
        try:
            if directory.resolve() != directory or not directory.is_dir():
                continue
            ticket = directory / 'preview.json'
            deadline = directory.stat().st_mtime + TOKEN_TTL
            if ticket.is_file() and ticket.resolve() == ticket:
                deadline = float(read_json(ticket)['expires_at'])
            if deadline < now:
                rmtree(directory)
                removed += 1
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return removed


def registry_root():
    root = state_root() / 'dataset_registry'
    if root.resolve() != root:
        raise PermissionError('登记目录存在重定向')
    return protected_root(root)


def contained(path):
    if path.resolve() != path:
        raise ValueError('存储位置存在重定向')
    return path


def read_json(path):
    return json.loads(contained(path).read_text(encoding='utf-8'))


def version_directory(root, dataset_id, version):
    if not DATASET_ID.fullmatch(dataset_id) or not VERSION.fullmatch(version):
        raise ValueError('无效数据集或版本')
    return contained(root / 'datasets' / dataset_id / version)


def version_preview(root, dataset_id, version):
    try:
        directory = version_directory(root, dataset_id, version)
        preview = read_json(directory / 'import-preview.json')
        extension = preview['extension']
        if extension in EXTENSIONS and contained(directory / f'source{extension}').is_file():
            return preview['summary']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def active_versions(root):
    try:
        values = read_json(root / 'active-versions.json')
        return values if isinstance(values, dict) else {}
    except (OSError, ValueError):
        return {}


def version_key(version):
    return (len(version), version)


def select_active(root, dataset_id, version):
    path = root / 'active-versions.json'
    selections = read_json(path) if path.exists() else {}
    selections[dataset_id] = version
    atomic_json(path, selections)


def upload_manifest(summary, dataset_id, display_name, license_note):
    return DatasetManifest(
        dataset_id=dataset_id, display_name=display_name, license_note=license_note,
        source_kind=SOURCE_KIND, frequency='1d', price_mode='unknown', redistribution='restricted',
        required_columns=('trade_date', 'symbol', 'open', 'high', 'low', 'close'),
        optional_columns=tuple(name for name in summary['fields'] if name not in {
            'trade_date', 'symbol', 'ts_code', 'open', 'high', 'low', 'close'}),
        generated_at=datetime.now(timezone.utc).isoformat(), **summary['manifest'],
    )
