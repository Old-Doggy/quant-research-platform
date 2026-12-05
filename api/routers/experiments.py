"""HTTP entry point for archived run comparisons."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_run_store
from api.services.experiments import compare_archives


router = APIRouter(prefix='/api/experiments')


@router.get('/compare')
def compare(runs: str, kind: Literal['strategy', 'portfolio', 'factor'] = 'strategy', store=Depends(get_run_store)):
    run_ids = [run_id.strip() for run_id in runs.split(',')]
    if not 2 <= len(run_ids) <= 4 or not all(run_ids) or len(set(run_ids)) != len(run_ids):
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '请选择 2–4 个不同的运行'})
    selected = [store.get(run_id) for run_id in run_ids]
    if any(run is None for run in selected):
        raise HTTPException(404, detail={'code': 'RUN_NOT_FOUND', 'message': '运行不存在或记录已损坏'})
    if any(run['kind'] != kind for run in selected):
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '请选择同一类型的运行'})
    return compare_archives(selected, kind)
