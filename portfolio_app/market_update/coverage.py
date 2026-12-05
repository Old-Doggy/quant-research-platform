"""Read local Parquet date ranges and reconcile them with a dated listing snapshot."""

from collections import Counter
from datetime import date
import csv
from functools import lru_cache
import json

from .normalize import symbol_code, trading_date
from .parquet_dates import parquet_latest_date
from .storage import atomic_json


EXCLUDED = {'delisted', 'suspended', 'no_upstream'}
FIELDS = ('symbol', 'has_raw', 'raw_max', 'qfq_max', 'latest', 'target', 'no_raw', 'stale_days',
          'list_status', 'reason', 'factor_max', 'has_qfq', 'm18_missing_raw')


def audit_dir(storage):
    return storage.runtime / 'audit' / 'm20'


def _catalog(directory):
    result = {}
    if directory.resolve() != directory:
        raise ValueError('行情目录存在重定向')
    for file in directory.glob('*.parquet'):
        try:
            symbol = symbol_code(file.stem)
        except ValueError:
            continue
        if symbol == file.stem and not file.is_symlink():
            result[symbol] = file
    return result


def scan_coverage(storage, target, *, listings=None, target_symbols=None, historical_missing=()):
    target = trading_date(target)
    listings = listings or {}
    historical_missing = set(historical_missing)
    raw, qfq = (_catalog(storage.path(kind, '000001.SZ').parent) for kind in ('raw', 'qfq'))
    factors = _catalog(storage.data_root / 'market_adjustment_factors')
    result = []
    for symbol in sorted(raw.keys() | qfq.keys() | factors.keys() | listings.keys() | historical_missing | set(target_symbols or ())):
        dates, bad = {}, False
        for name, files in (('raw', raw), ('qfq', qfq), ('factor', factors)):
            try:
                dates[name] = parquet_latest_date(files[symbol]) if symbol in files else None
            except (ValueError, OSError, KeyError):
                dates[name] = None
                bad = True
        last = dates['qfq']
        status = listings.get(symbol, {}).get('status', 'unknown')
        stale_days = (date.fromisoformat(target) - date.fromisoformat(last)).days if last and last < target else 0
        if bad:
            reason = 'unreadable'
        elif status in ('D', 'P'):
            reason = {'D': 'delisted', 'P': 'suspended'}[status]
        elif last and last >= target and dates['raw']:
            reason = 'current'
        elif status == 'L' and target_symbols is not None and symbol not in target_symbols:
            reason = 'no_upstream'
        elif status != 'L':
            reason = 'current' if last and last >= target else 'unknown'
        else:
            reason = 'stale' if dates['raw'] else 'missing_raw'
        result.append(dict(symbol=symbol, has_raw=bool(dates['raw']), raw_max=dates['raw'], qfq_max=last,
                           latest=last, target=target, no_raw=not dates['raw'], stale_days=stale_days,
                           list_status=status, reason=reason, factor_max=dates['factor'], has_qfq=symbol in qfq,
                           m18_missing_raw=symbol in historical_missing))
    return result


def save_audit(storage, target, rows, *, filename='coverage.csv'):
    directory = audit_dir(storage)
    directory.mkdir(parents=True, exist_ok=True)
    target_path = directory / filename
    candidate = target_path.with_suffix('.tmp')
    with candidate.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    candidate.replace(target_path)
    atomic_json(directory / 'classification.json', {'data_root': storage.data_root.as_posix(), 'target': target,
                                                       'rows': rows})


@lru_cache(maxsize=8)
def _snapshot(path, stamp):
    value = json.loads(path.read_text(encoding='utf-8'))
    return value['data_root'], value['target'], value['rows']


def coverage_classification(storage, latest_date, local_dates):
    """Use cached audit evidence and current local file dates, with explicit universes."""
    path = audit_dir(storage) / 'classification.json'
    evidence_date, rows = None, []
    try:
        root, evidence_date, rows = _snapshot(path, path.stat().st_mtime_ns)
        if root != storage.data_root.as_posix():
            evidence_date, rows = None, []
    except (OSError, ValueError, TypeError, KeyError):
        pass
    target = evidence_date or latest_date
    reasons = Counter()
    local_excluded = current = eligible = eligible_current = no_raw = unknown = 0
    universe = {row['symbol']: row for row in rows}
    classified_listings = any(row['list_status'] in ('L', 'D', 'P') for row in rows)
    for symbol in local_dates.keys() | universe.keys():
        row = universe.get(symbol)
        day = local_dates.get(symbol)
        is_current = bool(target and day and day >= target)
        current += is_current
        reason = row['reason'] if row else 'unknown'
        if row and row['no_raw']:
            no_raw += 1
        if reason in EXCLUDED and (not is_current or reason != 'no_upstream'):
            reasons[reason] += 1
            local_excluded += symbol in local_dates
        elif row and row['list_status'] == 'L':
            eligible += 1
            eligible_current += is_current
        else:
            unknown += 1
    return {'current_count': current, 'target': target, 'stale': sum(bool(target and day and day < target)
            for day in local_dates.values()), 'no_raw_count': no_raw if rows else None,
            'excluded_count': sum(reasons.values()) if classified_listings else None,
            'local_excluded_count': local_excluded if classified_listings else None,
            'eligible_count': eligible if classified_listings else None,
            'eligible_current_count': eligible_current if classified_listings else None,
            'eligible_coverage_ratio': eligible_current / eligible if eligible else None,
            'unclassified_count': unknown,
            'reasons': {reason: reasons[reason] for reason in sorted(EXCLUDED)} if classified_listings else {},
            'classification_target': evidence_date, 'universe_count': len(local_dates.keys() | universe.keys())}
