"""Audit local daily bars, then optionally repair the verified Tushare candidates."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from portfolio_app.market_update.coverage import audit_dir, save_audit, scan_coverage
from portfolio_app.market_update.coverage_repair import repair_coverage, repair_plan
from portfolio_app.market_update.jobs import local_updater
from portfolio_app.market_update.providers.tushare import read_tushare_token
from portfolio_app.market_update.service import UpdateRequest
from portfolio_app.market_update.storage import atomic_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--end', required=True)
    parser.add_argument('--bulk-job')
    parser.add_argument('--reuse-evidence', action='store_true')
    parser.add_argument('--repair', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--job-id')
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    target = UpdateRequest(end=args.end).checked().end
    updater = local_updater()
    storage = updater.storage
    evidence_path = audit_dir(storage) / 'upstream.json'
    provider = updater.providers['tushare']() if read_tushare_token() else None
    if args.reuse_evidence:
        evidence = json.loads(evidence_path.read_text(encoding='utf-8'))
        if evidence['target'] != target:
            parser.error('existing evidence has a different target date')
    else:
        symbols = None
        if args.bulk_job:
            storage.manifest(args.bulk_job)
            path = storage.stage_dir(args.bulk_job) / 'tushare.sqlite3'
            with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as connection:
                if connection.execute('SELECT day FROM fetched WHERE day = ?', (target,)).fetchone() is None:
                    parser.error('bulk checkpoint did not fetch the target date')
                symbols = [row[0] for row in connection.execute('SELECT ts_code FROM bars WHERE trade_date = ?', (target,))]
        elif provider:
            batch = provider.bulk_daily(target)
            if batch.empty:
                parser.error('Tushare returned no market-wide rows for the target date')
            symbols = batch.ts_code.tolist()
        evidence = {'target': target, 'listings': provider.listings() if provider else {},
                    'target_symbols': symbols, 'source_job': args.bulk_job}
        if symbols is not None and not symbols:
            parser.error('target batch is empty')
        atomic_json(evidence_path, evidence)
    source_job = storage.get(evidence['source_job']) if evidence.get('source_job') else {}
    historical_missing = [symbol for symbol, row in source_job.get('completed', {}).items() if row.get('skipped') == 'missing_raw']

    def scan():
        symbols = evidence['target_symbols']
        return scan_coverage(storage, target, listings=evidence['listings'],
                             target_symbols=set(symbols) if symbols is not None else None, historical_missing=historical_missing)

    rows = scan()
    save_audit(storage, target, rows)
    planned = repair_plan(rows)
    print(json.dumps({'universe': len(rows), 'reasons': Counter(row['reason'] for row in rows),
                      'repair_candidates': len(planned), 'historical_missing_raw': len(historical_missing)}, ensure_ascii=False), flush=True)
    if not args.repair or args.dry_run:
        return 0
    if not provider or evidence['target_symbols'] is None:
        parser.error('repair requires current listing and target-day evidence plus Tushare credentials')
    result = repair_coverage(storage, provider, rows, evidence['listings'], job_id=args.job_id, limit=args.limit)
    save_audit(storage, target, scan())
    print(json.dumps({'job_id': result['job_id'], 'completed': len(result['completed']), 'failed': result['errors'],
                      'excluded': result['excluded_reasons']}, ensure_ascii=False), flush=True)
    return int(bool(result['errors']))


if __name__ == '__main__':
    raise SystemExit(main())
