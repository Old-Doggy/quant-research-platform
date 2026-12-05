"""Local-only market update controls."""

from urllib.parse import urlsplit
import json

from fastapi import APIRouter, Depends, HTTPException, Request

from api.services import local_catalog
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.market_update.jobs import (
    cancel_job, inventory_status, is_running, local_updater, provider_status, start_job, summarize,
)
from portfolio_app.market_update.service import UpdateRequest
from portfolio_app.market_update.schema_migration import schema_exclusions
from portfolio_app.market_update.storage import UpdateBusy


def local_access(request: Request):
    if resolve_capability_mode() is not CapabilityMode.LOCAL:
        raise HTTPException(404, detail={'code': 'MARKET_UPDATE_UNAVAILABLE', 'message': '仅本地工作台支持更新行情'})
    origin = request.headers.get('origin')
    if request.method == 'POST' and (
        request.url.hostname not in {'localhost', '127.0.0.1', '::1'}
        or (origin and urlsplit(origin).hostname not in {'localhost', '127.0.0.1', '::1'})
        or request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json'
    ):
        raise HTTPException(403, detail={'code': 'LOCAL_ORIGIN_REQUIRED', 'message': '请从本机工作台发起更新'})


router = APIRouter(prefix='/api/market/update', dependencies=[Depends(local_access)])


@router.get('/status')
def status(updater=Depends(local_updater)):
    latest, recent, latest_date = inventory_status(updater.storage)
    running = is_running(updater.storage)
    active = latest if running and latest and latest['state'] in {'queued', 'running'} else None
    coverage = local_catalog.classified_coverage()
    try:
        schedule = json.loads((updater.storage.runtime / 'schedule-status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        schedule = None
    return {
        'latest': summarize(active or recent), 'last_success': summarize(recent),
        'latest_date': latest_date, 'coverage': coverage['total_symbols'],
        'local_as_of': coverage['latest_date'], 'daily_coverage': coverage,
        'providers': provider_status(), 'busy': running,
        'schema_excluded': schema_exclusions(updater.storage),
        'schedule': schedule,
    }


def _summary(job, running):
    result = summarize(job)
    if result and not running and result['state'] in {'queued', 'running'}:
        result.update(state='interrupted', eta_seconds=None, current_symbol=None, current_date=None)
    return result


@router.post('', status_code=202)
def create_job(body: UpdateRequest, updater=Depends(local_updater)):
    try:
        return summarize(start_job(updater, body))
    except UpdateBusy as exc:
        raise HTTPException(409, detail={'code': 'MARKET_UPDATE_BUSY', 'message': str(exc)}) from None
    except ValueError as exc:
        raise HTTPException(422, detail={'code': 'INVALID_MARKET_UPDATE', 'message': str(exc)}) from None


def _job(updater, job_id):
    try:
        return updater.storage.get(job_id)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, detail={'code': 'UPDATE_JOB_NOT_FOUND', 'message': '行情更新任务不存在'}) from None


@router.get('/{job_id}')
def job_status(job_id: str, updater=Depends(local_updater)):
    return _summary(_job(updater, job_id), is_running(updater.storage))


@router.post('/{job_id}/cancel', status_code=202)
def stop_job(job_id: str, updater=Depends(local_updater)):
    _job(updater, job_id)
    if not cancel_job(updater.storage, job_id):
        raise HTTPException(409, detail={'code': 'UPDATE_JOB_INACTIVE', 'message': '任务已结束或已中断'})
    return {'job_id': job_id, 'cancel_requested': True}
