"""AkShare per-symbol qfq adapter."""

from time import monotonic, sleep

import pandas as pd

from ..normalize import REQUIRED, symbol_code
from .base import ProviderError, ProviderRateLimit


class RateLimiter:
    def __init__(self, requests_per_second=2):
        if requests_per_second <= 0:
            raise ValueError('请求速率须大于零')
        self.interval = 1 / requests_per_second
        self.last = float('-inf')

    def wait(self):
        delay = self.interval - (monotonic() - self.last)
        if delay > 0:
            sleep(delay)
        self.last = monotonic()


class AkShareProvider:
    name = 'akshare'
    requires_token = False
    capabilities = frozenset({'symbol_qfq', 'stock_basic'})

    def __init__(self, module=None, *, requests_per_second=2, retries=4):
        self._module = module
        self._limit = RateLimiter(requests_per_second)
        self.retries = retries

    def _call(self, endpoint, **kwargs):
        if self._module is None:
            try:
                import akshare
            except ImportError:
                raise ProviderError('未安装 akshare') from None
            self._module = akshare
        # AkShare 1.20.46 renamed this endpoint.
        call = getattr(self._module, f'{endpoint}_em', None) or getattr(self._module, endpoint)
        for attempt in range(self.retries):
            try:
                self._limit.wait()
                return call(**kwargs)
            except Exception as exc:
                limited = type(exc).__name__ == 'Push2RateLimitError'
                if attempt + 1 == self.retries:
                    error = ProviderRateLimit if limited else ProviderError
                    raise error(f'AkShare {endpoint} 请求失败（{type(exc).__name__}）') from None
                sleep(60 if limited else 0.5 * 2 ** attempt)

    def stock_basic(self):
        return self._call('stock_info_a_code_name').rename(columns={'code': 'ts_code'})

    def symbol_history(self, symbol, start, end, adjust):
        frame = self._call('stock_zh_a_hist', symbol=symbol_code(symbol)[:6], period='daily',
                           start_date=start, end_date=end, adjust=adjust)
        if frame.empty:
            raise ProviderError('AkShare 未返回行情')
        result = frame.rename(columns={
            '日期': 'trade_date', '开盘': 'open', '最高': 'high', '最低': 'low',
            '收盘': 'close', '涨跌额': 'change', '涨跌幅': 'pct_chg',
            '成交量': 'vol', '成交额': 'amount',
        }).copy()
        result['ts_code'] = symbol_code(symbol)
        # AkShare omits pre_close. Its adjusted change is close minus the preceding close.
        result['pre_close'] = pd.to_numeric(result.close) - pd.to_numeric(result.change)
        result['amount'] = pd.to_numeric(result.amount) / 1000
        return result[REQUIRED]
