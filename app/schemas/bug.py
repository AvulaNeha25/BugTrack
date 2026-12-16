from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import BugPriority, BugStatus


class BugWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] = Field(examples=["Export button is disabled"])
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16_000)
    ] = Field(examples=["Open the report page and select a row. Export stays disabled."])
    priority: BugPriority = Field(examples=["HIGH"])


class BugResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[42])
    title: str = Field(examples=["Export button is disabled"])
    description: str = Field(
        examples=["Open the report page and select a row. Export stays disabled."]
    )
    priority: BugPriority = Field(examples=["HIGH"])
    status: BugStatus = Field(examples=["OPEN"])
    reported_by: int = Field(examples=[1])
    assigned_to: int | None = Field(examples=[None])
    created_at: datetime = Field(examples=["2026-01-01T09:00:00"])
    updated_at: datetime = Field(examples=["2026-01-01T09:00:00"])
    resolved_at: datetime | None = Field(examples=[None])
