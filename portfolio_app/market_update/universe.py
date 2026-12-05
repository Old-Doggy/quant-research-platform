from pathlib import Path

import pandas as pd

from portfolio_app.watchlist import WatchlistStore

from .normalize import symbol_code


def _codes(values):
    result = set()
    for value in values:
        try:
            result.add(symbol_code(value))
        except ValueError:
            continue
    return result


def resolve_universe(scope: str, data_root: Path, watchlist: Path, provider=None) -> list[str]:
    if scope == 'watchlist':
        return sorted(_codes(WatchlistStore(watchlist).symbols))
    if scope in {'csi300', 'tracking'}:
        weights = pd.read_parquet(data_root / 'index_weights' / 'weight_000300.SH.parquet')
        snapshot = weights.loc[weights.trade_date.astype(str) == '20250630']
        if snapshot.empty:
            raise ValueError('没有 2025-06-30 沪深 300 权重快照')
        codes = _codes(snapshot.sort_values(['weight', 'con_code'], ascending=[False, True]).head(300).con_code)
        if scope == 'tracking':
            codes.update(_codes(WatchlistStore(watchlist).symbols))
        return sorted(codes)
    if scope not in {'all', 'existing'}:
        raise ValueError('无效行情范围')
    codes = _codes(path.stem for path in (data_root / 'daily_qfq_merged').glob('*.parquet'))
    if scope == 'all' and provider is not None and 'stock_basic' in provider.capabilities:
        codes.update(_codes(provider.stock_basic()['ts_code']))
    return sorted(codes)
