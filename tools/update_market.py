"""Update local daily bars without QMT."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from portfolio_app.market_update.bulk import plan_windows
from portfolio_app.market_update.jobs import local_updater, summarize
from portfolio_app.market_update.parquet_dates import parquet_latest_date
from portfolio_app.market_update.service import FIRST_SESSION, MODES, SOURCES, UNIVERSES, UpdateRequest
from portfolio_app.market_update.storage import UpdateBusy


def dry_run_summary(updater, request):
    symbols = updater.symbols(request)
    dates = Counter()
    unknown = 0
    for symbol in symbols:
        try:
            end = parquet_latest_date(updater.storage.path('qfq', symbol))
        except (OSError, ValueError, KeyError):
            end = None
        if end is None:
            unknown += 1
        else:
            dates[end] += 1

    source = request.source
    if source == 'auto':
        source = 'tushare' if os.environ.get('TUSHARE_TOKEN', '').strip() else 'akshare'
    estimate = {'provider': source}
    window_summary = {}
    if source == 'tushare':
        estimate.update(unit='per_trading_day', requests_per_day=2,
                        excludes=['trading_calendar', 'symbol_catalog', 'retries'])
        windows, errors, skipped = plan_windows(updater.storage, symbols, request, FIRST_SESSION)
        active = [(start, end) for start, end in windows.values() if start <= end]
        window_summary = {
            'windows_sample': dict(list(windows.items())[:20]),
            'active_symbols': len(active),
            'up_to_date_symbols': len(windows) - len(active),
            'planning_error_count': len(errors),
            'planning_errors_sample': dict(list(errors.items())[:20]),
            'skipped': len(skipped),
            'fetch_window': [min(start for start, _ in active), max(end for _, end in active)] if active else None,
        }
    else:
        estimate.update(unit='per_symbol_history', requests=len(symbols),
                        excludes=['symbol_catalog', 'pagination', 'retries', 'provider_fallback'])
    return {
        'local_candidates': len(symbols), 'symbols_sample': symbols[:20],
        'provider_catalog_checked': False, 'latest_date_distribution': dict(sorted(dates.items())),
        'unknown_latest_date': unknown, 'request_estimate': estimate,
        'target_end': request.end, **window_summary,
    }


def main(argv=None, *, updater=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', choices=SOURCES, default='auto')
    parser.add_argument('--universe', choices=UNIVERSES, default='all')
    parser.add_argument('--mode', choices=MODES, default='incremental')
    parser.add_argument('--start')
    parser.add_argument('--end')
    parser.add_argument('--symbol')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--workers', type=int, default=UpdateRequest.workers,
                        help='Tushare publication workers (1–8, default: %(default)s)')
    parser.add_argument('--dry-run', action='store_true')
    args = vars(parser.parse_args(argv))
    dry_run = args.pop('dry_run')
    try:
        updater = updater or local_updater()
        request = UpdateRequest(**args).checked()
        if dry_run:
            print(json.dumps(dry_run_summary(updater, request), ensure_ascii=False))
            return 0
        result = updater.run(request)
    except (UpdateBusy, ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('已中断；使用相同参数可续跑', file=sys.stderr)
        return 1
    print(json.dumps(summarize(result), ensure_ascii=False))
    return 0 if result['state'] == 'succeeded' else 1


if __name__ == '__main__':
    raise SystemExit(main())
