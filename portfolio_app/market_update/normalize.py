"""Canonical daily parquet schema. Volume is lots and amount is thousand yuan."""

from datetime import date
from functools import lru_cache
import re

import numpy as np
import pandas as pd


KEY = ['ts_code', 'trade_date']
OHLC = ['open', 'high', 'low', 'close']
NUMERIC = [*OHLC, 'pre_close', 'change', 'pct_chg', 'vol', 'amount']
REQUIRED = [*KEY, *NUMERIC]
EXCHANGE = {'6': 'SH', '9': 'SH', '0': 'SZ', '3': 'SZ', '4': 'BJ', '8': 'BJ'}


@lru_cache(maxsize=8192)
def symbol_code(value: object) -> str:
    code = str(value).strip().upper()
    if re.fullmatch(r'[0-9]{6}\.(SH|SZ|BJ)', code):
        return code
    if re.fullmatch(r'[0-9]{6}', code) and code[0] in EXCHANGE:
        return f'{code}.{EXCHANGE[code[0]]}'
    raise ValueError('无效 A 股代码')


@lru_cache(maxsize=8192)
def trading_date(value: object) -> str:
    text = str(value)
    if not re.fullmatch(r'[0-9]{8}|[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
        raise ValueError('日期须为 YYYYMMDD 或 YYYY-MM-DD')
    return date.fromisoformat(text).strftime('%Y%m%d')


def canonical_keys(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result['ts_code'] = result['ts_code'].map(symbol_code)
    dates = result['trade_date']
    if pd.api.types.is_datetime64_any_dtype(dates):
        dates = dates.dt.strftime('%Y%m%d')
    result['trade_date'] = dates.map(trading_date)
    if result.duplicated(KEY).any():
        raise ValueError('行情主键重复')
    return result.sort_values(KEY).reset_index(drop=True)


def normalize(frame: pd.DataFrame, adjustment: str) -> pd.DataFrame:
    missing = set(REQUIRED) - set(frame.columns)
    if frame.empty or missing:
        raise ValueError(f'行情为空或缺少列 {sorted(missing)}')
    result = canonical_keys(frame)
    for col in NUMERIC:
        result[col] = pd.to_numeric(result[col], errors='raise').astype(float)
    if not np.isfinite(result[OHLC + ['vol', 'amount']].to_numpy()).all():
        raise ValueError('OHLC、成交量或成交额缺失或非有限')
    if np.isinf(result[['pre_close', 'change', 'pct_chg']].to_numpy()).any():
        raise ValueError('涨跌字段非有限')
    if ((result.high < result[['open', 'close', 'low']].max(axis=1)) |
            (result.low > result[['open', 'close']].min(axis=1))).any():
        raise ValueError('OHLC 高低价关系无效')
    if (result[['vol', 'amount']] < 0).any().any():
        raise ValueError('成交量或成交额为负')
    result['adjustment'] = adjustment
    return result


def merge_bars(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Incoming observations replace their canonical fields, preserving old supplemental columns."""
    if old.empty:
        return new.copy()
    if new.empty:
        return old.copy()
    before = old.set_index(KEY)
    incoming = new.set_index(KEY)
    index = before.index.union(incoming.index)
    result = before.reindex(index).reindex(columns=before.columns.union(incoming.columns))
    for column in incoming:
        result.loc[incoming.index, column] = incoming[column]
    return result.reset_index()
