"""Read exact archived inputs and publish a simulated factor strategy as a portfolio."""

from collections import defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
from time import perf_counter

from fastapi import HTTPException
import pandas as pd

from api.services.factor_demo import SAMPLE
from api.services.local_catalog import local_root
from portfolio_app.data import load_local_symbol, read_market_file
from portfolio_app.factor_rank_strategy import run_factor_strategy
from portfolio_app.market_update.jobs import local_updater
from portfolio_app.offline_execution import ExecutionSpec
from portfolio_app.portfolio_workspace import LIMITATIONS
from portfolio_app.research_result_cache import build_data_fingerprint


class SourceVersionMismatch(ValueError):
    pass


def _factor_frame(frames, symbols, config, dataset=None):
    window = [frame.loc[frame.symbol.eq(symbol) & frame.trade_date.between(
        config['date_start'], config['date_end'])] for symbol, frame in zip(symbols, frames, strict=True)]
    frame = pd.concat(window, ignore_index=True).sort_values(['trade_date', 'symbol']).reset_index(drop=True)
    if dataset is not None:
        frame.attrs['research_dataset'] = dataset
    return frame


def _backup_frames(root, symbols, archived_at):
    """Reconstruct the pre-update files from the first backup per symbol after archival."""
    runtime = local_updater().storage.runtime
    backups = defaultdict(list)
    for path in (runtime / 'runs').glob('*.json'):
        if not re.fullmatch(r'[0-9a-f]{32}', path.stem):
            continue
        try:
            job = json.loads(path.read_text(encoding='utf-8'))
            if Path(job['data_root']).resolve() != root:
                continue
            updated = datetime.fromisoformat(job['created_at'])
            if updated <= archived_at:
                continue
        except (OSError, KeyError, ValueError, TypeError):
            continue
        for symbol in symbols:
            candidate = runtime / 'backup' / path.stem / 'qfq' / f'{symbol}.parquet'
            if candidate.is_file() and candidate.resolve() == candidate:
                backups[symbol].append((updated, candidate))
    return {symbol: min(choices)[1] for symbol, choices in backups.items()}


def _load_qfq(root, symbols):
    frames = {}
    for symbol in symbols:
        try:
            frames[symbol] = load_local_symbol(root, symbol, adjusted='qfq')
        except (OSError, ValueError):
            continue
    return frames


def load_factor_source(run, result, symbols, draft):
    config = result.get('config') or {}
    context = run['context']
    expected = draft['source']['data_version']
    dataset_id = draft['source']['dataset_id']
    if context.get('dataset_id') != dataset_id or not all(config.get(key) for key in ('date_start', 'date_end')):
        raise SourceVersionMismatch('归档缺少可核验的数据集或研究区间')
    if dataset_id == 'seeded-demo':
        demo = read_market_file(SAMPLE)
        window = demo.loc[demo.symbol.isin(symbols) & demo.trade_date.between(config['date_start'], config['date_end'])]
        if sorted(window.symbol.unique()) == symbols:
            chronological = window.sort_values(['trade_date', 'symbol']).reset_index(drop=True)
            for frame in (window, chronological):
                if build_data_fingerprint(frame) == expected:
                    return frame, 'demo_sample'
    elif dataset_id == 'local-daily':
        if not all(re.fullmatch(r'[0-9]{6}\.(?:SH|SZ|BJ)', symbol) for symbol in symbols):
            raise ValueError('归档含无效标的')
        if context.get('version') != f"qfq-{config['date_end']}" or context.get('as_of') != config['date_end']:
            raise SourceVersionMismatch('归档数据版本、截至日期与因子区间不一致')
        root = local_root()
        dataset = {'dataset_id': dataset_id, 'version': context['version'],
                   'source_kind': 'local_market', 'price_basis': 'qfq'}
        current = _load_qfq(root, symbols)
        if len(current) == len(symbols):
            frame = _factor_frame([current[s] for s in symbols], symbols, config, dataset)
            if build_data_fingerprint(frame) == expected:
                return frame, 'current_qfq'

        snapshot_root = os.environ.get('PORTFOLIO_FACTOR_SNAPSHOT_DIR')
        if snapshot_root:
            snapshot = _load_qfq(Path(snapshot_root).expanduser(), symbols)
            if len(snapshot) == len(symbols):
                frame = _factor_frame([snapshot[s] for s in symbols], symbols, config, dataset)
                if build_data_fingerprint(frame) == expected:
                    return frame, 'retained_snapshot'

        backups = _backup_frames(root, symbols, datetime.fromisoformat(run['created_at']))
        if backups and all(symbol in backups or symbol in current for symbol in symbols):
            try:
                frames = [read_market_file(backups[s]) if s in backups else current[s] for s in symbols]
            except (OSError, ValueError):
                raise SourceVersionMismatch('因子运行的历史行情备份无法读取，未执行模拟') from None
            frame = _factor_frame(frames, symbols, config, dataset)
            if build_data_fingerprint(frame) == expected:
                return frame, 'updater_backup'
    raise SourceVersionMismatch('输入数据与因子归档版本不一致，未执行模拟')


def _records(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict('records')


def _available_at(value):
    # Parse a compact calendar date as a date, never as epoch nanoseconds.
    try:
        stamp = pd.Timestamp(str(value))
    except (TypeError, ValueError, OverflowError):
        return pd.NaT
    return stamp.tz_convert('Asia/Shanghai').tz_localize(None) if stamp.tzinfo else stamp


def _availability_issues(frame, basis):
    # The frame has already matched the source fingerprint. Verify the full
    # source cross-section, since even a stock never bought can affect ranks.
    fields = ['factor_available_at']
    if basis == 'qfq':
        fields.append('adjustment_anchor_available_at')
    timing = frame.reindex(columns=fields).apply(
        lambda column: column.map({value: _available_at(value) for value in column.dropna().unique()})
    ).astype('datetime64[ns]')
    decision_close = frame['trade_date'].dt.normalize() + pd.Timedelta(hours=15)
    invalid = timing.isna().any(axis=1) | timing.gt(decision_close, axis=0).any(axis=1)
    issues = frame.loc[invalid, ['symbol', 'trade_date']].copy()
    available = timing.max(axis=1, skipna=False)
    issues['factor_available_at'] = available.loc[invalid].map(
        lambda value: value.isoformat() if pd.notna(value) else None
    )
    issues['decision_date'] = issues.pop('trade_date').dt.strftime('%Y-%m-%d')
    return issues.to_dict('records')


def _strategy_integrity(fills, issues, basis):
    by_date = defaultdict(list)
    for issue in issues:
        by_date[issue['decision_date']].append(issue)
    reasons = []
    suspicious = 0
    for fill in fills:
        rows = by_date.get(fill['decision_date'])
        if rows:
            suspicious += 1
            # Prefer the traded symbol's proof when it failed. Otherwise a
            # different symbol's missing proof affects the same ranking.
            issue = next((row for row in rows if row['symbol'] == fill['symbol']), rows[0])
            reasons.append({'trade_id': fill['fill_id'], **issue})
    if issues and not reasons:
        # An incomplete cross-section is still blocked for a zero-fill run.
        reasons.append({'trade_id': None, **issues[0]})
    return {'status': 'BLOCKED' if issues else 'VERIFIED', 'lookahead_factor': bool(issues),
            'blocked_reasons': reasons, 'summary': {'trades': len(fills), 'suspicious': suspicious},
            'factor_basis': basis, 'price_basis': basis}


def _require_verified(strict, verified):
    if strict and not verified:
        # Use the existing HTTP error handler without changing the router's
        # default 201 or its version mismatch error.
        raise HTTPException(422, detail={'code': 'FACTOR_AVAILABILITY_UNVERIFIED',
                                        'message': '因子或复权锚点缺少决策时点内的可得性证明'})


def execute_factor_strategy(store, run, result, symbols, draft, assumptions):
    started = perf_counter()
    frame, input_source = load_factor_source(run, result, symbols, draft)
    policy = assumptions['policy']
    spec = ExecutionSpec(policy, {'next_close': 'close', 'next_open': 'open'}[policy], policy,
                         assumptions['cost_bps'], assumptions['slippage_bps'], 'cn_stock')
    identity = {'source_run': run['run_id'], 'selection': draft['selection'],
                'data_version': draft['source']['data_version'], 'execution': assumptions}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True, allow_nan=False).encode()).hexdigest()
    canonical = (run['run_id'] == 'run-real-factor-30' and draft['selection']['top_k'] == 10
                 and draft['selection']['rebalance_frequency'] == 'weekly' and assumptions == {
                     'cost_bps': 10, 'slippage_bps': 0, 'cash_weight': .1, 'policy': 'next_close'})
    run_id = 'run-factor-strategy' if canonical else f'run-factor-strategy-{key[:24]}'
    strict = os.getenv('STRICT_FACTOR_AVAILABILITY') == '1'
    existing = store.get(run_id)
    if existing is not None:
        if existing['kind'] != 'portfolio' or existing['context'].get('execution_key') != key:
            raise RuntimeError('因子策略归档 ID 已占用')
        archived = (existing['result'].get('baseline') or {}).get('integrity') or {}
        _require_verified(strict, archived.get('status') == 'VERIFIED')
        return run_id

    # Both factor and execution currently use the exact same input quotes.
    # The synthetic sample is unadjusted; the local source is explicitly qfq.
    basis = 'raw' if input_source == 'demo_sample' else 'qfq'
    issues = _availability_issues(frame, basis)
    _require_verified(strict, not issues)
    simulated = run_factor_strategy(frame, draft, spec=spec,
                                    cash_weight=assumptions['cash_weight'], initial_cash=100_000)
    accounting = simulated.accounting
    baseline = {
        'inputs': simulated.inputs, 'config': simulated.config, 'metrics': simulated.metrics,
        'ledger': _records(accounting.ledger), 'positions': _records(simulated.positions),
        'orders': simulated.orders, 'fills': simulated.fills,
        'integrity': _strategy_integrity(simulated.fills, issues, basis),
        'symbol_contribution': _records(accounting.symbol_contribution), 'risk': accounting.risk,
        'diagnostics': accounting.diagnostics, 'limitations': list(LIMITATIONS),
    }
    title = f"因子策略 · {len(symbols)} 标的 · Top {draft['selection']['top_k']}"
    payload = {'workspace': 'portfolio', 'title': title, 'metrics': simulated.metrics,
               'baseline': baseline, 'run_manifest': simulated.inputs['run_manifest']}
    context = {**run['context'], 'symbols': symbols, 'display_name': title,
               'source_factor_run_id': run['run_id'], 'factor_input_source': input_source,
               'execution_key': key, 'duration_ms': round((perf_counter() - started) * 1000)}
    if not store.save(run_id, kind='portfolio', payload=payload, context=context):
        raise RuntimeError('因子策略归档写入失败')
    saved = store.get(run_id)
    if (saved is None or saved['kind'] != 'portfolio' or saved['context'].get('execution_key') != key
            or not saved['result'].get('baseline')):
        raise RuntimeError('因子策略归档验证失败')
    integrity = saved['result']['baseline'].get('integrity') or {}
    _require_verified(strict, integrity.get('status') == 'VERIFIED')
    return run_id
