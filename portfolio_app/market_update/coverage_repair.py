"""Targeted Tushare repair from an audited universe, under the updater lock."""

from collections import Counter
from datetime import date, timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

import pandas as pd

from .bulk import _aligned_factors, _publish
from .coverage import EXCLUDED, audit_dir
from .normalize import KEY, canonical_keys, trading_date
from .parquet_dates import parquet_latest_date
from .providers.base import ProviderError
from .schema_migration import QFQ_COLUMNS
from .storage import atomic_json


def repair_plan(rows):
    return [row for row in rows if row['list_status'] == 'L' and row['reason'] in {'missing_raw', 'stale'}]


def _repair_symbol(storage, provider, job_id, row, listing):
    symbol, target = row['symbol'], row['target']
    raw_path, qfq_path = (storage.path(kind, symbol) for kind in ('raw', 'qfq'))
    raw_max = parquet_latest_date(raw_path) if raw_path.is_file() else None
    qfq_max = parquet_latest_date(qfq_path) if qfq_path.is_file() else None
    if raw_max and qfq_max and min(raw_max, qfq_max) >= target:
        return {'latest_date': qfq_max, 'rows': 0}
    if raw_max:
        start = (date.fromisoformat(raw_max) + timedelta(days=1)).strftime('%Y%m%d')
    else:
        start = trading_date(listing['list_date'])
        if qfq_max:
            start = min(start, storage.read_update_keys('qfq', symbol).trade_date.iloc[0])
    if start > target:
        raise ValueError('缺少可用于修复的交易日期')
    bars = provider.symbol_history('daily', symbol, start, target)
    if bars.empty:
        raise ProviderError('历史接口未返回审计已观测的目标日行情')
    bars = canonical_keys(bars)
    factors = provider.symbol_history('adj_factor', symbol, start, target)
    if not factors.empty:
        bars = bars.merge(canonical_keys(factors)[KEY + ['adj_factor']], on=KEY, how='left', validate='one_to_one')
    bars['adj_factor'] = _aligned_factors(storage, symbol, bars)
    if bars.trade_date.iloc[-1] != target:
        # The audit observed a target-day bar, so a shorter response is incomplete.
        raise ProviderError('历史接口未返回已观测的目标日行情')
    return _publish(storage, job_id, symbol, bars, SimpleNamespace(mode='repair', end=target),
                    new_columns={'raw': (*QFQ_COLUMNS, 'adj_factor'), 'qfq': QFQ_COLUMNS})


def repair_coverage(storage, provider, rows, listings, *, job_id=None, limit=None):
    plans = repair_plan(rows)
    job_id = job_id or uuid4().hex
    storage.manifest(job_id)
    directory = audit_dir(storage)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f'repair-{job_id}.json'
    with storage.lock():
        result = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {
            'job_id': job_id, 'completed': {}, 'errors': {}, 'excluded': {row['symbol']: row['reason']
                for row in rows if row['reason'] in EXCLUDED},
        }
        for row in plans[:limit]:
            symbol = row['symbol']
            if symbol in result['completed'] or symbol in result['excluded']:
                continue
            try:
                record = _repair_symbol(storage, provider, job_id, row, listings[symbol])
            except (OSError, ValueError, KeyError, TypeError, ProviderError) as exc:
                result['errors'][symbol] = str(exc)
            else:
                result['errors'].pop(symbol, None)
                result['completed'][symbol] = record
            atomic_json(path, result)
        result['excluded_reasons'] = dict(Counter(result['excluded'].values()))
        atomic_json(path, result)
    return result
