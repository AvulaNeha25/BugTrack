import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy import select, update

from app.core.dependencies import CurrentUser, DbSession, get_current_user, require_admin
from app.models import Bug, UserRole
from app.schemas.bug import BugResponse, BugWrite
from app.services.bug_service import get_active_bug


logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/bugs",
    tags=["Bugs"],
    responses={401: {"description": "A valid bearer token is required."}},
)
BugId = Annotated[int, Path(gt=0, description="Bug ID.", examples=[42])]


@router.post(
    "",
    response_model=BugResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report a bug",
    description="Create an open, unassigned bug reported by the authenticated user.",
)
def create_bug(payload: BugWrite, db: DbSession, user: CurrentUser) -> Bug:
    bug = Bug(**payload.model_dump(), reported_by=user.id)
    db.add(bug)
    db.commit()
    db.refresh(bug)
    logger.info("Created bug %s", bug.id)
    return bug


@router.get(
    "",
    response_model=list[BugResponse],
    dependencies=[Depends(get_current_user)],
    summary="List bugs",
    description="List bugs that have not been deleted, newest first.",
)
def list_bugs(db: DbSession) -> list[Bug]:
    return list(db.scalars(select(Bug).where(Bug.is_deleted.is_(False)).order_by(Bug.id.desc())))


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

    result = db.execute(
        update(Bug)
        .where(Bug.id == bug_id, Bug.is_deleted.is_(False))
        .values(**payload.model_dump())
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bug not found")

    db.refresh(bug)
    response = BugResponse.model_validate(bug)
    db.commit()
    logger.info("Updated bug %s", bug_id)
    return response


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
