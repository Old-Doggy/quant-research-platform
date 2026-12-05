"""Read the observed last session without loading price columns."""

from datetime import datetime
from pathlib import Path

from pyarrow.parquet import ParquetFile

from .normalize import trading_date


def _date(value):
    return trading_date(value.date() if isinstance(value, datetime) else value)


def parquet_latest_date(path: Path) -> str | None:
    with ParquetFile(path) as parquet:
        index = parquet.schema.names.index('trade_date')
        latest = None
        for i in range(parquet.metadata.num_row_groups):
            stats = parquet.metadata.row_group(i).column(index).statistics
            if stats is not None and stats.has_min_max:
                end = _date(stats.max)
            else:
                values = parquet.read_row_group(i, columns=['trade_date'])['trade_date'].to_pylist()
                end = max((_date(value) for value in values if value is not None), default=None)
            if end is not None and (latest is None or end > latest):
                latest = end
        return latest
