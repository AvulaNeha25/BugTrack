import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import insert, literal, select

from app.core.dependencies import BugId, CurrentUser, DbSession, get_current_user
from app.models import Bug, Comment
from app.schemas.comment import CommentCreate, CommentResponse
from app.services.bug_service import get_active_bug


logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/bugs/{bug_id}/comments",
    tags=["Comments"],
    responses={
        401: {"description": "A valid bearer token is required."},
        404: {"description": "The bug could not be found."},
    },
)


@router.post(
    "",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a comment",
    description="Add a comment to a bug as the authenticated user.",
)
def create_comment(
    bug_id: BugId, payload: CommentCreate, db: DbSession, user: CurrentUser
) -> CommentResponse:
    # Check the bug and insert the comment in one statement to guard against soft deletes.
    comment_values = select(Bug.id, literal(user.id), literal(payload.content)).where(
        Bug.id == bug_id, Bug.is_deleted.is_(False)
    )
    statement = insert(Comment.__table__).from_select(
        ["bug_id", "user_id", "content"], comment_values
    )
    result = db.execute(statement)
    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bug not found")

    comment = db.get_one(Comment, result.lastrowid)
    response = CommentResponse.model_validate(comment)
    db.commit()
    logger.info("Created comment %s on bug %s", response.id, bug_id)
    return response


@router.get(
    "",
    response_model=list[CommentResponse],
    dependencies=[Depends(get_current_user)],
    summary="List comments",
    description="Return a bug's comments in the order they were posted.",
)
def list_comments(bug_id: BugId, db: DbSession) -> list[Comment]:
    get_active_bug(db, bug_id)
    return list(db.scalars(select(Comment).where(Comment.bug_id == bug_id).order_by(Comment.id)))
