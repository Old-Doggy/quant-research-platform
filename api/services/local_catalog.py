"""Read-only index of locally available daily parquet symbols."""

from collections import Counter
from itertools import islice
import os
from pathlib import Path
from threading import Lock
from time import monotonic

from portfolio_app.data import list_local_symbols
from portfolio_app.market_update.coverage import coverage_classification
from portfolio_app.market_update.jobs import local_updater
from portfolio_app.market_update.parquet_dates import parquet_latest_date


DATASET_ID = 'local-daily'
VERSION = 'qfq'
_lock = Lock()
_cached_root: Path | None = None
_cached: tuple[int, tuple[str, ...]] | None = None
_coverage_lock = Lock()
_coverage_key: tuple[Path, int, int] | None = None
_coverage_expires = 0.0
_file_dates: dict[str, tuple[tuple[int, int, int, int], str | None]] = {}
_coverage: dict = {}
COVERAGE_REFRESH_SECONDS = 60


def local_root() -> Path:
    configured = os.environ.get('PORTFOLIO_LOCAL_DATA_DIR')
    return Path(configured).expanduser().resolve() if configured else Path(__file__).resolve().parents[2] / 'data'


def symbols() -> tuple[str, ...]:
    global _cached_root, _cached
    root = local_root()
    with _lock:
        try:
            mtime = (root / 'daily_qfq_merged').stat().st_mtime_ns
        except FileNotFoundError:
            _cached_root = None
            _cached = None
            return ()
        if root != _cached_root or _cached is None or _cached[0] != mtime:
            _cached = mtime, tuple(list_local_symbols(root, adjusted=VERSION))
            _cached_root = root
        return _cached[1]


def count() -> int:
    return len(symbols())


def _summarize_dates(dates: Counter, total: int) -> dict:
    latest = max(dates, default=None)
    latest_count = dates[latest]
    majority = max(dates, key=lambda day: (dates[day], day), default=None)
    stale = max((day for day in dates if day != latest),
                key=lambda day: (dates[day], day), default=None)
    return {
        'latest_date': latest, 'latest_count': latest_count, 'total_symbols': total,
        'stale_date': stale, 'stale_count': dates[stale],
        'older_count': sum(dates.values()) - latest_count - dates[stale],
        'majority_date': majority, 'majority_count': dates[majority],
        'unknown_count': total - sum(dates.values()),
        'coverage_ratio': latest_count / total if total else 0.0,
        'freshness': (
            'empty' if not total else 'unknown' if latest is None else
            'full' if latest_count == total else 'partial'
        ),
    }


def daily_coverage() -> dict:
    """Cache a directory snapshot, rereading date metadata only for changed files."""
    global _coverage_key, _coverage_expires, _coverage, _file_dates
    root = local_root()
    directory = root / 'daily_qfq_merged'
    with _coverage_lock:
        try:
            info = directory.stat()
        except FileNotFoundError:
            _coverage_key = None
            _file_dates = {}
            return _summarize_dates(Counter(), 0)
        key = (root, info.st_mtime_ns, info.st_ctime_ns)
        if _coverage_key == key and monotonic() < _coverage_expires:
            return _coverage.copy()

        names = symbols()
        previous = _file_dates if _coverage_key and _coverage_key[0] == root else {}
        scanned = {}
        dates = Counter()
        for symbol in names:
            path = directory / f'{symbol}.parquet'
            try:
                file = path.stat()
                fingerprint = (file.st_ino, file.st_mtime_ns, file.st_ctime_ns, file.st_size)
                cached = previous.get(symbol)
                day = cached[1] if cached and cached[0] == fingerprint else parquet_latest_date(path)
                scanned[symbol] = (fingerprint, day)
            except (OSError, ValueError, KeyError):
                continue
            if day is not None:
                dates[day] += 1
        _file_dates = scanned
        _coverage = _summarize_dates(dates, len(names))
        _coverage_key = key
        # Atomic updater replacements touch the directory. The interval also
        # catches files modified in place by external tools.
        _coverage_expires = monotonic() + COVERAGE_REFRESH_SECONDS
        return _coverage.copy()


def search(query: str, limit: int) -> list[str]:
    query = query.strip().casefold()
    return list(islice((symbol for symbol in symbols() if query in symbol.casefold()), limit))


def classified_coverage() -> dict:
    coverage = daily_coverage()
    with _coverage_lock:
        dates = {symbol: _file_dates.get(symbol, (None, None))[1] for symbol in symbols()}
    storage = local_updater().storage
    # Reconcile a dated classification against the cached Parquet inventory.
    classification = coverage_classification(storage, coverage['latest_date'], dates)
    status = coverage['freshness']
    if classification['target'] and coverage['latest_date']:
        status = 'full' if classification['current_count'] == coverage['total_symbols'] else 'partial'
    return {**coverage, **classification, 'total': coverage['total_symbols'], 'status': status}

