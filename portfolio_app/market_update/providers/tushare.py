"""Tushare market-wide raw bars and factors."""

import os
from pathlib import Path
from datetime import date

import pandas as pd

from .base import ProviderError

TOKEN_ENV = 'TUSHARE_TOKEN'
TOKEN_FILE_ENV = 'TUSHARE_TOKEN_FILE'
DEFAULT_TOKEN_FILE = Path.home() / '.quant' / 'secrets' / 'tushare_token'


def read_tushare_token(*, env=None, token_file=None):
    """Read the token without ever logging it.

    Priority: TUSHARE_TOKEN, then TUSHARE_TOKEN_FILE, then
    ~/.quant/secrets/tushare_token. Comments/blank lines are ignored.
    """
    values = os.environ if env is None else env
    token = str(values.get(TOKEN_ENV, '') or '').strip()
    if token:
        return token
    configured = values.get(TOKEN_FILE_ENV)
    if token_file is not None:
        path = Path(token_file).expanduser()
    else:
        path = Path(configured).expanduser() if configured else DEFAULT_TOKEN_FILE
    try:
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    except OSError:
        return ''
    for line in lines:
        value = line.strip()
        if value and not value.startswith('#'):
            return value
    return ''


class TushareProvider:
    name = 'tushare'
    requires_token = True
    capabilities = frozenset({'stock_basic', 'bulk_daily', 'adj_factor'})

    def __init__(self, client=None, throttle=None):
        self._client = client
        self._throttle = throttle or (lambda: None)

    def _call(self, endpoint, **kwargs):
        try:
            if self._client is None:
                token = read_tushare_token()
                if not token:
                    raise ProviderError(
                        f'缺少 {TOKEN_ENV}，或未在 {DEFAULT_TOKEN_FILE} 配置 token')
                import tushare
                self._client = tushare.pro_api(token)
            self._throttle()
            return getattr(self._client, endpoint)(**kwargs)
        except ProviderError:
            raise
        except Exception as exc:
            # Vendor messages can echo credentials. Persist endpoint and failure category only.
            raise ProviderError(f'Tushare {endpoint} 请求失败（{type(exc).__name__}，请检查权限、积分或限流）') from None

    def stock_basic(self):
        return pd.concat([
            self._call('stock_basic', list_status=status, fields='ts_code') for status in ('L', 'D', 'P')
        ], ignore_index=True)

    def listings(self):
        result = {}
        for status in ('L', 'D', 'P'):
            frame = self._call('stock_basic', list_status=status, fields='ts_code,list_date,delist_date')
            if 'ts_code' not in frame and (status == 'L' or not frame.empty):
                raise ProviderError('Tushare 标的清单缺少 ts_code')
            for row in frame.fillna('').to_dict('records'):
                result[row['ts_code']] = {'status': status, 'list_date': str(row.get('list_date', '')),
                                          'delist_date': str(row.get('delist_date', ''))}
        if not any(row['status'] == 'L' for row in result.values()):
            raise ProviderError('Tushare 上市标的清单为空')
        return result

    def symbol_history(self, endpoint, symbol, start, end):
        if endpoint not in ('daily', 'adj_factor'):
            raise ValueError('未知的日线接口')
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        batches = []
        for year in range(first.year, last.year + 1, 8):
            day_from = max(start, f'{year}0101')
            day_to = min(end, f'{year + 7}1231')
            frame = self._call(endpoint, ts_code=symbol, start_date=day_from, end_date=day_to)
            if len(frame) >= 5000:
                raise ProviderError('Tushare 历史分段达到接口行数上限')
            if not frame.empty:
                if not frame.ts_code.eq(symbol).all() or not frame.trade_date.astype(str).between(day_from, day_to).all():
                    raise ProviderError('Tushare 历史行情超出请求标的或区间')
                batches.append(frame)
        return pd.concat(batches, ignore_index=True) if batches else pd.DataFrame()

    def trading_days(self, start, end):
        # Request a year at a time so the provider's row cap cannot truncate the calendar.
        result = set()
        for year in range(int(start[:4]), int(end[:4]) + 1):
            calendar = self._call('trade_cal', exchange='SSE', is_open='1',
                                  start_date=max(start, f'{year}0101'), end_date=min(end, f'{year}1231'))
            if 'cal_date' not in calendar:
                raise ProviderError('Tushare 交易日历缺少 cal_date')
            result.update(calendar.cal_date.astype(str))
        return sorted(day for day in result if start <= day <= end)

    def bulk_daily(self, trade_date):
        return self._call('daily', trade_date=trade_date)

    def bulk_adj_factor(self, trade_date):
        return self._call('adj_factor', trade_date=trade_date)
