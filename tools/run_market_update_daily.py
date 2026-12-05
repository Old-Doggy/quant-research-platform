"""Run one bounded Tushare increment and retain a dated local log."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.services.dataset_imports import cleanup_expired
from portfolio_app.market_update.coverage import audit_dir, save_audit, scan_coverage
from portfolio_app.market_update.jobs import inventory_status, local_updater
from portfolio_app.market_update.normalize import trading_date
from portfolio_app.market_update.service import MARKET_TIMEZONE, latest_completed_day
from portfolio_app.market_update.storage import atomic_json
from tools.market_maintenance import publish_snapshot
from tools.update_market import main as update_market


def daily_window(now, provider, end=None):
    start = (now.date() - timedelta(days=14)).strftime('%Y%m%d')
    cutoff = latest_completed_day(now)
    requested = trading_date(end) if end else cutoff
    if not start <= requested <= cutoff:
        raise ValueError('调度截止日必须位于 14 天窗口内且已收盘')
    days = provider.trading_days(start, requested)
    if not days:
        raise ValueError('14 天窗口内没有已收盘的交易日')
    return start, days[-1]


def refresh_coverage(updater, provider, end):
    storage = updater.storage
    with storage.lock(recover=False):
        _, job, _ = inventory_status(storage)
        if not job or job['request'].get('universe') != 'all' or job['request'].get('symbol') or job['request'].get('end') != end:
            raise ValueError('找不到刚完成的全市场更新')
        listings = provider.listings()
        daily = provider.bulk_daily(end)
        if daily.empty:
            raise ValueError('目标日上游行情为空')
        source = audit_dir(storage) / 'upstream.json'
        historical = []
        if source.is_file():
            source_job = json.loads(source.read_text(encoding='utf-8')).get('source_job')
            if source_job:
                historical = [symbol for symbol, row in storage.get(source_job)['completed'].items()
                              if row.get('skipped') == 'missing_raw']
        rows = scan_coverage(storage, end, listings=listings, target_symbols=set(daily.ts_code), historical_missing=historical)
        save_audit(storage, end, rows)
        publish_snapshot(storage)
        return len(rows)


def daily_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--symbol')
    parser.add_argument('--end')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args(argv)
    updater = local_updater()
    runtime = updater.storage.runtime
    logs = runtime / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    now = datetime.now(MARKET_TIMEZONE)
    for path in logs.glob('*.log'):
        if not re.fullmatch(r'\d{8}\.log', path.name) or path.resolve() != path:
            continue
        try:
            if (now.date() - date.fromisoformat(path.stem)).days >= 30:
                path.unlink(missing_ok=True)
        except (OSError, ValueError):
            continue
    log_path = logs / f'{now:%Y%m%d}.log'
    if log_path.resolve() != log_path:
        raise ValueError('日志路径存在重定向')
    with log_path.open('a', encoding='utf-8') as log, redirect_stdout(log), redirect_stderr(log):
        print(now.isoformat(), 'start Tushare daily update', flush=True)
        try:
            print('expired import uploads removed:', cleanup_expired())
            provider = updater.providers['tushare']()
            start, end = daily_window(now, provider, args.end)
            params = ['--source', 'tushare', '--universe', 'all', '--mode', 'incremental', '--start', start, '--end', end]
            if args.symbol:
                params += ['--symbol', args.symbol]
            if args.dry_run:
                params.append('--dry-run')
            print('window', start, end, 'scope', args.symbol or 'all', flush=True)
            code = update_market(params, updater=updater)
            if code == 0 and not args.symbol and not args.dry_run:
                print('coverage audit symbols:', refresh_coverage(updater, provider, end))
        except Exception as exc:
            print('daily update failed:', type(exc).__name__)
            code = 1
        print('exit', code, flush=True)
    status = runtime / 'schedule-status.json'
    if status.is_file():
        snapshot = json.loads(status.read_text(encoding='utf-8-sig'))
        snapshot.update(last_exit_code=code, last_run_at=now.isoformat(), last_scope=args.symbol or 'all',
                        last_dry_run=args.dry_run)
        atomic_json(status, snapshot)
    return code


if __name__ == '__main__':
    raise SystemExit(daily_main())
