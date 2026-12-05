"""Start and observe updates with the same cross-process lock used by the CLI."""

from concurrent.futures import Future
from importlib.util import find_spec
import os
from pathlib import Path
from threading import Thread

from .providers.tushare import read_tushare_token
from .service import MarketUpdater, _timestamp
from .storage import MarketStorage, UpdateBusy, atomic_json


ROOT = Path(__file__).resolve().parents[2]


def local_updater():
    return MarketUpdater(
        MarketStorage(Path(os.environ.get('PORTFOLIO_LOCAL_DATA_DIR') or ROOT / 'data'),
                      Path(os.environ.get('PORTFOLIO_MARKET_UPDATE_DIR') or ROOT / 'runtime_io/market_update')),
        ROOT / '.local_state/watchlist.json',
    )


def provider_status():
    reasons = {name: (None if find_spec(name) else f'未安装 {name}') for name in ('tushare', 'akshare', 'baostock')}
    if reasons['tushare'] is None and not read_tushare_token():
        reasons['tushare'] = '未设置 TUSHARE_TOKEN'
    reasons['auto'] = '未配置可用行情源' if all(reasons.values()) else None
    return {name: {'available': reason is None, 'reason': reason} for name, reason in reasons.items()}


def cancel_path(storage, job_id):
    return storage.manifest(job_id).with_suffix('.cancel')


def start_job(updater, request):
    request = request.checked()
    ready = Future()

    def worker():
        storage = updater.storage
        try:
            with storage.lock():
                job = updater._new_or_resume(request)
                flag = cancel_path(storage, job['job_id'])
                flag.unlink(missing_ok=True)
                job.update(state='queued', finished_at=None, updated_at=_timestamp())
                storage.save(job)
                ready.set_result(job.copy())
                try:
                    updater.execute(request, job, flag.exists)
                except Exception as exc:
                    job['provider_errors']['worker'] = f'更新任务异常（{type(exc).__name__}）'
                    job.update(state='failed', finished_at=_timestamp(), updated_at=_timestamp())
                    storage.save(job)
        except Exception as exc:
            if not ready.done():
                ready.set_exception(exc)

    Thread(target=worker, name='market-update', daemon=True).start()
    return ready.result()


def is_running(storage):
    if not (storage.runtime / 'lock').is_file():
        return False
    try:
        with storage.lock(recover=False):
            return False
    except UpdateBusy:
        return True


def cancel_job(storage, job_id):
    job = storage.get(job_id)
    if job['state'] not in ('queued', 'running') or not is_running(storage):
        return False
    atomic_json(cancel_path(storage, job_id), {'requested_at': _timestamp()})
    return True


def summarize(job):
    if job is None:
        return None
    summary = {key: job.get(key) for key in (
        'job_id', 'request', 'state', 'provider', 'done', 'total', 'current_symbol',
        'eta_seconds', 'updated_symbols', 'latest_date', 'created_at', 'updated_at', 'finished_at',
    )}
    bulk = job.get('bulk', {})
    summary.update(
        current_date=bulk.get('current_date') if job['state'] == 'running' else None,
        dates_done=bulk.get('processed_dates'), dates_total=len(bulk['calendar']) if 'calendar' in bulk else None,
        skipped=job.get('skipped', 0), failed=len(job['errors']),
        error_count=sum(len(group) for group in (job['errors'], job['provider_errors'], bulk.get('failed_dates', {}))),
        errors=[{'item': key, 'message': message} for group in (
            job['provider_errors'], bulk.get('failed_dates', {}), job['errors'],
        ) for key, message in list(group.items())[:10]],
    )
    return summary


def inventory_status(storage):
    latest = None
    last_success = None
    for job in storage.jobs():
        if storage.data_root.as_posix() != job.get('data_root'):
            continue
        if job.get('superseded_at'):
            continue
        if latest is None:
            latest = job
        if last_success is None and job['state'] == 'succeeded':
            last_success = job
            break
    latest_date = last_success.get('latest_date') if last_success else None
    return latest, last_success, latest_date


