"""Publish an immutable portfolio demo from the bundled local bars."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from api.services.run_context import extract_context
from api.services.run_store import RunStore
from portfolio_app.data import read_market_file
from portfolio_app.offline_execution import ExecutionSpec
from portfolio_app.portfolio_recipe import PortfolioRecipe
from portfolio_app.portfolio_workspace import LIMITATIONS, run_portfolio_workspace
from portfolio_app.research_dataset import dataset_metadata
from portfolio_app.research_result_cache import build_data_fingerprint


RUN_ID = 'run-portfolio-demo'
SAMPLE_DIR = Path(__file__).resolve().parents[2] / 'portfolio_app/sample_data'
SAMPLE = SAMPLE_DIR / 'quant_demo_multi_symbol.csv'
LINKED_RUN_ID = 'run-portfolio-linked'
PARENT_RUN_ID = 'run-full-demo'


def _records(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict('records')


def save_portfolio_demo(store: RunStore):
    existing = store.get(RUN_ID)
    if existing is not None:
        if existing['kind'] != 'portfolio':
            raise RuntimeError(f'{RUN_ID} belongs to a different kind')
        return existing

    frame = read_market_file(SAMPLE)
    frame.attrs['research_dataset'] = dataset_metadata(frame)
    frames = {symbol: bars.copy() for symbol, bars in frame.groupby('symbol')}
    sessions = set.intersection(*(set(bars.trade_date) for bars in frames.values()))
    frames = {symbol: bars.loc[bars.trade_date.isin(sessions)].copy() for symbol, bars in frames.items()}
    spec = ExecutionSpec('next_close', 'close', 'next_close', 10, 0, 'cn_stock')
    return _save(
        store, RUN_ID, frames, spec, 'trend', None, 100_000, '四标的等权 · 趋势组合',
        ['仅使用四只标的均有实际观测的共同交易日；下一会话指该样本的下一共同观测日。'],
    )


def save_linked_portfolio(store: RunStore):
    parent = store.get(PARENT_RUN_ID)
    if parent is None or parent['kind'] != 'strategy':
        raise RuntimeError(f'Missing strategy archive: {PARENT_RUN_ID}')
    archive = parent['result']['result_payload']['archive']['manifest']
    strategy, dataset, execution = (archive[key] for key in ('strategy', 'dataset', 'execution'))
    frame = read_market_file(SAMPLE_DIR / 'quant_demo_single_symbol.csv')
    symbol = dataset['symbol']
    if (symbol != 'SYNTH_SINGLE' or set(frame.symbol) != {symbol}
            or build_data_fingerprint(frame) != dataset['content_hash']
            or strategy['strategy_id'] != 'trend'
            or execution['execution_policy'] != 'next_day_close' or execution['execution_lag_days'] != 1):
        raise RuntimeError('The linked demo requires the exact parent dataset and trend execution policy')
    frame.attrs['research_dataset'] = {
        **dataset_metadata(frame), 'dataset_id': dataset['dataset_id'], 'version': dataset['data_version'],
    }
    spec = ExecutionSpec('next_close', 'close', 'next_close',
                         execution['transaction_cost'] * 10_000, execution['slippage_bps'], 'cn_stock')
    return _save(store, LINKED_RUN_ID, {symbol: frame}, spec, strategy['strategy_id'],
                 strategy['config']['parameters'], execution['initial_cash'], '单标的组合', [],
                 parent_context=parent['context'])


def _save(store, run_id, frames, spec, strategy_key, params, initial_cash, title, limitations, *, parent_context=None):
    existing = store.get(run_id)
    if existing is not None:
        if existing['kind'] != 'portfolio' or (parent_context is not None
                                                  and existing['context'].get('parent_run_id') != PARENT_RUN_ID):
            raise RuntimeError(f'Unexpected archived run: {run_id}')
        return existing
    recipe = PortfolioRecipe.from_dict({
        'recipe_id': 'web-portfolio-linked' if parent_context is not None else 'web-portfolio-demo',
        'target_weights': dict.fromkeys(frames, 1 / len(frames)),
        'cash_weight': 0, 'lot_size': 100, 'missing_leg_policy': 'fail',
    })
    started = perf_counter()
    result = run_portfolio_workspace(frames, recipe=recipe, spec=spec,
                                     strategy_key=strategy_key, params=params, initial_cash=initial_cash)
    duration = round((perf_counter() - started) * 1000)
    accounting = result.accounting
    baseline = {
        'inputs': result.inputs, 'config': result.config, 'metrics': result.metrics,
        'ledger': _records(accounting.ledger), 'positions': _records(result.positions),
        'orders': result.orders, 'fills': result.fills,
        'symbol_contribution': _records(accounting.symbol_contribution),
        'risk': accounting.risk, 'diagnostics': accounting.diagnostics, 'limitations': [*LIMITATIONS, *limitations],
    }
    payload = {
        'workspace': 'portfolio', 'title': title, 'metrics': result.metrics,
        'run_manifest': result.inputs['run_manifest'], 'baseline': baseline,
    }
    json.dumps(payload, allow_nan=False)
    context = {**extract_context(payload), 'duration_ms': duration}
    if parent_context is not None:
        if any(context[key] != parent_context.get(key) for key in ('dataset_id', 'version', 'as_of', 'symbols')):
            raise RuntimeError('Linked run does not match the parent dataset, period and universe')
        context['parent_run_id'] = PARENT_RUN_ID
    if not store.save(run_id, kind='portfolio', payload=payload, context=context):
        raise RuntimeError(f'Could not save {run_id}')
    run = store.get(run_id)
    if run is None or run['kind'] != 'portfolio':
        raise RuntimeError(f'Could not read {run_id}')
    return run


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--linked', action='store_true', help='Seed the single-symbol portfolio from its archived strategy')
    save = save_linked_portfolio if parser.parse_args().linked else save_portfolio_demo
    demo = save(RunStore())
    print(json.dumps({key: demo[key] for key in ('run_id', 'kind', 'context')}, ensure_ascii=False))
