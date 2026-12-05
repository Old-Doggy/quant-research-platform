"""Build the two trend strategy demos from the bundled local bars."""

from pathlib import Path
from time import perf_counter

from api.services.run_context import extract_context
from api.services.run_store import RunStore
from portfolio_app.data import read_market_file
from portfolio_app.research import run_single_stock_research
from portfolio_app.research_dataset import dataset_metadata
from portfolio_app.research_result_cache import build_data_fingerprint
from portfolio_app.sensitivity import build_single_stock_sensitivity_report
from portfolio_app.single_stock_performance import build_single_stock_performance
from portfolio_app.strategy_result_details import (
    build_strategy_result_details, build_strategy_result_payload, create_strategy_archive,
)


RUN_ID = 'run-strategy-alt'
PARENT_ID = 'run-full-demo'
SAMPLE = Path(__file__).resolve().parents[2] / 'portfolio_app/sample_data/quant_demo_single_symbol.csv'


def build_full_strategy_payload():
    """Build the baseline trend archive from the bundled single-symbol sample."""
    return build_trend_strategy_payload(
        read_market_file(SAMPLE), limitations=['Offline historical research simulation'],
    )


def build_trend_strategy_payload(frame, *, limitations, params=None):
    """Archive a trend run on the supplied history and optional parameters."""
    metadata = dataset_metadata(frame)
    research = run_single_stock_research(frame, strategy_key='trend', params=params, transaction_cost=.001)
    performance = build_single_stock_performance(research.frame, transaction_cost=.001)
    details = build_strategy_result_details(research.trade_events, initial_cash=100_000.)
    sensitivity = build_single_stock_sensitivity_report(
        frame, 'trend', params=params, transaction_cost=.001, transaction_costs=(0., .001, .002),
        slippage_bps=(0., 5., 10.), execution_policies=('next_day_close', 'next_day_open'),
        start_date=frame.trade_date.min(), end_date=frame.trade_date.max()).to_dict('records')
    result_payload = build_strategy_result_payload(
        metrics=research.metrics, performance=performance, details=details,
        strategy_config=research.strategy_config, research_diagnostics=research.diagnostics,
        run_manifest=research.diagnostics['run_manifest'], integrity=research.diagnostics['integrity'],
        limitations=limitations, sensitivity=sensitivity)
    archive = create_strategy_archive(
        strategy={'strategy_id': 'trend', 'config': research.strategy_config},
        dataset={'dataset_id': metadata['dataset_id'], 'data_version': metadata['version'],
                 'symbol': str(frame.symbol.iloc[0]), 'rows': len(frame),
                 'coverage_start': str(frame.trade_date.min().date()),
                 'coverage_end': str(frame.trade_date.max().date()),
                 'content_hash': build_data_fingerprint(frame)},
        execution={'mode': 'offline_research_simulation',
                   'execution_lag_days': int(research.strategy_config['execution_lag_days']),
                   'execution_policy': str(research.strategy_config['execution_policy']),
                   'transaction_cost': .001, 'slippage_bps': 0., 'initial_cash': 100_000.},
        result={'performance': performance, 'details': details, 'sensitivity': sensitivity},
        limitations=limitations)
    result_payload['archive'] = archive
    payload = {'workspace': 'strategy', 'metrics': research.metrics,
               'run_manifest': research.diagnostics['run_manifest'], 'result_payload': result_payload}
    return payload


def save_strategy_alt(store):
    existing = store.get(RUN_ID)
    if existing is not None:
        if existing['kind'] != 'strategy':
            raise RuntimeError(f'{RUN_ID} belongs to a different kind')
        return existing
    parent = store.get(PARENT_ID)
    if parent is None or parent['kind'] != 'strategy':
        raise RuntimeError(f'Missing strategy archive: {PARENT_ID}')
    archive = parent['result']['result_payload']['archive']['manifest']
    dataset, execution, strategy = (archive[key] for key in ('dataset', 'execution', 'strategy'))
    frame = read_market_file(SAMPLE)
    if (set(frame.symbol) != {'SYNTH_SINGLE'} or dataset['symbol'] != 'SYNTH_SINGLE'
            or dataset['content_hash'] != build_data_fingerprint(frame) or strategy['strategy_id'] != 'trend'
            or execution['execution_policy'] != 'next_day_close' or execution['execution_lag_days'] != 1
            or execution['slippage_bps'] != 0):
        raise RuntimeError('Alternate run requires the same demo data and execution assumptions')
    cost = execution['transaction_cost']
    params = {'fast_window': 10, 'slow_window': 40}
    started = perf_counter()
    research = run_single_stock_research(frame, strategy_key='trend', params=params, transaction_cost=cost)
    performance = build_single_stock_performance(research.frame, transaction_cost=cost)
    details = build_strategy_result_details(research.trade_events, initial_cash=execution['initial_cash'])
    sensitivity = build_single_stock_sensitivity_report(
        frame, 'trend', params=params, transaction_cost=cost, transaction_costs=(0., cost, cost * 2),
        slippage_bps=(0., 5., 10.), execution_policies=('next_day_close', 'next_day_open'),
        start_date=frame.trade_date.min(), end_date=frame.trade_date.max(),
    ).to_dict('records')
    limitations = ['离线历史研究模拟。']
    manifest = research.diagnostics['run_manifest']
    result = build_strategy_result_payload(
        metrics=research.metrics, performance=performance, details=details,
        strategy_config=research.strategy_config, research_diagnostics=research.diagnostics,
        run_manifest=manifest, integrity=research.diagnostics['integrity'], limitations=limitations,
        sensitivity=sensitivity,
    )
    result['archive'] = create_strategy_archive(
        strategy={'strategy_id': 'trend', 'config': research.strategy_config}, dataset=dataset,
        execution=execution, result={'performance': performance, 'details': details, 'sensitivity': sensitivity},
        limitations=limitations,
    )
    payload = {'workspace': 'strategy', 'title': '趋势跟踪 · SYNTH_SINGLE · 10/40',
               'metrics': research.metrics, 'run_manifest': manifest, 'result_payload': result}
    context = extract_context(payload)
    if any(context.get(key) != parent['context'].get(key) for key in ('dataset_id', 'version', 'as_of', 'symbols')):
        raise RuntimeError('Alternate run context differs from its baseline')
    context['duration_ms'] = round((perf_counter() - started) * 1000)
    if not store.save(RUN_ID, kind='strategy', payload=payload, context=context):
        raise RuntimeError(f'Could not save {RUN_ID}')
    run = store.get(RUN_ID)
    if run is None:
        raise RuntimeError(f'Could not read {RUN_ID}')
    return run


if __name__ == '__main__':
    run = save_strategy_alt(RunStore())
    print(run['run_id'], run['context'])
