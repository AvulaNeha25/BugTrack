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


class BugFilters(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: BugStatus | None = Field(default=None, examples=["IN_PROGRESS"])
    priority: BugPriority | None = Field(default=None, examples=["HIGH"])
    assigned_to: int | None = Field(default=None, gt=0, le=2_147_483_647, examples=[2])
    reported_by: int | None = Field(default=None, gt=0, le=2_147_483_647, examples=[1])
    search: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Case-insensitive substring of the bug title.",
        examples=["export"],
    )
    page: int = Field(default=1, ge=1, examples=[1])
    page_size: int = Field(default=20, ge=1, le=100, examples=[20])


class BugPage(BaseModel):
    items: list[BugResponse]
    total: int = Field(description="Number of matching bugs across all pages.", examples=[1])
    page: int = Field(examples=[1])
    page_size: int = Field(examples=[20])


class BugStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: BugStatus = Field(examples=["IN_PROGRESS"])


class BugAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_to: Annotated[int, Field(gt=0, le=2_147_483_647, strict=True)] | None = Field(
        description="User ID, or null to clear the assignment.", examples=[2]
    )


class BugHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[7])
    bug_id: int = Field(examples=[42])
    changed_by: int = Field(examples=[1])
    action: str = Field(examples=["STATUS_CHANGED"])
    old_value: str | None = Field(examples=["OPEN"])
    new_value: str | None = Field(examples=["IN_PROGRESS"])
    created_at: datetime = Field(examples=["2026-01-01T09:00:00"])
