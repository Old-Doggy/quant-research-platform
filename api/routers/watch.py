"""Read-only market charts and archived strategy fills."""

from datetime import date
from math import isfinite
import os
from pathlib import Path
import re
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import get_run_store
from api.services import local_catalog
from portfolio_app.capability_mode import CapabilityMode, resolve_capability_mode
from portfolio_app.chart_payload import _event_payload, build_ohlcv_payload
from portfolio_app.data import build_data_quality_report, load_local_symbol, read_market_file
from portfolio_app.market_periods import aggregate_ohlcv
from portfolio_app.research_dataset import dataset_metadata
from portfolio_app.watchlist import WatchlistStore


router = APIRouter(prefix='/api/watch')
SAMPLE = Path(__file__).resolve().parents[2] / 'portfolio_app/sample_data/quant_demo_single_symbol.csv'
WATCHLIST = Path(__file__).resolve().parents[2] / '.local_state/watchlist.json'
WATCHLIST_LIMIT = 20
INDICATORS = [{'key': 'MA', 'params': {'period': 20}}, {'key': 'BOLL', 'params': {}},
              {'key': 'MACD', 'params': {}}, {'key': 'RSI', 'params': {}}]


def _latest_strategy_run(store, symbol):
    cursor = None
    while True:
        page = store.list(kind='strategy', limit=50, cursor=cursor)
        for candidate in page['items']:
            context = candidate['context']
            if context.get('dataset_id') != local_catalog.DATASET_ID:
                continue
            # Old local-daily archives can lack an explicit price mode.
            if context.get('price_mode') not in (None, local_catalog.VERSION):
                continue
            symbols = context.get('symbols')
            if isinstance(symbols, list) and symbol in symbols:
                return store.get(candidate['run_id'])
        cursor = page['next_cursor']
        if cursor is None:
            return None


def _events(run, symbol):
    if not run:
        return []
    trades = ((run['result'].get('result_payload') or {}).get('details') or {}).get('trades') or []
    # The trade table is a projection of fills; it does not carry independent signal/order rows.
    return [{**trade, 'event_id': trade['fill_id'], 'event_type': 'FILL'}
            for trade in trades if trade.get('symbol') == symbol and trade.get('fill_id')
            and trade.get('effective_date')]


@router.get('/symbols')
def watch_symbols(q: str = Query('', max_length=80), limit: int = Query(20, ge=1, le=50)):
    if resolve_capability_mode() is CapabilityMode.PUBLIC:
        return {'items': []}
    return {'items': local_catalog.search(q, limit)}


def _finite(value):
    return float(value) if pd.notna(value) and isfinite(value) else None


def _watchlist_quote(root, symbol):
    quote = {'symbol': symbol, 'close': None, 'change': None, 'change_pct': None,
             'volume': None, 'as_of': None}
    # Match local market filenames without accepting path components.
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_.-]{0,31}', symbol):
        return quote
    try:
        frame = load_local_symbol(root, symbol, adjusted=local_catalog.VERSION)
    except (OSError, ValueError):
        return quote
    rows = frame.loc[frame.symbol.eq(symbol)].tail(2)
    if rows.empty:
        return quote
    latest = rows.iloc[-1]
    close = _finite(latest['close'])
    if close is None or close <= 0:
        return quote
    prior = _finite(rows.iloc[0]['close']) if len(rows) == 2 else None
    change = close - prior if prior is not None and prior > 0 else None
    return {**quote, 'close': close, 'change': change,
            'change_pct': _finite(change / prior) if change is not None else None,
            'volume': _finite(latest['vol']), 'as_of': latest['trade_date'].date().isoformat()}


@router.get('/watchlist')
def watchlist():
    if resolve_capability_mode() is CapabilityMode.PUBLIC:
        return {'items': []}
    path = Path(os.environ.get('PORTFOLIO_WATCHLIST_PATH') or WATCHLIST)
    try:
        symbols = WatchlistStore(path).symbols[:WATCHLIST_LIMIT]
    except UnicodeError:
        symbols = []
    root = local_catalog.local_root()
    return {'items': [_watchlist_quote(root, symbol) for symbol in symbols]}


def _symbol_not_found():
    return HTTPException(404, detail={'code': 'SYMBOL_NOT_FOUND', 'message': '没有该标的的可用行情'})


def _invalid_market_data():
    return HTTPException(422, detail={'code': 'INVALID_MARKET_DATA', 'message': '行情包含无法使用的价格或量额记录'})


@router.get('/{symbol}')
def get_watch(symbol: str, dataset_id: Literal['seeded-demo', 'local-daily'] | None = None,
              as_of: date | None = None, bar_period: Literal['1d', '1w', '1m'] = '1d',
              source: Literal['auto', 'local', 'demo'] = 'auto', store=Depends(get_run_store)):
    symbol = symbol.strip().upper()
    if not re.fullmatch(r'[A-Z0-9][A-Z0-9_.-]{0,39}', symbol):
        raise _symbol_not_found()
    dataset_source = {'seeded-demo': 'demo', local_catalog.DATASET_ID: 'local'}.get(dataset_id)
    if dataset_source and source not in ('auto', dataset_source):
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '数据集与行情来源不匹配'})
    source = dataset_source or source
    demo = source != 'local'
    if demo:
        frame = read_market_file(SAMPLE)
        frame = frame.loc[frame.symbol.eq(symbol)]
        demo = not frame.empty
    if demo:
        metadata = dataset_metadata(frame)
        dataset = 'seeded-demo'
        version, price_mode = metadata['version'], metadata['price_basis']
        run = store.get('run-full-demo')
        if run and any(run['context'].get(key) != value
                       for key, value in (('dataset_id', dataset), ('version', version))):
            run = None
    else:
        if source == 'demo' or resolve_capability_mode() is CapabilityMode.PUBLIC:
            raise _symbol_not_found()
        try:
            frame = load_local_symbol(local_catalog.local_root(), symbol, adjusted=local_catalog.VERSION)
        except FileNotFoundError:
            raise _symbol_not_found() from None
        except (OSError, ValueError):
            raise _invalid_market_data() from None
        frame = frame.loc[frame.symbol.eq(symbol)]
        dataset, version, price_mode = local_catalog.DATASET_ID, local_catalog.VERSION, local_catalog.VERSION
        run = _latest_strategy_run(store, symbol)
    if frame.empty:
        raise _symbol_not_found()
    cutoff = as_of or frame.trade_date.max().date()
    selected = frame.loc[frame.trade_date.le(pd.Timestamp(cutoff))].sort_values('trade_date')
    if not demo:
        selected = selected.tail(300)
    if selected.empty:
        raise HTTPException(422, detail={'code': 'INVALID_REQUEST', 'message': '截止日期前没有可用行情'})
    quality = build_data_quality_report(selected)
    if any(quality[key] for key in ('invalid_price_rows', 'invalid_ohlc_rows', 'invalid_activity_rows')):
        raise _invalid_market_data()
    context = {'dataset_id': dataset, 'version': version, 'as_of': cutoff.isoformat(),
               'bar_period': bar_period, 'price_mode': price_mode, 'source': 'demo' if demo else 'local',
               'event_run_id': run['run_id'] if run else None}
    events = _events(run, symbol)
    chart_frame = selected if bar_period == '1d' else aggregate_ohlcv(selected, bar_period)
    payload = build_ohlcv_payload(
        chart_frame, symbol=symbol, as_of=cutoff, events=events if bar_period == '1d' else None,
        period=bar_period, data_context=context, indicator_config=INDICATORS,
        min_visible_bars=12 if bar_period == '1d' else 1,
    )
    if bar_period != '1d':
        # Filter and serialize fills against the daily observations before the UI places markers.
        daily_dates = set(selected.trade_date.dt.strftime('%Y-%m-%d'))
        payload['events'], payload['markers'] = _event_payload(events, daily_dates, cutoff.isoformat())
    last = payload['bars'][-1]
    prior = payload['bars'][-2]['close'] if len(payload['bars']) > 1 else None
    row = chart_frame.iloc[-1]
    change = last['close'] - prior if prior is not None else None
    quote = {'date': last['time'], **{key: last[key] for key in ('open', 'high', 'low', 'close')},
             'pre_close': prior, 'change': change, 'change_pct': change / prior if prior else None,
             **{key: float(row[column]) if pd.notna(row.get(column)) else None
                for key, column in (('volume', 'vol'), ('amount', 'amount'))}}
    quality['issues'] = [{'field': key, 'value': value} for key, value in quality.items()
                         if key not in {'status', 'rows', 'symbols'} and value]
    public_events = [{**event, 'date': event['effective_date'], 'type': event['event_type']}
                     for event in payload['events'][-50:]]
    return {'symbol': symbol, 'name': '合成演示标的' if demo else symbol, 'context': context, 'quote': quote,
            'payload': payload, 'events': public_events, 'quality': quality}
