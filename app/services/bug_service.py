from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Bug


def get_active_bug(db: Session, bug_id: int) -> Bug:
    bug = db.scalar(select(Bug).where(Bug.id == bug_id, Bug.is_deleted.is_(False)))
    if bug is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bug not found")
    return bug
