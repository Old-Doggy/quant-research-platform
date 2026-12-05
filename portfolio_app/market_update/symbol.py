"""Per-symbol qfq updates used by AkShare/BaoStock fallback sources."""

from .normalize import KEY, normalize
from .providers.base import ProviderError, ProviderRateLimit


def run_symbol(storage, job, request, provider, symbols, first_session, cancelled, report):
    for symbol in symbols:
        if cancelled():
            return
        if symbol in job['completed']:
            continue
        report(symbol)
        try:
            old = storage.read('qfq', symbol)
            start = request.start or first_session
            end = request.end
            if not old.empty:
                if not request.start and request.mode == 'incremental':
                    start = old.trade_date.min()
                start, end = min(start, old.trade_date.min()), max(end, old.trade_date.max())
            combined = normalize(provider.symbol_history(symbol, start, end, 'qfq'), 'qfq')
            if not combined.trade_date.between(start, end).all():
                raise ProviderError('数据源返回了请求范围外的日期')
            if not old.empty:
                extras = [col for col in old if col not in combined and col != 'adj_factor']
                combined = combined.merge(old[KEY + extras], on=KEY, how='left', validate='one_to_one')
            if cancelled():
                return
            storage.publish(job['job_id'], symbol, {'qfq': combined})
        except ProviderRateLimit as exc:
            report(symbol, error=str(exc))
            raise
        except (ProviderError, ValueError, OSError, KeyError) as exc:
            report(symbol, error=str(exc))
        else:
            report(symbol, result={'latest_date': combined.trade_date.max(), 'rows': len(combined)})
