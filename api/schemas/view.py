from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrategyView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    schema_: Literal['result-view.v1'] = Field(alias='schema')
    run: dict[str, Any]
    title: str
    context: dict[str, Any]
    verdict: list[dict[str, Any]]
    judgement: str
    badges: list[dict[str, Any]]
    primary_chart: dict[str, Any]
    evidence: list[dict[str, Any]]
    tables: dict[str, Any]
    limitations: list[Any]
    provenance: dict[str, Any]
    side: dict[str, Any] | None = None


class PortfolioView(StrategyView):
    reconciliation: dict[str, Any]
