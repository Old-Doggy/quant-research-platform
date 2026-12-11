"""Draft and execute archived factors through the existing research engine."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AliasChoices, BaseModel, Field

from api.deps import get_run_store, run_metadata
from api.services.factor_strategy import SourceVersionMismatch, execute_factor_strategy
from api.services.run_integrity import archive_restriction
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.factor_compute import BASIC_FACTOR_SPECS
from portfolio_app.factor_research_job import FactorResearchJobService


router = APIRouter(prefix='/api/factors')
Frequency = Literal['daily', 'weekly', 'monthly']


class DraftRequest(BaseModel):
    top_k: int = Field(ge=1, strict=True)
    direction: Literal['long'] = 'long'
    rebalance_frequency: Frequency = Field(validation_alias=AliasChoices('rebalance_frequency', 'frequency'))


class StrategyRunRequest(DraftRequest):
    cost_bps: float = Field(ge=0, lt=10_000, allow_inf_nan=False)
    slippage_bps: float = Field(ge=0, lt=10_000, allow_inf_nan=False)
    cash_weight: float = Field(ge=0, le=1, allow_inf_nan=False)
    policy: Literal['next_close', 'next_open']


def _factor(store, run_id, body):
    run = store.get(run_id)
    if run is None:
        raise HTTPException(404, detail={'code': 'RUN_NOT_FOUND', 'message': '因子运行不存在'})
    result = run['result'].get('result_payload') or run['result']
    if run['kind'] != 'factor' or run['status'] != 'succeeded' or not isinstance(result, dict):
        raise HTTPException(422, detail={'code': 'INVALID_FACTOR_SOURCE', 'message': '请选择已完成的因子运行'})
    if restriction := archive_restriction(run):
        code, reason = restriction
        raise HTTPException(422, detail={'code': code, 'message': reason})
    symbols = run['context'].get('symbols') or [
        row.get('symbol') for row in result.get('detail') or [] if isinstance(row, dict)]
    symbols = sorted({value for value in symbols if isinstance(value, str) and value})
    if body.top_k > len(symbols):
        raise HTTPException(422, detail={'code': 'INVALID_TOP_K', 'message': f'选股数须在 1–{len(symbols)} 内'})
    try:
        draft = FactorResearchJobService(specs=BASIC_FACTOR_SPECS).to_strategy_draft(
            result, **body.model_dump(include={'top_k', 'direction', 'rebalance_frequency'}))
    except (TypeError, ValueError) as exc:
        raise HTTPException(422, detail={'code': 'INVALID_FACTOR_SOURCE', 'message': '因子结果缺少有效 IC 或来源口径'}) from exc
    draft['source']['factor_run_id'] = run_id
    return run, result, symbols, draft


@router.post('/{run_id}/draft')
def create_draft(run_id: str, body: DraftRequest, store=Depends(get_run_store)):
    run, _, _, draft = _factor(store, run_id, body)
    if resolve_capability_mode() is CapabilityMode.PUBLIC:
        safe_source = run_metadata(run)['context']
        draft['source'].pop('factor_result_id')
        draft['source'].pop('data_version')
        draft['source']['dataset_id'] = safe_source.get('dataset_id')
        draft['disclosure'] = 'public_redacted'
    return draft


@router.post('/{run_id}/strategy-run', status_code=201)
def create_strategy_run(run_id: str, body: StrategyRunRequest, store=Depends(get_run_store)):
    if resolve_capability_mode() is not CapabilityMode.LOCAL:
        raise HTTPException(403, detail={'code': 'FACTOR_RUN_DISABLED', 'message': '仅本地工作台可运行草案'})
    run, result, symbols, draft = _factor(store, run_id, body)
    assumptions = body.model_dump(include={'cost_bps', 'slippage_bps', 'cash_weight', 'policy'})
    try:
        saved = execute_factor_strategy(store, run, result, symbols, draft, assumptions)
    except SourceVersionMismatch as exc:
        raise HTTPException(422, detail={'code': 'DATA_VERSION_MISMATCH', 'message': str(exc)}) from exc
    except (ValueError, OSError) as exc:
        raise HTTPException(422, detail={'code': 'FACTOR_RUN_FAILED', 'message': '无法读取源数据或执行离线模拟'}) from exc
    except RuntimeError as exc:
        raise HTTPException(500, detail={'code': 'ARCHIVE_FAILED', 'message': '因子策略运行或归档失败'}) from exc
    return {'run_id': saved, 'kind': 'portfolio', 'status': 'succeeded', 'href': f'/runs/{saved}'}
