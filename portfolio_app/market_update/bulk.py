"""Checkpointed market-wide fetches, indexed on disk for per-symbol publication."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from datetime import date, timedelta
import sqlite3

import numpy as np
import pandas as pd

from .normalize import KEY, NUMERIC, OHLC, canonical_keys, merge_bars, normalize
from .parquet_dates import parquet_latest_date
from .providers.base import ProviderError


def _increment(day):
    return (date.fromisoformat(day) + timedelta(days=1)).strftime('%Y%m%d')


def _positive_factors(values):
    numeric = pd.to_numeric(values, errors='coerce').astype(float)
    return numeric.where(np.isfinite(numeric) & (numeric > 0))


def _aligned_factors(storage, symbol, raw):
    factors = _positive_factors(raw.get('adj_factor', pd.Series(np.nan, index=raw.index)))
    if factors.isna().any():
        local = _positive_factors(storage.read_factors(symbol))
        factors = factors.fillna(raw.trade_date.map(local))
    return factors


def _window(storage, symbol, request, first_session):
    raw = storage.read_update_keys('raw', symbol)
    if request.mode == 'incremental' and raw.empty:
        return None
    qfq = storage.read_update_keys('qfq', symbol).trade_date
    known = raw.trade_date
    missing = known.loc[_aligned_factors(storage, symbol, raw).isna()]
    raw_needed = qfq.loc[~qfq.isin(known)]
    if request.mode == 'incremental':
        if not missing.empty:
            raise ValueError(f'历史原始行情缺少有效复权因子：{len(missing)} 日（首日 {missing.iloc[0]}），请补齐本地因子或显式修复')
        start = max(_increment(known.max()), request.start or '')
        if raw_needed.lt(start).any():
            raise ValueError('增量窗口前有前复权日期缺少原始行情，请显式修复')
        return start, request.end
    start = request.start or first_session
    return min([start, *missing.head(1), *raw_needed.head(1)]), max(
        [request.end, *missing.tail(1), *raw_needed.tail(1)])


def plan_windows(storage, symbols, request, first_session):
    windows, errors, skipped = {}, {}, {}
    for symbol in symbols:
        try:
            window = _window(storage, symbol, request, first_session)
            if window is None:
                path = storage.path('qfq', symbol)
                latest = parquet_latest_date(path) if path.is_file() else None
                skipped[symbol] = {'latest_date': latest, 'rows': 0, 'skipped': 'missing_raw'}
            else:
                windows[symbol] = window
        except (ValueError, OSError, KeyError) as exc:
            errors[symbol] = str(exc)
    return windows, errors, skipped


def _daily_rows(provider, day, selected):
    raw = provider.bulk_daily(day)
    factors = provider.bulk_adj_factor(day)
    if raw.empty or factors.empty:
        raise ProviderError('交易日缺少整批行情或复权因子')
    raw, factors = (canonical_keys(frame.loc[frame.ts_code.isin(selected)]) for frame in (raw, factors))
    if any(not frame.trade_date.eq(day).all() for frame in (raw, factors)):
        raise ProviderError('批量接口返回了其他交易日')
    return raw.merge(factors[KEY + ['adj_factor']], on=KEY, how='left', validate='one_to_one')


def _fetch(connection, provider, windows, symbols, checkpoint, save, cancelled):
    if 'calendar' not in checkpoint:
        start, end = min(w[0] for w in windows.values()), max(w[1] for w in windows.values())
        checkpoint['calendar'] = provider.trading_days(start, end) if start <= end else []
        save()
    completed = {row[0] for row in connection.execute('SELECT day FROM fetched')}
    selected = set(symbols)
    for day in checkpoint['calendar']:
        if cancelled():
            return
        if day in completed or not any(start <= day <= end for start, end in windows.values()):
            continue
        checkpoint['current_date'] = day
        save()
        try:
            batch = _daily_rows(provider, day, selected)
            columns = KEY + NUMERIC + ['adj_factor']
            rows = batch[columns].itertuples(index=False, name=None)
            with connection:
                connection.executemany('INSERT INTO bars VALUES (' + ','.join('?' for _ in columns) + ')', rows)
                connection.execute('INSERT INTO fetched VALUES (?)', (day,))
        except (ValueError, KeyError, ProviderError) as exc:
            checkpoint['failed_dates'][day] = str(exc)
        else:
            checkpoint['failed_dates'].pop(day, None)
            completed.add(day)
            checkpoint['processed_dates'] = len(completed)
        finally:
            save()


def rebuild_qfq(raw, old_qfq, old_raw, incoming):
    if not (np.isfinite(raw.adj_factor) & (raw.adj_factor > 0)).all():
        raise ValueError('原始行情存在缺失或无效复权因子')
    can_append = (
        not old_qfq.empty and 'adj_factor' in old_raw
        and old_qfq.trade_date.equals(old_raw.trade_date)
        and incoming.trade_date.min() > old_raw.trade_date.max()
        and old_raw.adj_factor.iloc[-1] == raw.adj_factor.iloc[-1]
        and incoming.adj_factor.eq(raw.adj_factor.iloc[-1]).all()
        and np.isclose(old_qfq.close.iloc[-1], old_raw.close.iloc[-1], atol=1e-8, rtol=0)
    )
    columns = KEY + NUMERIC + ['adj_factor']
    prices = (incoming if can_append else raw)[columns].copy()
    ratio = prices.adj_factor / raw.adj_factor.iloc[-1]
    prices[OHLC] = prices[OHLC].mul(ratio, axis=0)
    prices['pre_close'] = prices.close.shift()
    if can_append:
        prices.loc[prices.index[0], 'pre_close'] = old_qfq.close.iloc[-1]
    prices['change'] = prices.close - prices.pre_close
    prices['pct_chg'] = prices.change.div(prices.pre_close.where(prices.pre_close != 0)).mul(100)
    if can_append:
        return pd.concat([old_qfq, prices], ignore_index=True)
    if old_qfq.empty:
        return prices
    # The caller verifies that raw covers every old qfq date. Only retain the
    # supplemental columns from the previous file during a full rebuild.
    extra = old_qfq.set_index('trade_date').drop(columns=prices.columns, errors='ignore')
    return prices.join(extra, on='trade_date')


def _publish(storage, job_id, symbol, incoming, request, *, new_columns=None):
    raw, qfq = (storage.read(mode, symbol) for mode in ('raw', 'qfq'))
    raw = canonical_keys(raw) if not raw.empty else raw
    qfq = canonical_keys(qfq) if not qfq.empty else qfq
    if request.mode == 'incremental' and raw.empty:
        return {'latest_date': qfq.trade_date.max() if not qfq.empty else None, 'rows': 0, 'skipped': 'missing_raw'}
    if incoming.empty:
        if qfq.empty or request.mode == 'repair':
            raise ProviderError('请求范围内没有可用行情')
        requested_qfq = qfq.trade_date.loc[qfq.trade_date.le(request.end)]
        if not requested_qfq.isin(raw.get('trade_date', [])).all():
            raise ProviderError('批量源没有覆盖既有前复权历史')
        return {'latest_date': qfq.trade_date.max(), 'rows': 0}
    incoming = incoming.assign(adj_factor=_positive_factors(incoming.adj_factor))
    if incoming.adj_factor.isna().any():
        raise ProviderError('批量行情缺少有效复权因子')
    raw_with_factors = raw.assign(adj_factor=_aligned_factors(storage, symbol, raw)) if not raw.empty else raw
    if not raw.empty and incoming.trade_date.min() > raw.trade_date.iloc[-1]:
        combined = normalize(pd.concat([raw_with_factors, incoming], ignore_index=True), 'raw')
    else:
        combined = normalize(merge_bars(raw_with_factors, incoming), 'raw')
    if not qfq.empty and not qfq.trade_date.isin(combined.trade_date).all():
        raise ProviderError('批量源没有覆盖既有前复权历史')
    adjusted = rebuild_qfq(combined, qfq, raw_with_factors, incoming)
    storage.publish(job_id, symbol, {'raw': combined, 'qfq': adjusted}, add_raw_adj_factor=True,
                    previous={'raw': raw, 'qfq': qfq}, new_columns=new_columns)
    return {'latest_date': combined.trade_date.iloc[-1], 'rows': len(combined)}


def run_bulk(storage, job, request, provider, symbols, first_session, save, cancelled, report):
    checkpoint = job.setdefault('bulk', {'failed_dates': {}, 'processed_dates': 0})
    if request.mode == 'incremental' and checkpoint.get('windows') and checkpoint.get('window_version') != 1:
        raise ProviderError('旧版增量断点可能包含历史回填，请隔离旧任务后重跑')
    windows = checkpoint.setdefault('windows', {})
    unplanned = [symbol for symbol in symbols if symbol not in windows and symbol not in job['completed']]
    planned, errors, skipped = plan_windows(storage, unplanned, request, first_session)
    if planned:
        windows.update(planned)
        checkpoint['window_version'] = 1
        checkpoint.pop('calendar', None)
        save()
    for symbol, error in errors.items():
        report(symbol, error=error)
    for symbol, result in skipped.items():
        report(symbol, result=result)
    if not windows:
        return
    directory = storage.stage_dir(job['job_id'])
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / 'tushare.sqlite3')) as connection:
        connection.execute('CREATE TABLE IF NOT EXISTS fetched (day TEXT PRIMARY KEY)')
        numeric = ', '.join(col + ' REAL' for col in NUMERIC + ['adj_factor'])
        connection.execute(f'CREATE TABLE IF NOT EXISTS bars (ts_code TEXT, trade_date TEXT, {numeric}, '
                           'PRIMARY KEY (ts_code, trade_date)) WITHOUT ROWID')
        _fetch(connection, provider, windows, symbols, checkpoint, save, cancelled)
        checkpoint.pop('current_date', None)
        if cancelled():
            return
        save()
        remaining = iter(symbol for symbol in symbols if symbol in windows and symbol not in job['completed'])
        failed_dates = tuple(checkpoint['failed_dates'])
        pending = {}
        with ThreadPoolExecutor(max_workers=request.workers) as executor:
            def submit():
                while not cancelled():
                    symbol = next(remaining, None)
                    if symbol is None:
                        return
                    start, end = windows[symbol]
                    if any(start <= day <= end for day in failed_dates):
                        report(symbol, error='标的所需日期仍有批量下载失败')
                        continue
                    incoming = pd.read_sql_query(
                        'SELECT * FROM bars WHERE ts_code = ? AND trade_date BETWEEN ? AND ? ORDER BY trade_date',
                        connection, params=(symbol, start, end),
                    )
                    if not cancelled():
                        future = executor.submit(_publish, storage, job['job_id'], symbol, incoming, request)
                        pending[future] = symbol
                    return

            for _ in range(request.workers):
                submit()
            while pending:
                future = next(as_completed(pending))
                symbol = pending.pop(future)
                try:
                    result = future.result()
                except (ProviderError, ValueError, OSError, TypeError, KeyError) as exc:
                    report(symbol, error=str(exc))
                else:
                    report(symbol, result=result)
                submit()
