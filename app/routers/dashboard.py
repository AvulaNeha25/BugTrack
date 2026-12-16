from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.core.dependencies import DbSession, get_current_user
from app.models import Bug, BugPriority, BugStatus
from app.schemas.dashboard import DashboardSummary


router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
    dependencies=[Depends(get_current_user)],
    responses={401: {"description": "A valid bearer token is required."}},
)


@router.get(
    "/summary",
    summary="Get the dashboard summary",
    description="Count bugs by status and priority. Categories with no bugs have a count of zero.",
)
def get_summary(db: DbSession) -> DashboardSummary:
    rows = db.execute(
        select(Bug.status, Bug.priority, func.count())
        .where(Bug.is_deleted.is_(False))
        .group_by(Bug.status, Bug.priority)
    )
    by_status = dict.fromkeys(BugStatus, 0)
    by_priority = dict.fromkeys(BugPriority, 0)
    for status, priority, count in rows:
        by_status[status] += count
        by_priority[priority] += count
    return DashboardSummary(
        total=sum(by_status.values()), by_status=by_status, by_priority=by_priority
    )
