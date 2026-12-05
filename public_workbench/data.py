from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import BinaryIO
import re
import zipfile

import numpy as np
import pandas as pd


REQUIRED = ("trade_date", "symbol", "open", "high", "low", "close")
MARKET_COLUMNS = (*REQUIRED, "vol", "amount", "roe", "pb")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def project_market_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Drop unknown fields and metadata before research or rendering."""
    if not set(REQUIRED).issubset(frame.columns) or frame.empty or len(frame) > 20000:
        raise ValueError("upload requires 1-20000 market rows")
    result = frame.loc[:, [key for key in MARKET_COLUMNS if key in frame]].copy()
    result.attrs.clear()
    result["trade_date"] = pd.to_datetime(result["trade_date"], errors="coerce")
    if result["trade_date"].isna().any() or result["trade_date"].dt.tz is not None:
        raise ValueError("upload contains invalid dates")
    result["trade_date"] = result["trade_date"].dt.normalize()
    result["symbol"] = result["symbol"].astype(str)
    if not result["symbol"].map(lambda value: bool(re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", value))).all():
        raise ValueError("upload contains invalid symbol codes")
    if result["symbol"].nunique() > 100 or result.duplicated(["symbol", "trade_date"]).any():
        raise ValueError("upload has duplicate bars or too many symbols")
    for column in MARKET_COLUMNS[2:]:
        if column in result:
            result[column] = pd.to_numeric(result[column], errors="coerce")
            values = result[column].to_numpy(dtype=float, na_value=np.nan)
            if np.isinf(values).any() or (column not in {"roe", "pb"} and np.isnan(values).any()):
                raise ValueError("upload contains invalid numeric values")
    if (result[list(REQUIRED[2:])] <= 0).any().any():
        raise ValueError("upload requires positive prices")
    if (result["low"] > result[["open", "close"]].min(axis=1)).any() or (result["high"] < result[["open", "close"]].max(axis=1)).any():
        raise ValueError("upload contains invalid OHLC relationships")
    if any((result[key] < 0).any() for key in ("vol", "amount") if key in result):
        raise ValueError("upload contains negative volume or amount")
    result = result.sort_values(["symbol", "trade_date"], kind="stable").reset_index(drop=True)
    result.attrs["public_mode"] = "synthetic_demo" if frame.attrs.get("public_mode") == "synthetic_demo" else "user_upload"
    return result



def generate_demo_frame(*, rows: int = 300, symbols: int = 1, seed: int = 2026) -> pd.DataFrame:
    if type(rows) is not int or rows < 30 or rows > 2500:
        raise ValueError("rows must be between 30 and 2500")
    if type(symbols) is not int or symbols < 1 or symbols > 8:
        raise ValueError("symbols must be between 1 and 8")
    dates = pd.bdate_range("2024-01-02", periods=rows)
    rng = np.random.default_rng(seed)
    records: list[pd.DataFrame] = []
    for number in range(symbols):
        drift = 0.00025 + number * 0.00005
        noise = rng.normal(drift, 0.012 + number * 0.001, rows)
        close = 100 * np.exp(np.cumsum(noise))
        open_price = close * (1 + rng.normal(0, 0.003, rows))
        high = np.maximum(open_price, close) * (1 + rng.uniform(0.001, 0.012, rows))
        low = np.minimum(open_price, close) * (1 - rng.uniform(0.001, 0.012, rows))
        volume = rng.integers(50_000, 300_000, rows).astype(float)
        records.append(pd.DataFrame({
            "trade_date": dates, "symbol": f"DEMO_{number + 1:02d}",
            "open": open_price, "high": high, "low": low, "close": close,
            "vol": volume, "amount": volume * close,
            "roe": np.full(rows, 9.0 + number), "pb": np.full(rows, 2.0 + number * 0.3),
        }))
    result = pd.concat(records, ignore_index=True)
    result.attrs["public_mode"] = "synthetic_demo"
    return result


def read_uploaded_frame(file_object: BinaryIO) -> pd.DataFrame:
    """Read bytes supplied by the user; filesystem paths are deliberately rejected."""
    if isinstance(file_object, (str, Path)) or not hasattr(file_object, "read"):
        raise ValueError("upload a CSV, Excel, or Parquet file")
    name = str(getattr(file_object, "name", "upload.csv")).lower()
    suffix = Path(name).suffix
    if suffix not in {".csv", ".xlsx", ".xls", ".parquet", ".pq"}:
        raise ValueError("upload format is unsupported")
    content = file_object.read(MAX_UPLOAD_BYTES + 1)
    if not isinstance(content, bytes) or not content or len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("upload must contain at most 10 MiB of bytes")
    file_object = BytesIO(content)
    if suffix in {".parquet", ".pq"}:
        import pyarrow.parquet as pq
        metadata = pq.ParquetFile(file_object).metadata
        if metadata.num_rows > 20000 or metadata.num_columns > 64 or sum(metadata.row_group(i).total_byte_size for i in range(metadata.num_row_groups)) > 64 * 1024 * 1024:
            raise ValueError('upload exceeds table limits')
        file_object.seek(0)
        frame = pd.read_parquet(file_object)
    elif suffix in {".xlsx", ".xls"}:
        if suffix == '.xlsx':
            with zipfile.ZipFile(file_object) as source:
                if sum(item.file_size for item in source.infolist()) > 64 * 1024 * 1024:
                    raise ValueError('expanded upload exceeds memory limit')
            file_object.seek(0)
        frame = pd.read_excel(file_object, nrows=20001)
    else:
        frame = pd.read_csv(file_object, nrows=20001)
    if frame.shape[1] > 64 or frame.memory_usage(index=True, deep=True).sum() > 64 * 1024 * 1024:
        raise ValueError('upload exceeds table limits')
    columns = {str(column).strip().lower(): column for column in frame.columns}
    aliases = {"date": "trade_date", "datetime": "trade_date", "code": "symbol", "volume": "vol"}
    frame = frame.rename(columns={column: aliases.get(name, name) for name, column in columns.items()})
    missing = sorted(set(REQUIRED) - set(frame.columns))
    if missing:
        raise ValueError("upload is missing required market columns")
    return project_market_frame(frame)


def single_symbol(frame: pd.DataFrame, symbol: str | None = None) -> pd.DataFrame:
    if frame is None or frame.empty:
        raise ValueError("market data is empty")
    frame = project_market_frame(frame)
    selected = str(symbol or frame["symbol"].iloc[0])
    result = frame.loc[frame["symbol"].astype(str).eq(selected)].copy()
    if result.empty:
        raise ValueError("selected symbol is unavailable")
    return result.sort_values("trade_date", kind="stable").reset_index(drop=True)
