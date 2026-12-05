from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


JobStatus = Literal['idle', 'running', 'succeeded', 'failed', 'cancelled', 'interrupted']


class RunSummary(BaseModel):
    run_id: str
    kind: str
    status: JobStatus
    created_at: datetime
    duration_ms: float | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    title: str
    tags: list[str] = Field(default_factory=list)


class RunDetail(RunSummary):
    manifest: dict[str, Any] | None = None


class RunPage(BaseModel):
    items: list[RunSummary]
    next_cursor: str | None = None
