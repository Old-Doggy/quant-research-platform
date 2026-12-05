from fastapi import APIRouter, Depends

from api.deps import get_run_store
from api.services.local_catalog import classified_coverage
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode


router = APIRouter(prefix='/api')


@router.get('/health')
def health(freshness: bool = False, store=Depends(get_run_store)):
    count = 0
    cursor = None
    while True:
        page = store.list(limit=500, cursor=cursor)
        count += len(page['items'])
        cursor = page['next_cursor']
        if cursor is None:
            break
    result = {'version': '0.1.0', 'web_state_dir': str(store.root), 'read_only': True, 'runs': count}
    if freshness and resolve_capability_mode() is CapabilityMode.LOCAL:
        coverage = classified_coverage()
        result['market_freshness'] = {key: coverage[key] for key in (
            'latest_date', 'latest_count', 'total_symbols', 'freshness', 'target',
            'eligible_count', 'eligible_current_count', 'excluded_count', 'local_excluded_count', 'reasons',
        )}
    return result
