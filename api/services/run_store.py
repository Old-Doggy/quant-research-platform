"""Immutable JSON/Parquet snapshots published by an atomic directory rename."""
from __future__ import annotations

import base64
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime, timezone
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

import numpy as np
import pandas as pd

from portfolio_app.research_result_cache import result_bytes
from portfolio_app.web_state import web_runs_root


MAX_RUN_BYTES = 64 * 1024 * 1024
logger = logging.getLogger(__name__)
_SKIP = object()
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)),
             *(f'LPT{i}' for i in range(1, 10))}


def _safe_id(value):
    return (isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value)
            and not value.endswith('.') and value.split('.')[0].upper() not in _RESERVED)


def _mapping(value):
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: getattr(value, field.name) for field in fields(value)}
    return value if isinstance(value, Mapping) else None


def _find(value, key):
    mapping = _mapping(value)
    if mapping is None:
        return None
    if key in mapping:
        return mapping[key]
    for child in mapping.values():
        found = _find(child, key)
        if found is not None:
            return found
    return None


def _write_json(path, value):
    with path.open('w', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, allow_nan=False, indent=2)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())


class _PayloadWriter:
    def __init__(self, directory, degraded):
        self.directory = directory
        self.degraded = degraded
        self.items = []
        self.skipped = []
        self.parquet_bytes = 0

    def skip(self, identifier, reason):
        self.skipped.append({'id': identifier, 'reason': reason})
        return _SKIP

    def frame(self, value, identifier):
        category = 'trades' if any(word in identifier.lower() for word in ('trade', 'order', 'fill', 'holding')) else 'curve'
        filename = f'{category}.parquet'
        if (self.directory / filename).exists():
            filename = f'{category}-{len(self.items)}.parquet'
        target = self.directory / filename
        try:
            # attrs can contain full event payloads or Python objects. Values and
            # index are retained in Parquet, while attrs stay in the JSON payload.
            table = value.copy(deep=False)
            table.attrs = {}
            table.to_parquet(target)
            size = target.stat().st_size
            if self.parquet_bytes + size > MAX_RUN_BYTES // 2:
                target.unlink()
                return self.skip(identifier, 'parquet_size_limit')
            self.parquet_bytes += size
            self.items.append({'id': identifier, 'kind': category, 'path': filename,
                               'sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'bytes': size})
            return {'artifact_id': identifier, 'path': filename, 'format': 'parquet'}
        except Exception:
            target.unlink(missing_ok=True)
            return self.skip(identifier, 'parquet_serialization_failed')

    def encode(self, value, identifier='payload', depth=0):
        if depth > 40:
            return self.skip(identifier, 'nesting_limit')
        if isinstance(value, pd.DataFrame):
            return self.frame(value, identifier)
        if isinstance(value, pd.Series):
            return self.frame(value.to_frame(), identifier)
        if value is None or value is pd.NA or value is pd.NaT:
            return None
        if isinstance(value, np.generic):
            return self.encode(value.item(), identifier, depth + 1)
        if isinstance(value, (datetime, date)):
            return value.isoformat()
        if isinstance(value, float):
            return value if math.isfinite(value) else None
        if isinstance(value, (bool, int)):
            return value
        if isinstance(value, str):
            if self.degraded and len(value.encode('utf-8')) > 2048:
                return self.skip(identifier, 'summary_size_limit')
            return value
        mapping = _mapping(value)
        if mapping is not None:
            encoded = {}
            for key, child in mapping.items():
                name = str(key)
                child_id = name if identifier == 'payload' else f'{identifier}.{name}'
                item = self.encode(child, child_id, depth + 1)
                if item is not _SKIP:
                    encoded[name] = item
            return encoded
        if isinstance(value, (list, tuple)):
            if self.degraded and len(value) > 100:
                return self.skip(identifier, 'summary_size_limit')
            encoded = []
            for index, child in enumerate(value):
                item = self.encode(child, f'{identifier}[{index}]', depth + 1)
                encoded.append(None if item is _SKIP else item)
            return encoded
        return self.skip(identifier, f'unsupported_type:{type(value).__name__}')


class RunStore:
    def __init__(self, root=None):
        self.root = Path(root).resolve() if root is not None else web_runs_root()

    def save(self, run_id, *, kind, payload, manifest=None, context=None):
        """Best-effort save. Existing complete runs are immutable and idempotent."""
        staging = None
        try:
            if not _safe_id(run_id):
                raise ValueError('invalid run identifier')
            if self.exists(run_id):
                return True
            self.root.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(prefix=f'.{run_id}-', suffix='.tmp', dir=self.root))
            size = result_bytes(payload)
            writer = _PayloadWriter(staging, size > MAX_RUN_BYTES)
            result = writer.encode(payload)
            if not isinstance(result, dict):
                raise TypeError('payload must encode to a mapping')
            summary = {'degraded': True, 'estimated_bytes': size, 'reason': 'run_size_limit'}
            if writer.degraded:
                result['storage_summary'] = summary
            _write_json(staging / 'result.json', result)
            if (staging / 'result.json').stat().st_size > MAX_RUN_BYTES // 2:
                writer.skipped.append({'id': 'payload', 'reason': 'json_size_limit'})
                _write_json(staging / 'result.json', {'storage_summary': summary})
            run_context = dict(context or {})
            run = dict(run_id=run_id, kind=kind, status='succeeded',
                       created_at=datetime.now(timezone.utc).isoformat(),
                       duration_ms=run_context.pop('duration_ms', None), context=run_context,
                       title=str(_find(payload, 'title') or f'{kind} {run_id}'), tags=[])
            _write_json(staging / 'run.json', run)
            manifest = manifest if manifest is not None else _find(payload, 'run_manifest')
            mapped_manifest = _mapping(manifest)
            _write_json(staging / 'manifest.json', dict(mapped_manifest) if mapped_manifest is not None else manifest)
            for filename in ('run.json', 'result.json', 'manifest.json'):
                path = staging / filename
                writer.items.append(dict(id=filename, kind='json', path=filename,
                                         sha256=hashlib.sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size))
            _write_json(staging / 'artifacts.json', {'items': writer.items, 'skipped': writer.skipped})
            if sum(p.stat().st_size for p in staging.iterdir()) > MAX_RUN_BYTES:
                raise ValueError('run exceeds disk size limit')
            try:
                os.replace(staging, self.root / run_id)
            except OSError:
                # Another process may have published the same immutable run.
                if not self.exists(run_id):
                    raise
            return True
        except Exception:
            logger.warning('Web run snapshot could not be saved', exc_info=True)
            return False
        finally:
            if staging is not None and staging.exists():
                shutil.rmtree(staging)

    def get(self, run_id):
        if not _safe_id(run_id):
            return None
        directory = self.root / run_id
        try:
            if directory.resolve().parent != self.root:
                return None
            artifacts = json.loads((directory / 'artifacts.json').read_text(encoding='utf-8'))
            if not isinstance(artifacts['items'], list):
                return None
            json_items = {item['path']: item for item in artifacts['items'] if item.get('kind') == 'json'}
            documents = {'artifacts': artifacts}
            for name in ('result', 'manifest', 'run'):
                filename = f'{name}.json'
                contents = (directory / filename).read_bytes()
                # Manifest-less records retain their legacy header contract.
                if name != 'run' or documents['manifest'] is not None:
                    expected = json_items[filename]
                    if (len(contents) != expected['bytes']
                            or hashlib.sha256(contents).hexdigest() != expected['sha256']):
                        return None
                documents[name] = json.loads(contents.decode('utf-8'))
            run = documents.pop('run')
            if (run['run_id'] != run_id or run['status'] != 'succeeded'
                    or not isinstance(run['context'], dict)
                    or not isinstance(documents['result'], dict)):
                return None
            datetime.fromisoformat(run['created_at'])
            return {**run, **documents}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def exists(self, run_id):
        return self.get(run_id) is not None

    def list(self, kind=None, limit=50, cursor=None):
        limit = int(limit)
        if not 1 <= limit <= 500:
            raise ValueError('limit must be between 1 and 500')
        after = None
        if cursor:
            try:
                after = tuple(json.loads(base64.urlsafe_b64decode(cursor.encode()).decode()))
                if len(after) != 2 or not all(isinstance(item, str) for item in after):
                    raise ValueError
            except Exception as exc:
                raise ValueError('invalid cursor') from exc
        rows = []
        if self.root.is_dir():
            for directory in self.root.iterdir():
                if not _safe_id(directory.name) or not directory.is_dir():
                    continue
                detail = self.get(directory.name)
                if detail is None or (kind and detail['kind'] != kind):
                    continue
                row = {key: value for key, value in detail.items() if key not in ('result', 'manifest', 'artifacts')}
                if after is None or (row['created_at'], row['run_id']) < after:
                    rows.append(row)
        rows.sort(key=lambda row: (row['created_at'], row['run_id']), reverse=True)
        page = rows[:limit]
        next_cursor = None
        if len(rows) > limit:
            last = page[-1]
            next_cursor = base64.urlsafe_b64encode(json.dumps([last['created_at'], last['run_id']]).encode()).decode()
        return {'items': page, 'next_cursor': next_cursor}
