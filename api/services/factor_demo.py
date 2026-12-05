"""Seed the local web run store from the repository's factor demo bars."""

from pathlib import Path
from time import perf_counter

from api.services.run_context import extract_context
from api.services.run_store import RunStore
from portfolio_app.data import read_market_file
from portfolio_app.factor_compute import BASIC_FACTOR_SPECS
from portfolio_app.factor_research_job import FactorResearchJobService
from portfolio_app.factor_workspace import FactorResearchConfig
from portfolio_app.research_dataset import dataset_metadata
from portfolio_app.research_jobs import JobStatus


RUN_ID = 'run-factor-demo'
SAMPLE = Path(__file__).resolve().parents[2] / 'portfolio_app' / 'sample_data' / 'quant_demo_multi_symbol.csv'


def save_factor_demo(store: RunStore) -> dict:
    existing = store.get(RUN_ID)
    if existing is not None:
        if existing['kind'] != 'factor':
            raise RuntimeError(f'{RUN_ID} is already used by a different run kind')
        return existing

    frame = read_market_file(SAMPLE)
    metadata = dataset_metadata(frame)
    config = FactorResearchConfig(
        factor_id='basic.return_5d',
        dataset_id=metadata['dataset_id'],
        date_start=frame.trade_date.min().date().isoformat(),
        date_end=frame.trade_date.max().date().isoformat(),
        label_horizon_sessions=5,
        quantiles=2,
        min_assets_per_date=2,
        max_missing_ratio=.6,
        disclosure_mode='private_local',
    )
    service = FactorResearchJobService(specs=BASIC_FACTOR_SPECS)
    started = perf_counter()
    job = service.submit(frame, config)
    duration_ms = round((perf_counter() - started) * 1000)
    if job.status is not JobStatus.SUCCEEDED or job.result is None:
        raise RuntimeError(f'Factor demo failed: {job.error or job.status}')
    payload = {**job.result, 'title': '5 日收益率 · basic.return_5d'}
    context = {**extract_context(payload), 'duration_ms': duration_ms}
    if not store.save(RUN_ID, kind='factor', payload=payload, context=context):
        raise RuntimeError(f'Could not save {RUN_ID}')
    run = store.get(RUN_ID)
    if run is None or run['kind'] != 'factor':
        raise RuntimeError(f'Could not read saved factor run {RUN_ID}')
    return run


if __name__ == '__main__':
    import json

    run = save_factor_demo(RunStore())
    print(json.dumps({key: run[key] for key in ('run_id', 'kind', 'context')}, ensure_ascii=False))
