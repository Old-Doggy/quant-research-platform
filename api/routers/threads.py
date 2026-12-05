"""Read-only research line endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import get_run_store
from api.services.threads import build_thread_view, list_threads


router = APIRouter(prefix='/api/threads')


@router.get('')
def get_threads(dataset_id: str | None = None, limit: int = Query(50, ge=1, le=200),
                store=Depends(get_run_store)):
    return {'items': list_threads(store, dataset_id=dataset_id, limit=limit)}


@router.get('/{thread_id}')
def get_thread(thread_id: str, store=Depends(get_run_store)):
    view = build_thread_view(store, thread_id)
    if view is None:
        raise HTTPException(404, detail={'code': 'THREAD_NOT_FOUND', 'message': '研究线不存在'})
    return view
