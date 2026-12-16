from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from app.models import Bug, BugHistory, BugStatus, User, UserRole


STATUS_TRANSITIONS = {
    BugStatus.OPEN: {BugStatus.IN_PROGRESS},
    BugStatus.IN_PROGRESS: {BugStatus.OPEN, BugStatus.RESOLVED},
    BugStatus.RESOLVED: {BugStatus.CLOSED, BugStatus.OPEN},
    BugStatus.CLOSED: {BugStatus.OPEN},
}


def get_active_bug(db: Session, bug_id: int) -> Bug:
    bug = db.scalar(select(Bug).where(Bug.id == bug_id, Bug.is_deleted.is_(False)))
    if bug is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bug not found")
    return bug


def update_active_bug(
    db: Session, bug_id: int, *guards: ColumnElement[bool], **changes: Any
) -> None:
    result = db.execute(
        update(Bug)
        .where(Bug.id == bug_id, Bug.is_deleted.is_(False), *guards)
        .values(**changes)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        get_active_bug(db, bug_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The bug changed during this request. Retry the request.",
        )


def add_history(
    db: Session,
    bug_id: int,
    changed_by: int,
    action: str,
    *,
    old_value: str | int | None,
    new_value: str | int | None,
) -> None:
    db.add(
        BugHistory(
            bug_id=bug_id,
            changed_by=changed_by,
            action=action,
            old_value=str(old_value) if old_value is not None else None,
            new_value=str(new_value) if new_value is not None else None,
        )
    )


def change_status(db: Session, bug: Bug, user: User, new_status: BugStatus) -> None:
    old_status = bug.status
    guards = [Bug.status == old_status]
    if user.role != UserRole.ADMIN and user.id != bug.reported_by:
        if user.id != bug.assigned_to:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an admin, the reporter, or the assignee can change status",
            )
        guards.append(Bug.assigned_to == user.id)

    if new_status not in STATUS_TRANSITIONS[old_status]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot change status from {old_status} to {new_status}",
        )

    changes: dict[str, Any] = {"status": new_status}
    if new_status == BugStatus.RESOLVED:
        changes["resolved_at"] = func.current_timestamp()
    elif new_status == BugStatus.OPEN:
        changes["resolved_at"] = None

    update_active_bug(db, bug.id, *guards, **changes)
    add_history(db, bug.id, user.id, "STATUS_CHANGED", old_value=old_status, new_value=new_status)
