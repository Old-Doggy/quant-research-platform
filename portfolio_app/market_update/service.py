"""Update request and local work planning."""

from dataclasses import asdict, dataclass, replace
from datetime import datetime, time, timedelta, timezone
import os
from pathlib import Path
from time import monotonic
from uuid import uuid4

from .bulk import run_bulk
from .normalize import symbol_code, trading_date
from .providers.akshare import AkShareProvider, RateLimiter
from .providers.base import ProviderError, ProviderRateLimit
from .providers.baostock import BaoStockProvider
from .providers.tushare import TushareProvider
from .storage import MarketStorage
from .symbol import run_symbol
from .universe import resolve_universe


SOURCES = ('auto', 'tushare', 'akshare', 'baostock')
UNIVERSES = ('all', 'tracking', 'csi300', 'watchlist', 'existing')
MODES = ('incremental', 'backfill', 'repair')
FIRST_SESSION = '19901219'
MARKET_TIMEZONE = timezone(timedelta(hours=8))


def latest_completed_day(now):
    # Daily providers can expose an in-progress candle during the session.
    day = now.date() if now.time() >= time(15, 0) else now.date() - timedelta(days=1)
    return day.strftime('%Y%m%d')


def _timestamp():
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class UpdateRequest:
    source: str = 'auto'
    universe: str = 'all'
    mode: str = 'incremental'
    start: str | None = None
    end: str | None = None
    limit: int | None = None
    symbol: str | None = None
    workers: int = 1

    def checked(self):
        if self.source not in SOURCES or self.universe not in UNIVERSES or self.mode not in MODES:
            raise ValueError('无效数据源、范围或模式')
        if self.limit is not None and self.limit < 1:
            raise ValueError('标的数量上限必须为正整数')
        if type(self.workers) is not int or not 1 <= self.workers <= 8:
            raise ValueError('发布并发数须为 1–8 的整数')
        start = trading_date(self.start) if self.start else None
        cutoff = latest_completed_day(datetime.now(MARKET_TIMEZONE))
        end = trading_date(self.end) if self.end else cutoff
        if end > cutoff:
            raise ValueError('结束日期必须为已收盘的日期')
        if (start and start > end) or (self.mode == 'repair' and not (start and self.end)):
            raise ValueError('日期区间无效，修复需要起止日期')
        return replace(self, start=start, end=end, symbol=symbol_code(self.symbol) if self.symbol else None)


class MarketUpdater:
    def __init__(self, storage: MarketStorage, watchlist: Path, providers=None):
        self.storage = storage
        self.watchlist = watchlist
        self.providers = providers if providers is not None else {
            'tushare': lambda: TushareProvider(throttle=RateLimiter(2).wait),
            'akshare': AkShareProvider, 'baostock': BaoStockProvider,
        }

    def symbols(self, request: UpdateRequest, provider=None) -> list[str]:
        symbols = [request.symbol] if request.symbol else resolve_universe(
            request.universe, self.storage.data_root, self.watchlist, provider
        )
        return symbols[:request.limit]

    def _new_or_resume(self, request):
        config = asdict(request)
        identity = {key: value for key, value in config.items() if key != 'workers'}
        for job in self.storage.jobs():
            previous = {key: value for key, value in job['request'].items() if key != 'workers'}
            if job.get('data_root') == self.storage.data_root.as_posix() and previous == identity:
                if job['state'] in {'queued', 'running', 'failed', 'partial', 'cancelled'}:
                    job['errors'] = {}
                    job['provider_errors'] = {}
                    job['request'] = config
                    return job
                break
        return {
            'job_id': uuid4().hex, 'request': config, 'state': 'queued',
            'data_root': self.storage.data_root.as_posix(),
            'created_at': _timestamp(), 'completed': {}, 'errors': {}, 'provider_errors': {},
            'done': 0, 'total': None, 'current_symbol': None, 'eta_seconds': None,
            'latest_date': None, 'updated_symbols': 0, 'provider': None,
        }

    def run(self, request, *, cancelled=lambda: False):
        request = request.checked()
        with self.storage.lock():
            job = self._new_or_resume(request)
            return self.execute(request, job, cancelled)

    def execute(self, request, job, cancelled):
        started = monotonic()
        initial_done = len(job['completed'])
        last_saved = 0.0

        def save():
            nonlocal last_saved
            job['updated_at'] = _timestamp()
            self.storage.save(job)
            last_saved = monotonic()

        def report(symbol, *, error=None, result=None):
            job['current_symbol'] = symbol
            if error is not None:
                job['errors'][symbol] = error
            elif result is not None:
                job['completed'][symbol] = {**result, 'provider': job['provider']}
                job['errors'].pop(symbol, None)
                job['updated_symbols'] += bool(result.get('rows'))
                job['skipped'] += bool(result.get('skipped'))
                latest = result.get('latest_date') if not result.get('skipped') else None
                if latest and (job['latest_date'] is None or latest > job['latest_date']):
                    job['latest_date'] = latest
            job['done'] = len(job['completed'])
            newly_done = job['done'] - initial_done
            if newly_done > 0:
                job['eta_seconds'] = round((monotonic() - started) * (job['total'] - job['done']) / newly_done)
            if job['provider'] != 'tushare' or monotonic() - last_saved >= 1:
                save()

        job.update(state='running', finished_at=None, eta_seconds=None,
                   skipped=sum(bool(row.get('skipped')) for row in job['completed'].values()))
        save()
        sources = [request.source]
        if request.source == 'auto':
            sources = ['akshare', 'baostock']
            if os.getenv('TUSHARE_TOKEN', '').strip():
                sources.insert(0, 'tushare')
        for source in sources:
            if cancelled() or (job['total'] and job['done'] == job['total']):
                break
            job['provider'] = source
            provider = None
            try:
                provider = self.providers[source]()
                symbols = job.get('symbols')
                if symbols is None:
                    symbols = self.symbols(request, provider)
                    if not symbols:
                        raise ProviderError('范围内没有可更新标的')
                    job.update(symbols=symbols, total=len(symbols))
                    save()
                if 'bulk_daily' in provider.capabilities:
                    run_bulk(self.storage, job, request, provider, symbols, FIRST_SESSION, save, cancelled, report)
                else:
                    run_symbol(self.storage, job, request, provider, symbols, FIRST_SESSION, cancelled, report)
            except ProviderRateLimit as exc:
                job['provider_errors'][source] = str(exc)
                if request.source == source == 'akshare':
                    sources.append('baostock')
            except (ProviderError, ValueError, OSError, KeyError) as exc:
                job['provider_errors'][source] = str(exc)
            finally:
                close = getattr(provider, 'close', None)
                if close:
                    close()
                save()
        if cancelled():
            state = 'cancelled'
        elif job['total'] and job['done'] == job['total']:
            state = 'succeeded'
        else:
            state = 'partial' if job['done'] else 'failed'
        job.update(state=state, finished_at=_timestamp(), current_symbol=None, eta_seconds=None)
        save()
        return job
