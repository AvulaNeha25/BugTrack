from pydantic import BaseModel, Field

from app.models import BugPriority, BugStatus


class DashboardSummary(BaseModel):
    total: int = Field(examples=[4])
    by_status: dict[BugStatus, int] = Field(
        examples=[{"OPEN": 2, "IN_PROGRESS": 1, "RESOLVED": 1, "CLOSED": 0}]
    )
    by_priority: dict[BugPriority, int] = Field(
        examples=[{"LOW": 1, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 0}]
    )
