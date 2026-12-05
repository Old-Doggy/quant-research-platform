"""BaoStock per-symbol qfq adapter."""

from datetime import date

import pandas as pd

from ..normalize import REQUIRED, symbol_code
from .base import ProviderError


class BaoStockProvider:
    name = 'baostock'
    requires_token = False
    capabilities = frozenset({'symbol_qfq', 'stock_basic'})

    def __init__(self, module=None):
        self._module = module
        self._connected = False

    def _connect(self):
        if self._module is None:
            try:
                import baostock
            except ImportError:
                raise ProviderError('未安装 baostock') from None
            self._module = baostock
        if not self._connected:
            if self._module.login().error_code != '0':
                raise ProviderError('BaoStock 登录失败')
            self._connected = True
        return self._module

    def close(self):
        if self._connected:
            self._connected = False
            self._module.logout()

    @staticmethod
    def _rows(cursor):
        rows = []
        while cursor.error_code == '0' and cursor.next():
            rows.append(cursor.get_row_data())
        if cursor.error_code != '0':
            raise ProviderError(f'BaoStock 查询失败（{cursor.error_code}：{cursor.error_msg}）')
        result = pd.DataFrame(rows, columns=cursor.fields)
        if result.empty:
            raise ProviderError('BaoStock 未返回行情')
        return result

    def stock_basic(self):
        result = self._rows(self._connect().query_stock_basic())
        result = result.loc[result['type'] == '1']
        codes = result.code.str.extract(r'^(sh|sz|bj)\.([0-9]{6})$')
        return pd.DataFrame({'ts_code': codes[1] + '.' + codes[0].str.upper()}).dropna()

    def symbol_history(self, symbol, start, end, adjust):
        code = symbol_code(symbol)
        cursor = self._connect().query_history_k_data_plus(
            f'{code[-2:].lower()}.{code[:6]}',
            'date,open,high,low,close,preclose,volume,amount,pctChg,tradestatus',
            start_date=date.fromisoformat(start).isoformat(), end_date=date.fromisoformat(end).isoformat(),
            frequency='d', adjustflag='2',
        )
        rows = self._rows(cursor)
        result = rows.loc[rows.tradestatus == '1'].rename(
            columns={'date': 'trade_date', 'preclose': 'pre_close', 'pctChg': 'pct_chg'}
        ).copy()
        result['ts_code'] = code
        result['change'] = pd.to_numeric(result.close) - pd.to_numeric(result.pre_close)
        result['vol'] = pd.to_numeric(result.volume) / 100
        result['amount'] = pd.to_numeric(result.amount) / 1000
        return result[REQUIRED]
