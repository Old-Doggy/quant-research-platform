from typing import Protocol

import pandas as pd


class ProviderError(RuntimeError):
    """A source failed or did not supply the requested coverage."""


class ProviderRateLimit(ProviderError):
    """The provider remains rate-limited after its retry budget."""


class MarketDataProvider(Protocol):
    name: str
    requires_token: bool
    capabilities: frozenset[str]

    def stock_basic(self) -> pd.DataFrame: ...
    def trading_days(self, start: str, end: str) -> list[str]: ...
    def bulk_daily(self, trade_date: str) -> pd.DataFrame: ...
    def bulk_adj_factor(self, trade_date: str) -> pd.DataFrame: ...
    def symbol_history(self, symbol: str, start: str, end: str, adjust: str) -> pd.DataFrame: ...
