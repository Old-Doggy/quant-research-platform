"""Durable manifests and validated, per-file atomic replacement."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
from time import sleep
from uuid import uuid4

import pandas as pd
from pyarrow.parquet import ParquetFile

from .normalize import KEY, canonical_keys, normalize, symbol_code


FOLDERS = {'raw': 'daily_raw_merged', 'qfq': 'daily_qfq_merged'}


class UpdateBusy(RuntimeError):
    """Another process owns the updater lock."""


def retry_on_sharing_violation(operation, *args, **kwargs):
    # Windows can briefly deny replacement while another thread reads a manifest
    # or a watch view reads the outgoing parquet.
    for attempt in range(6):
        try:
            return operation(*args, **kwargs)
        except PermissionError:
            if attempt == 5:
                raise
            sleep(.025 * (attempt + 1))


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f'.{path.name}.{uuid4().hex}.tmp')
    try:
        with temp.open('w', encoding='utf-8') as handle:
            json.dump(value, handle, ensure_ascii=False, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        retry_on_sharing_violation(os.replace, temp, path)
    finally:
        temp.unlink(missing_ok=True)


class MarketStorage:
    def __init__(self, data_root: Path, runtime: Path):
        self.data_root = data_root.resolve()
        self.runtime = runtime.resolve()
        if self.runtime.is_relative_to(self.data_root):
            raise ValueError('更新运行目录须位于行情目录外')

    @contextmanager
    def lock(self, *, recover=True):
        self.runtime.mkdir(parents=True, exist_ok=True)
        # Keep the inode between runs. OS locks are released even after a process crash.
        with (self.runtime / 'lock').open('a+b') as handle:
            try:
                if os.name == 'nt':
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise UpdateBusy('已有行情更新任务运行中') from None
            if recover:
                for journal in (self.runtime / 'staging').glob('*/pending*.json'):
                    self._recover(journal, json.loads(journal.read_text(encoding='utf-8')))
            yield

    def manifest(self, job_id: str) -> Path:
        if not re.fullmatch(r'[0-9a-f]{32}', job_id):
            raise ValueError('无效任务编号')
        return self.runtime / 'runs' / f'{job_id}.json'

    def save(self, job: dict) -> None:
        atomic_json(self.manifest(job['job_id']), job)

    def get(self, job_id: str) -> dict:
        return json.loads(retry_on_sharing_violation(self.manifest(job_id).read_text, encoding='utf-8'))

    def jobs(self):
        if not (self.runtime / 'runs').is_dir():
            return
        paths = sorted((self.runtime / 'runs').glob('*.json'), key=lambda p: p.stat().st_mtime_ns, reverse=True)
        for path in paths:
            yield self.get(path.stem)

    def path(self, adjustment: str, symbol: str) -> Path:
        directory = self.data_root / FOLDERS[adjustment]
        target = directory / f'{symbol_code(symbol)}.parquet'
        if directory.resolve() != directory or target.is_symlink():
            raise ValueError('行情目标存在重定向')
        return target

    def read(self, adjustment: str, symbol: str, columns: list[str] | None = None) -> pd.DataFrame:
        path = self.path(adjustment, symbol)
        return pd.read_parquet(path, columns=columns) if path.is_file() else pd.DataFrame()

    def read_update_keys(self, adjustment: str, symbol: str) -> pd.DataFrame:
        path = self.path(adjustment, symbol)
        if not path.is_file():
            return pd.DataFrame(columns=KEY)
        with ParquetFile(path) as parquet:
            columns = KEY.copy()
            if adjustment == 'raw' and 'adj_factor' in parquet.schema.names:
                columns.append('adj_factor')
            return canonical_keys(parquet.read(columns=columns).to_pandas())

    def read_factors(self, symbol: str) -> pd.Series:
        path = self.data_root / 'market_adjustment_factors' / f'{symbol_code(symbol)}.parquet'
        if path.resolve() != path:
            raise ValueError('复权因子文件存在重定向')
        if not path.is_file():
            return pd.Series(dtype=float)
        frame = pd.read_parquet(path, columns=['trade_date', 'adj_factor']).assign(ts_code=symbol)
        return canonical_keys(frame).set_index('trade_date').adj_factor

    def stage_dir(self, job_id: str) -> Path:
        self.manifest(job_id)
        return self.runtime / 'staging' / job_id

    def restore_backup(self, backup_job: str, symbol: str, adjustment: str) -> str:
        """Restore an updater backup, retaining the displaced file as a new backup."""
        self.manifest(backup_job)
        target = self.path(adjustment, symbol)
        source = self.runtime / 'backup' / backup_job / adjustment / target.name
        job_id = uuid4().hex
        with self.lock():
            stage = self.stage_dir(job_id) / adjustment / target.name
            stage.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, stage)
            with source.open('rb') as original, stage.open('rb') as candidate:
                if hashlib.file_digest(original, 'sha256').digest() != hashlib.file_digest(candidate, 'sha256').digest():
                    raise ValueError('备份副本 SHA256 校验失败')
            if target.exists():
                backup = self.runtime / 'backup' / job_id / adjustment / target.name
                backup.parent.mkdir(parents=True, exist_ok=True)
                self._copy(target, backup)
            target.parent.mkdir(parents=True, exist_ok=True)
            retry_on_sharing_violation(os.replace, stage, target)
        return job_id

    def publish(self, job_id: str, symbol: str, frames: dict[str, pd.DataFrame], *,
                add_raw_adj_factor=False, previous: dict[str, pd.DataFrame] | None = None,
                new_columns: dict[str, tuple[str, ...]] | None = None) -> None:
        prepared = []
        for adjustment, frame in frames.items():
            target = self.path(adjustment, symbol)
            stage = self.stage_dir(job_id) / adjustment / target.name
            backup = self.runtime / 'backup' / job_id / adjustment / target.name
            stage.parent.mkdir(parents=True, exist_ok=True)
            frame = normalize(frame, adjustment)
            old = self.read(adjustment, symbol) if previous is None else previous[adjustment]
            if target.is_file():
                columns = old.columns.tolist()
                if adjustment == 'raw' and add_raw_adj_factor and 'adj_factor' not in columns:
                    columns.append('adj_factor')
                frame = frame.reindex(columns=columns)
            elif new_columns and adjustment in new_columns:
                frame = frame.reindex(columns=new_columns[adjustment])
            frame.to_parquet(stage, index=False)
            checked = normalize(pd.read_parquet(stage), adjustment)
            if set(checked.ts_code) != {symbol}:
                raise ValueError('staging 代码与目标不符')
            if not old.empty and not pd.MultiIndex.from_frame(old[KEY]).isin(pd.MultiIndex.from_frame(checked[KEY])).all():
                raise ValueError('更新会丢失旧交易日')
            prepared.append((stage, target, backup))

        # Snapshot the pre-job version once. Per-attempt snapshots allow a paired rollback
        # even if the same job is resuming after an interrupted commit.
        transaction = {'symbol': symbol, 'files': {}}
        for (adjustment, _), (stage, target, backup) in zip(frames.items(), prepared, strict=True):
            transaction['files'][adjustment] = target.exists()
            if target.exists() and not backup.exists():
                backup.parent.mkdir(parents=True, exist_ok=True)
                self._copy(target, backup)
            if target.exists():
                self._copy(target, stage.with_suffix('.prior.parquet'))
        journal = self.stage_dir(job_id) / f'pending-{symbol}.json'
        atomic_json(journal, transaction)
        try:
            for stage, target, _ in prepared:
                target.parent.mkdir(parents=True, exist_ok=True)
                retry_on_sharing_violation(os.replace, stage, target)
        except OSError:
            self._recover(journal, transaction)
            raise
        journal.unlink()
        for stage, _, _ in prepared:
            stage.with_suffix('.prior.parquet').unlink(missing_ok=True)

    def _recover(self, journal: Path, transaction: dict) -> None:
        for adjustment, existed in reversed(list(transaction['files'].items())):
            target = self.path(adjustment, transaction['symbol'])
            stage = journal.parent / adjustment / target.name
            prior = stage.with_suffix('.prior.parquet')
            if stage.exists():
                continue
            failed = stage.with_suffix('.failed.parquet')
            if target.exists() and not failed.exists():
                self._copy(target, failed)
            if existed:
                self._copy(prior, target)
            else:
                target.unlink(missing_ok=True)
        journal.unlink()

    @staticmethod
    def _copy(source: Path, target: Path) -> None:
        temp = target.with_suffix('.copy.tmp')
        shutil.copy2(source, temp)
        retry_on_sharing_violation(os.replace, temp, target)
