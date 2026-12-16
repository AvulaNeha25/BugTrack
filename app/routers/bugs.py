import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.dependencies import (
    AdminUser,
    BugId,
    CurrentUser,
    DbSession,
    get_current_user,
    require_admin,
)
from app.models import Bug, BugHistory, User, UserRole
from app.schemas.bug import (
    BugAssignment,
    BugFilters,
    BugHistoryResponse,
    BugPage,
    BugResponse,
    BugStatusUpdate,
    BugWrite,
)
from app.services.bug_service import add_history, change_status, get_active_bug, update_active_bug


logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/bugs",
    tags=["Bugs"],
    responses={401: {"description": "A valid bearer token is required."}},
)


def save_bug_response(db: Session, bug: Bug) -> BugResponse:
    db.refresh(bug)
    response = BugResponse.model_validate(bug)
    db.commit()
    return response


@router.post(
    "",
    response_model=BugResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a bug",
    description="Create an open, unassigned bug reported by the authenticated user.",
)
def create_bug(payload: BugWrite, db: DbSession, user: CurrentUser) -> BugResponse:
    bug = Bug(**payload.model_dump(), reported_by=user.id)
    db.add(bug)
    db.flush()
    add_history(db, bug.id, user.id, "CREATED", old_value=None, new_value=bug.status)
    response = save_bug_response(db, bug)
    logger.info("Created bug %s", response.id)
    return response


@router.get(
    "",
    response_model=BugPage,
    dependencies=[Depends(get_current_user)],
    summary="List bugs",
    description="List bugs newest first, with optional filters, title search, and pagination.",
)
def list_bugs(filters: Annotated[BugFilters, Query()], db: DbSession) -> BugPage:
    conditions = [Bug.is_deleted.is_(False)]
    if filters.status is not None:
        conditions.append(Bug.status == filters.status)
    if filters.priority is not None:
        conditions.append(Bug.priority == filters.priority)
    if filters.assigned_to is not None:
        conditions.append(Bug.assigned_to == filters.assigned_to)
    if filters.reported_by is not None:
        conditions.append(Bug.reported_by == filters.reported_by)
    if filters.search is not None:
        conditions.append(Bug.title.icontains(filters.search, autoescape=True))

    total = db.execute(select(func.count()).select_from(Bug).where(*conditions)).scalar_one()
    offset = (filters.page - 1) * filters.page_size
    items = []
    if offset < total:
        query = (
            select(Bug)
            .where(*conditions)
            .order_by(Bug.id.desc())
            .offset(offset)
            .limit(filters.page_size)
        )
        items = [BugResponse.model_validate(bug) for bug in db.scalars(query)]
    return BugPage(items=items, total=total, page=filters.page, page_size=filters.page_size)


@router.get(
    "/{bug_id}",
    response_model=BugResponse,
    dependencies=[Depends(get_current_user)],
    summary="Get a bug",
    description="Return a bug by ID.",
    responses={404: {"description": "The bug could not be found."}},
)
def get_bug(bug_id: BugId, db: DbSession) -> Bug:
    return get_active_bug(db, bug_id)


@router.put(
    "/{bug_id}",
    response_model=BugResponse,
    summary="Edit bug details",
    description="Replace the title, description, and priority. Admins and the reporter may edit.",
    responses={
        400: {"description": "The bug changed during this request."},
        403: {"description": "Only an admin or the reporter may edit this bug."},
        404: {"description": "The bug could not be found."},
    },
)
def update_bug(bug_id: BugId, payload: BugWrite, db: DbSession, user: CurrentUser) -> BugResponse:
    bug = get_active_bug(db, bug_id)
    if user.role != UserRole.ADMIN and bug.reported_by != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the reporter or an admin can edit this bug",
        )

    old_priority = bug.priority
    update_active_bug(db, bug_id, Bug.priority == old_priority, **payload.model_dump())
    if payload.priority != old_priority:
        add_history(
            db,
            bug_id,
            user.id,
            "PRIORITY_CHANGED",
            old_value=old_priority,
            new_value=payload.priority,
        )

    response = save_bug_response(db, bug)
    logger.info("Updated bug %s", bug_id)
    return response


@router.patch(
    "/{bug_id}/status",
    response_model=BugResponse,
    summary="Change bug status",
    description="Apply an allowed status transition. Admins, reporters, and assignees may change status.",
    responses={
        400: {"description": "The transition is invalid or the bug changed during this request."},
        403: {"description": "Only an admin, the reporter, or the assignee may change status."},
        404: {"description": "The bug could not be found."},
    },
)
def update_status(
    bug_id: BugId, payload: BugStatusUpdate, db: DbSession, user: CurrentUser
) -> BugResponse:
    bug = get_active_bug(db, bug_id)
    change_status(db, bug, user, payload.status)
    response = save_bug_response(db, bug)
    logger.info("Changed bug %s status to %s", bug_id, response.status)
    return response


@router.patch(
    "/{bug_id}/assign",
    response_model=BugResponse,
    summary="Assign a bug",
    description="Assign the bug to a user or clear its assignment. Requires an admin.",
    responses={
        400: {"description": "The bug changed during this request."},
        403: {"description": "Admin access is required."},
        404: {"description": "The bug or assignee could not be found."},
    },
)
def assign_bug(
    bug_id: BugId, payload: BugAssignment, db: DbSession, admin: AdminUser
) -> BugResponse:
    bug = get_active_bug(db, bug_id)
    new_assignee = payload.assigned_to
    old_assignee = bug.assigned_to
    if old_assignee == new_assignee:
        return BugResponse.model_validate(bug)
    if new_assignee is not None and db.get(User, new_assignee) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignee not found")

    update_active_bug(db, bug_id, Bug.assigned_to == old_assignee, assigned_to=new_assignee)
    add_history(db, bug_id, admin.id, "ASSIGNED", old_value=old_assignee, new_value=new_assignee)
    response = save_bug_response(db, bug)
    logger.info("Changed assignment for bug %s", bug_id)
    return response


@router.get(
    "/{bug_id}/history",
    response_model=list[BugHistoryResponse],
    dependencies=[Depends(get_current_user)],
    summary="Get bug history",
    description="List recorded creation, priority, assignment, and status events in order.",
    responses={404: {"description": "The bug could not be found."}},
)
def get_history(bug_id: BugId, db: DbSession) -> list[BugHistory]:
    get_active_bug(db, bug_id)
    return list(
        db.scalars(select(BugHistory).where(BugHistory.bug_id == bug_id).order_by(BugHistory.id))
    )


@router.delete(
    "/{bug_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(require_admin)],
    summary="Delete a bug",
    description="Mark a bug as deleted and hide it from API reads. Requires an admin.",
    response_description="The bug was deleted.",
    responses={
        403: {"description": "Admin access is required."},
        404: {"description": "The bug could not be found."},
    },
)
def delete_bug(bug_id: BugId, db: DbSession) -> Response:
    result = db.execute(
        update(Bug).where(Bug.id == bug_id, Bug.is_deleted.is_(False)).values(is_deleted=True)
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bug not found")

    db.commit()
    logger.info("Deleted bug %s", bug_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
