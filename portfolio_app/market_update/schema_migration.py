"""Backfill missing daily Parquet columns without changing existing observations."""

import hashlib
import json
import os
from uuid import uuid4

import pandas as pd
import pyarrow as pa
from pyarrow.parquet import ParquetFile, write_table

from .normalize import REQUIRED, normalize, symbol_code
from .parquet_dates import parquet_latest_date
from .storage import atomic_json, retry_on_sharing_violation


QFQ_COLUMNS = (*REQUIRED, 'turnover_rate', 'turnover_rate_f', 'pe_ttm', 'pb', 'total_mv',
               'circ_mv', 'dv_ratio', 'net_mf_vol', 'buy_elg_vol', 'buy_lg_vol', 'ann_date_dt_x',
               'ann_date', 'roe', 'dt_netprofit_yoy', 'ann_date_dt_y', 'holder_ann_date',
               'holder_num', 'volume_ratio', 'pe', 'ps', 'ps_ttm', 'dv_ttm', 'total_share',
               'float_share', 'free_share')


def _null_type(column):
    if column in ('ann_date_dt_x', 'ann_date_dt_y'):
        return pa.timestamp('ns')
    if column in ('ann_date', 'holder_ann_date'):
        return pa.large_string()
    return pa.float64()


def _digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def _migrate_file(storage, job_id, adjustment, symbol, target, columns):
    with ParquetFile(target) as source:
        original = source.read()
    if set(original.column_names) - set(columns):
        raise ValueError('存在无法纳入标准 schema 的原列')
    if not set(REQUIRED) <= set(original.column_names):
        raise ValueError('缺少行情必需字段')
    checked = normalize(original.select(REQUIRED).to_pandas(), adjustment)
    if set(checked.ts_code) != {symbol}:
        raise ValueError('文件内标的与文件名不符')
    if checked.trade_date.tolist() != original['trade_date'].to_pylist():
        raise ValueError('原交易日未按 YYYYMMDD 升序排列')

    migrated = original
    for name in columns:
        if name in original.column_names:
            continue
        if name == 'adj_factor':
            values = pd.to_numeric(checked.trade_date.map(storage.read_factors(symbol)), errors='coerce')
            if not (values.gt(0) & values.lt(float('inf'))).all():
                raise ValueError('本地因子未覆盖所有 raw 交易日')
            array = pa.array(values, type=pa.float64())
        else:
            array = pa.nulls(len(original), type=_null_type(name))
        migrated = migrated.append_column(name, array)
    # The original pandas metadata describes the old column set.
    migrated = migrated.select(columns).replace_schema_metadata(None)

    stage = storage.stage_dir(job_id) / adjustment / target.name
    stage.parent.mkdir(parents=True, exist_ok=True)
    write_table(migrated, stage)
    with ParquetFile(stage) as staged:
        candidate = staged.read()
    if not candidate.equals(migrated) or not candidate.select(original.column_names).equals(original):
        raise ValueError('staging 与原行情不一致')
    backup = storage.runtime / 'backup' / job_id / adjustment / target.name
    backup.parent.mkdir(parents=True, exist_ok=True)
    before = _digest(target)
    if not backup.exists():
        storage._copy(target, backup)
    if _digest(backup) != before:
        raise ValueError('备份 SHA256 与原文件不一致')
    retry_on_sharing_violation(os.replace, stage, target)
    return {'rows': len(candidate), 'backup_sha256': before, 'after_sha256': _digest(target)}


def migrate_daily_schema(storage, *, latest_date):
    """Migrate existing files under the updater lock and persist the per-file outcome."""
    with storage.lock():
        report = {'job_id': uuid4().hex, 'latest_date': latest_date, 'files': []}
        path = storage.runtime / 'schema-migration.json'
        for adjustment, columns in (('qfq', QFQ_COLUMNS), ('raw', (*QFQ_COLUMNS, 'adj_factor'))):
            for file in sorted(storage.path(adjustment, '000001.SZ').parent.glob('*.parquet')):
                entry = {'adjustment': adjustment, 'symbol': file.stem}
                try:
                    symbol = symbol_code(file.stem)
                    target = storage.path(adjustment, symbol)
                    if target != file:
                        raise ValueError('文件名不是标准标的代码')
                    with ParquetFile(target) as source:
                        names = source.schema_arrow.names
                        if len(names) == len(columns) and set(names) == set(columns):
                            continue
                    observed = parquet_latest_date(target)
                    entry.update(columns_before=len(names), latest_date=observed, at_latest=observed == latest_date)
                    entry.update(_migrate_file(storage, report['job_id'], adjustment, symbol, target, columns))
                    entry['state'] = 'migrated'
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    entry.update(state='excluded', reason=str(exc))
                report['files'].append(entry)
                atomic_json(path, report)
        atomic_json(path, report)
        return report


def schema_exclusions(storage):
    path = storage.runtime / 'schema-migration.json'
    if not path.is_file():
        return []
    report = json.loads(retry_on_sharing_violation(path.read_text, encoding='utf-8'))
    return [row for row in report['files'] if row['state'] == 'excluded']
