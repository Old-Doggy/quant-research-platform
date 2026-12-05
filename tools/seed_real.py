"""Archive specified real-data runs from local qfq parquet files, read-only."""

import argparse
from dataclasses import replace
import json
import math
from pathlib import Path
from statistics import mean, stdev
import sys
from time import perf_counter

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ''):
    sys.path.insert(0, str(ROOT))

from api.services.factor_strategy import load_factor_source
from api.services.local_catalog import DATASET_ID, VERSION, local_root
from api.services.run_context import extract_context
from api.services.run_store import RunStore
from api.services.strategy_demo import build_trend_strategy_payload
from portfolio_app.data import load_local_symbol
from portfolio_app.factor_compute import BASIC_FACTOR_SPECS
from portfolio_app.factor_research_job import FactorResearchJobService
from portfolio_app.factor_workspace import FactorResearchConfig
from portfolio_app.offline_execution import ExecutionSpec
from portfolio_app.portfolio_recipe import PortfolioRecipe
from portfolio_app.portfolio_workspace import LIMITATIONS, run_portfolio_workspace
from portfolio_app.research_jobs import JobStatus


RUN_ID = 'run-real-000001'
ALT_RUN_ID = 'run-real-000001-alt'
FACTOR_RUN_ID = 'run-real-factor'
PORTFOLIO_RUN_ID = 'run-real-portfolio'
FACTOR_30_RUN_ID = 'run-real-factor-30'
FACTOR_VOLATILITY_RUN_ID = 'run-real-factor-30-vol'
FACTOR_DECAY_RUN_ID = 'run-real-factor-decay'
DECAY_HORIZONS = (1, 5, 10, 20)
PORTFOLIO_30_RUN_ID = 'run-real-portfolio-30'
SYMBOL = '000001.SZ'
SYMBOLS = ('000001.SZ', '000002.SZ', '600000.SH', '600036.SH')
START = '2023-01-03'
END = '2024-02-26'
MULTI_START = '2025-07-01'
MULTI_END = '2026-05-06'
CONSTITUENT_AS_OF = '20250630'
MIN_MULTI_ROWS = 180
MULTI_MIN_ASSETS = 20
MULTI_DISPLAY_NAME = '本地行情 · CSI300 30 标的（2025-06-30 成分）'
MULTI_30_CONTEXT = {
    'dataset_id': DATASET_ID, 'version': 'qfq-2026-05-06', 'as_of': '2026-05-06',
    'source': 'local_data', 'constituent_as_of': '2025-06-30',
    'display_name': MULTI_DISPLAY_NAME, 'bar_period': '1d', 'price_mode': VERSION,
}
CONTEXT = {'dataset_id': DATASET_ID, 'version': f'{VERSION}-{END}', 'as_of': END,
           'source': 'local_data', 'symbols': [SYMBOL], 'display_name': f'本地行情 · {SYMBOL}'}
ALT_CONTEXT = {**CONTEXT, 'display_name': f'本地行情 · {SYMBOL} · 10/40'}
MULTI_CONTEXT = {'dataset_id': DATASET_ID, 'version': f'{VERSION}-{END}', 'as_of': END,
                 'source': 'local_data', 'symbols': list(SYMBOLS), 'bar_period': '1d',
                 'price_mode': VERSION}


def _existing(store, run_id, kind, expected_context):
    run = store.get(run_id)
    if run is None:
        path = store.root / run_id
        if path.exists() or path.is_symlink():
            raise RuntimeError(f'{run_id} already exists and is unreadable')
        return None
    if run['kind'] != kind or any(run['context'].get(key) != value
                                  for key, value in expected_context.items()):
        raise RuntimeError(f'{run_id} is occupied by an archive with different context')
    print(run_id, 'existing', json.dumps(_summary(run), ensure_ascii=False))
    return run


def _summary(run):
    result = run.get('result') or {}
    payload = result.get('result_payload') or {}
    if run['kind'] == 'factor':
        result = payload or result
    details = payload.get('details') or {}
    baseline = result.get('baseline') or {}
    overview = result.get('overview') or {}
    ic_rows = (result.get('analysis') or {}).get('ic_series') or []
    valid_ic_rows = [row for row in ic_rows
                     if row.get('status') == 'ok' and isinstance(row.get('ic'), (int, float))]
    cross_sections = [row.get('valid_n') for row in valid_ic_rows
                      if isinstance(row.get('valid_n'), (int, float))]
    ic_values = [row['ic'] for row in valid_ic_rows]
    ic_mean = float(pd.Series(ic_values).mean()) if ic_values else None
    ic_std = float(pd.Series(ic_values).std(ddof=1)) if len(ic_values) > 1 else None
    icir = ic_mean / ic_std if ic_mean is not None and ic_std else None
    ledger = baseline.get('ledger') or []
    last = ledger[-1] if ledger else {}
    accounting_delta = None
    if all(isinstance(last.get(key), (int, float)) for key in ('cash', 'positions_value', 'nav')):
        accounting_delta = last['cash'] + last['positions_value'] - last['nav']
    position_rows = baseline.get('positions') or []
    terminal_date = last.get('trade_date')
    terminal_positions = [row for row in position_rows if row.get('trade_date') == terminal_date]
    turnover = [row.get('turnover') for row in ledger if isinstance(row.get('turnover'), (int, float))]
    return {
        'kind': run['kind'], 'context': run['context'], 'metrics': result.get('metrics') or baseline.get('metrics'),
        'trades': len(details.get('trades') or []), 'orders': len(baseline.get('orders') or []),
        'fills': len(baseline.get('fills') or []),
        'factor_valid_days': overview.get('valid_ic_sessions'),
        'median_cross_section': float(pd.Series(cross_sections).median()) if cross_sections else None,
        'ic_mean': ic_mean, 'icir': icir,
        'nav': last.get('nav'), 'accounting_delta': accounting_delta,
        'terminal_position_count': len(terminal_positions),
        'cash_weight': last.get('cash_weight'),
        'concentration_hhi': (baseline.get('risk') or {}).get('concentration_hhi'),
        'turnover_total': float(pd.Series(turnover).sum()) if turnover else None,
    }


def _local_window(symbol):
    frame = load_local_symbol(local_root(), symbol, adjusted=VERSION)
    frame = frame.loc[frame.symbol.eq(symbol) & frame.trade_date.between(START, END)].copy()
    if frame.empty or (frame.trade_date.min().date().isoformat(), frame.trade_date.max().date().isoformat()) != (START, END):
        raise ValueError(f'{symbol} local qfq input does not cover {START} through {END}')
    frame.attrs['research_dataset'] = {
        'dataset_id': DATASET_ID, 'version': f'{VERSION}-{END}',
        'source_kind': 'local_market', 'price_basis': VERSION,
    }
    return frame


def _publish(store, run_id, kind, payload, context):
    if not store.save(run_id, kind=kind, payload=payload, context=context):
        raise RuntimeError(f'Could not save {run_id}')
    run = store.get(run_id)
    if run is None or run['kind'] != kind or any(run['context'].get(key) != value
                                                 for key, value in context.items() if key != 'duration_ms'):
        raise RuntimeError(f'Could not verify saved run {run_id}')
    print(run_id, 'created', json.dumps(_summary(run), ensure_ascii=False))
    return run


def save_base_strategy(store):
    existing = _existing(store, RUN_ID, 'strategy', CONTEXT)
    if existing is not None:
        return existing
    started = perf_counter()
    frame = _local_window(SYMBOL)
    payload = build_trend_strategy_payload(frame, limitations=[
        '本地前复权日线、单标的固定区间离线模拟。',
        '前复权源文件的历史版本与时点可得性未经验证。',
    ])
    payload['title'] = f'趋势跟踪 · {SYMBOL}'
    context = {**extract_context(payload), **CONTEXT, 'bar_period': '1d', 'price_mode': VERSION,
               'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, RUN_ID, 'strategy', payload, context)


def save_strategy_alt(store):
    existing = _existing(store, ALT_RUN_ID, 'strategy', ALT_CONTEXT)
    if existing is not None:
        return existing
    started = perf_counter()
    frame = _local_window(SYMBOL)
    payload = build_trend_strategy_payload(
        frame, params={'fast_window': 10, 'slow_window': 40}, limitations=[
            '本地前复权日线、单标的固定区间离线模拟。',
            '前复权源文件的历史版本与时点可得性未经验证。',
        ])
    payload['title'] = f'趋势跟踪 · {SYMBOL} · 10/40'
    context = {**extract_context(payload), **ALT_CONTEXT, 'bar_period': '1d', 'price_mode': VERSION,
               'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, ALT_RUN_ID, 'strategy', payload, context)


def save_factor(store):
    existing = _existing(store, FACTOR_RUN_ID, 'factor', MULTI_CONTEXT | {
        'display_name': '本地行情 · 4 标的因子',
    })
    if existing is not None:
        return existing
    started = perf_counter()
    frames = [_local_window(symbol) for symbol in SYMBOLS]
    frame = pd.concat(frames, ignore_index=True).sort_values(['trade_date', 'symbol']).reset_index(drop=True)
    frame.attrs['research_dataset'] = frames[0].attrs['research_dataset']
    config = FactorResearchConfig(
        factor_id='basic.return_5d', dataset_id=DATASET_ID, date_start=START, date_end=END,
        label_horizon_sessions=5, quantiles=2, min_assets_per_date=2, max_missing_ratio=.6,
        disclosure_mode='private_local',
    )
    job = FactorResearchJobService(specs=BASIC_FACTOR_SPECS).submit(frame, config)
    if job.status is not JobStatus.SUCCEEDED or job.result is None:
        raise RuntimeError(f'Real factor run failed: {job.error or job.status}')
    payload = {**job.result, 'title': '5 日收益率 · basic.return_5d · 本地 4 标的'}
    context = {**extract_context(payload), **MULTI_CONTEXT, 'display_name': '本地行情 · 4 标的因子',
               'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, FACTOR_RUN_ID, 'factor', payload, context)


def _records(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict('records')


def save_portfolio(store):
    existing = _existing(store, PORTFOLIO_RUN_ID, 'portfolio', MULTI_CONTEXT | {
        'display_name': '本地行情 · 四标的等权 · 趋势组合',
    })
    if existing is not None:
        return existing
    started = perf_counter()
    loaded = {symbol: _local_window(symbol) for symbol in SYMBOLS}
    sessions = set.intersection(*(set(frame.trade_date) for frame in loaded.values()))
    if not sessions or max(sessions).date().isoformat() != END:
        raise ValueError('The four-symbol portfolio has no common data on the requested as_of date')
    frames = {symbol: frame.loc[frame.trade_date.isin(sessions)].copy()
              for symbol, frame in loaded.items()}
    recipe = PortfolioRecipe.from_dict({
        'recipe_id': 'real-four-symbol-equal-weight',
        'target_weights': dict.fromkeys(SYMBOLS, 1 / len(SYMBOLS)),
        'cash_weight': 0, 'lot_size': 100, 'missing_leg_policy': 'fail',
    })
    spec = ExecutionSpec('next_close', 'close', 'next_close', 10, 0, 'cn_stock')
    result = run_portfolio_workspace(
        frames, recipe=recipe, spec=spec, strategy_key='trend', params=None, initial_cash=100_000,
    )
    accounting = result.accounting
    baseline = {
        'inputs': result.inputs, 'config': result.config, 'metrics': result.metrics,
        'ledger': _records(accounting.ledger), 'positions': _records(result.positions),
        'orders': result.orders, 'fills': result.fills,
        'symbol_contribution': _records(accounting.symbol_contribution),
        'risk': accounting.risk, 'diagnostics': accounting.diagnostics,
        'limitations': [*LIMITATIONS,
                        '仅使用四只标的的共同观测交易日；组合为离线等权趋势策略模拟。'],
    }
    payload = {
        'workspace': 'portfolio', 'title': '本地四标的等权 · 趋势组合',
        'metrics': result.metrics, 'run_manifest': result.inputs['run_manifest'], 'baseline': baseline,
    }
    json.dumps(payload, allow_nan=False)
    context = {**extract_context(payload), **MULTI_CONTEXT,
               'display_name': '本地行情 · 四标的等权 · 趋势组合',
               'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, PORTFOLIO_RUN_ID, 'portfolio', payload, context)


def select_multi_constituents():
    weights_path = ROOT / 'data' / 'index_weights' / 'weight_000300.SH.parquet'
    weights = pd.read_parquet(weights_path)
    dated = weights.loc[weights['trade_date'].astype(str).eq(CONSTITUENT_AS_OF),
                        ['con_code', 'weight']]
    if dated.empty:
        raise ValueError(f'No CSI300 weights found for {CONSTITUENT_AS_OF}')
    dated = dated.sort_values(['weight', 'con_code'], ascending=[False, True], kind='mergesort')

    selected = []
    for row in dated.itertuples(index=False):
        symbol = str(row.con_code)
        try:
            frame = load_local_symbol(ROOT / 'data', symbol, adjusted=VERSION)
        except FileNotFoundError:
            continue
        period = frame.loc[frame['symbol'].eq(symbol) & frame['trade_date'].between(
            pd.Timestamp(MULTI_START), pd.Timestamp(MULTI_END))]
        actual_rows = int(len(period))
        if actual_rows < MIN_MULTI_ROWS:
            continue
        selected.append({'symbol': symbol, 'weight': float(row.weight), 'rows': actual_rows})
        if len(selected) == 30:
            break

    if len(selected) < MULTI_MIN_ASSETS:
        raise ValueError(f'Only {len(selected)} eligible constituents, fewer than min_assets_per_date={MULTI_MIN_ASSETS}')
    return selected


def _write_constituents(constituents):
    output = ROOT / 'docs' / 'visual' / 'assets' / 'step-m13' / 'constituents.json'
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'index': '000300.SH', 'constituent_as_of': '2025-06-30',
        'period': {'start': MULTI_START, 'end': MULTI_END},
        'minimum_rows': MIN_MULTI_ROWS, 'selected_count': len(constituents),
        'selection': 'weight descending, con_code ascending for ties',
        'constituents': constituents,
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('constituents', output.relative_to(ROOT), len(constituents))


def _multi_window(symbol):
    frame = load_local_symbol(ROOT / 'data', symbol, adjusted=VERSION)
    frame = frame.loc[frame['symbol'].eq(symbol) & frame['trade_date'].between(
        pd.Timestamp(MULTI_START), pd.Timestamp(MULTI_END))].copy()
    if len(frame) < MIN_MULTI_ROWS:
        raise ValueError(f'{symbol} has {len(frame)} rows in {MULTI_START} through {MULTI_END}')
    frame.attrs['research_dataset'] = {
        'dataset_id': DATASET_ID, 'version': 'qfq-2026-05-06',
        'source_kind': 'local_market', 'price_basis': VERSION,
    }
    return frame


def _multi_factor_frame(symbols):
    frames = [_multi_window(symbol) for symbol in symbols]
    frame = pd.concat(frames, ignore_index=True).sort_values(
        ['trade_date', 'symbol']).reset_index(drop=True)
    frame.attrs['research_dataset'] = frames[0].attrs['research_dataset']
    return frame


def _multi_factor_config():
    return FactorResearchConfig(
        factor_id='basic.return_5d', dataset_id=DATASET_ID,
        date_start=MULTI_START, date_end=MULTI_END, label_horizon_sessions=5,
        quantiles=3, min_assets_per_date=MULTI_MIN_ASSETS, max_missing_ratio=.6,
        disclosure_mode='private_local',
    )


def _run_multi_factor(frame, config):
    job = FactorResearchJobService(specs=BASIC_FACTOR_SPECS).submit(frame, config)
    if job.status is not JobStatus.SUCCEEDED or job.result is None:
        raise RuntimeError(f'Factor job h{config.label_horizon_sessions} failed: {job.error or job.status}')
    return job.result


def save_factor_30(store, constituents):
    symbols = [item['symbol'] for item in constituents]
    context = {**MULTI_30_CONTEXT, 'symbols': symbols}
    existing = _existing(store, FACTOR_30_RUN_ID, 'factor', context)
    if existing is not None:
        return existing

    started = perf_counter()
    result = _run_multi_factor(_multi_factor_frame(symbols), _multi_factor_config())
    payload = {**result, 'title': '5 日收益率 · CSI300 30 标的因子'}
    saved_context = {**extract_context(payload), **context,
                     'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, FACTOR_30_RUN_ID, 'factor', payload, saved_context)


def save_factor_volatility(store):
    baseline = store.get(FACTOR_30_RUN_ID)
    if not baseline or baseline['kind'] != 'factor':
        raise RuntimeError(f'Missing factor archive: {FACTOR_30_RUN_ID}')
    base_config = baseline['result']['config']
    base_context = baseline['context']
    symbols = base_context.get('symbols')
    config = _multi_factor_config()
    if (not isinstance(symbols, list) or len(symbols) != 30 or len(set(symbols)) != 30
            or any(base_context.get(key) != val for key, val in MULTI_30_CONTEXT.items())
            or any(base_config.get(key) != val for key, val in config.to_dict().items())
            or not base_config.get('data_version')):
        raise RuntimeError('The baseline archive does not match the requested 30-symbol study')

    config = replace(config, factor_id='basic.realized_volatility_20d')
    title = '20日波动率 · CSI300 30标的'
    context = {**MULTI_30_CONTEXT, 'symbols': symbols, 'display_name': title}
    expected_config = {**config.to_dict(), 'data_version': base_config['data_version']}
    existing = _existing(store, FACTOR_VOLATILITY_RUN_ID, 'factor', context)
    if existing is not None:
        if any(existing['result'].get('config', {}).get(key) != val for key, val in expected_config.items()):
            raise RuntimeError('The volatility archive has a different factor or data version')
        return existing

    started = perf_counter()
    frame, input_source = load_factor_source(baseline, baseline['result'], symbols, {'source': base_config})
    result = _run_multi_factor(frame, config)
    if any(result['config'].get(key) != val for key, val in expected_config.items()):
        raise RuntimeError('Volatility run does not match the expected factor configuration and data')
    payload = {**result, 'title': title}
    saved_context = {**extract_context(payload), **context, 'factor_input_source': input_source,
                     'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, FACTOR_VOLATILITY_RUN_ID, 'factor', payload, saved_context)


def _decay_row(horizon, result):
    values = [row['ic'] for row in result['analysis']['ic_series']
              if row['status'] == 'ok' and row['ic'] is not None and math.isfinite(row['ic'])]
    n = len(values)
    average = mean(values) if n else None
    std = stdev(values) if n > 1 else None
    icir = average / std if std else None
    return {
        'horizon': horizon, 'valid_sessions': n, 'ic_mean': average, 'ic_std': std,
        'icir': icir, 'positive_ratio': sum(value > 0 for value in values) / n if n else None,
        't_stat': icir * math.sqrt(n) if icir is not None else None,
    }


def save_factor_decay(store):
    baseline = store.get(FACTOR_30_RUN_ID)
    config = _multi_factor_config()
    if not baseline or baseline['kind'] != 'factor':
        raise RuntimeError(f'Missing factor archive: {FACTOR_30_RUN_ID}')
    symbols = baseline['context'].get('symbols')
    base_config = baseline['result']['config']
    if (not isinstance(symbols, list) or len(set(symbols)) != 30
            or any(baseline['context'].get(key) != val for key, val in MULTI_30_CONTEXT.items())
            or any(base_config.get(key) != val for key, val in config.to_dict().items())):
        raise RuntimeError('The M13 factor archive does not match the requested 30-symbol study')
    title = 'CSI300 30 标的 · IC 衰减（1/5/10/20日）'
    context = {**MULTI_30_CONTEXT, 'symbols': symbols, 'study': 'ic_decay', 'display_name': title}
    existing = _existing(store, FACTOR_DECAY_RUN_ID, 'factor', context)
    if existing is not None:
        return existing

    started = perf_counter()
    if symbols != [item['symbol'] for item in select_multi_constituents()]:
        raise RuntimeError('Current CSI300 selection differs from the M13 factor archive')
    frame = _multi_factor_frame(symbols)
    h5 = None
    rows = []
    for horizon in DECAY_HORIZONS:
        result = _run_multi_factor(frame, replace(config, label_horizon_sessions=horizon))
        if result['config']['data_version'] != base_config['data_version']:
            raise RuntimeError('Local factor inputs differ from the M13 data fingerprint')
        rows.append(_decay_row(horizon, result))
        if horizon == 5:
            h5 = result
    payload = {'title': title, 'result_payload': {**h5, 'ic_decay': {
        'horizons': list(DECAY_HORIZONS), 'rows': rows, 'note': '重叠前瞻标签，t 值仅作描述性统计。',
    }}}
    context['duration_ms'] = round((perf_counter() - started) * 1000)
    return _publish(store, FACTOR_DECAY_RUN_ID, 'factor', payload, context)


def save_portfolio_30(store, constituents):
    symbols = [item['symbol'] for item in constituents]
    context = {**MULTI_30_CONTEXT, 'symbols': symbols}
    existing = _existing(store, PORTFOLIO_30_RUN_ID, 'portfolio', context)
    if existing is not None:
        return existing

    started = perf_counter()
    loaded = {symbol: _multi_window(symbol) for symbol in symbols}
    sessions = set.intersection(*(set(frame['trade_date']) for frame in loaded.values()))
    if not sessions or max(sessions).date().isoformat() != MULTI_END:
        raise ValueError('The 30-symbol portfolio has no common data on the requested as_of date')
    frames = {symbol: frame.loc[frame['trade_date'].isin(sessions)].copy()
              for symbol, frame in loaded.items()}
    recipe = PortfolioRecipe.from_dict({
        'recipe_id': 'real-csi300-30-equal-weight-2025-06-30',
        'target_weights': dict.fromkeys(symbols, 1 / len(symbols)),
        'cash_weight': 0, 'lot_size': 100, 'missing_leg_policy': 'fail',
    })
    spec = ExecutionSpec('next_close', 'close', 'next_close', 10, 0, 'cn_stock')
    result = run_portfolio_workspace(
        frames, recipe=recipe, spec=spec, strategy_key='trend', params=None,
        initial_cash=10_000_000,
    )
    accounting = result.accounting
    baseline = {
        'inputs': result.inputs, 'config': result.config, 'metrics': result.metrics,
        'ledger': _records(accounting.ledger), 'positions': _records(result.positions),
        'orders': result.orders, 'fills': result.fills,
        'symbol_contribution': _records(accounting.symbol_contribution),
        'risk': accounting.risk, 'diagnostics': accounting.diagnostics,
        'limitations': [*LIMITATIONS,
                        '使用 2025-06-30 CSI300 权重选取的本地 qfq 标的，2025-07-01 至 2026-05-06 共同观测日离线等权趋势模拟。'],
    }
    payload = {
        'workspace': 'portfolio', 'title': 'CSI300 30 标的等权 · 趋势组合',
        'metrics': result.metrics, 'run_manifest': result.inputs['run_manifest'], 'baseline': baseline,
    }
    json.dumps(payload, allow_nan=False)
    saved_context = {**extract_context(payload), **context,
                     'duration_ms': round((perf_counter() - started) * 1000)}
    return _publish(store, PORTFOLIO_30_RUN_ID, 'portfolio', payload, saved_context)


def main():
    parser = argparse.ArgumentParser(description='Archive real local-data runs.')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--multi', action='store_true', help='seed the authorized CSI300 30-symbol runs')
    mode.add_argument('--ic-decay', action='store_true', help='archive the CSI300 IC decay study')
    mode.add_argument('--factor-volatility', action='store_true', help='archive the CSI300 volatility factor')
    args = parser.parse_args()
    destination = ROOT / 'runtime_io' / 'web_runs'
    if destination.resolve() != destination:
        raise RuntimeError('Real run storage must resolve inside the repository web_runs directory')
    store = RunStore(destination)
    if args.factor_volatility:
        save_factor_volatility(store)
        return
    if args.ic_decay:
        run = save_factor_decay(store)
        print('ic_decay', json.dumps(run['result']['result_payload']['ic_decay'], ensure_ascii=False))
        return
    if args.multi:
        constituents = select_multi_constituents()
        _write_constituents(constituents)
        factor_run = save_factor_30(store, constituents)
        portfolio_run = save_portfolio_30(store, constituents)
        print('multi_summary', json.dumps({
            'constituent_count': len(constituents),
            'symbols': [item['symbol'] for item in constituents],
            'rows': {item['symbol']: item['rows'] for item in constituents},
            'factor': _summary(factor_run), 'portfolio': _summary(portfolio_run),
        }, ensure_ascii=False))
        return
    save_base_strategy(store)
    save_strategy_alt(store)
    save_factor(store)
    save_portfolio(store)


if __name__ == '__main__':
    main()

