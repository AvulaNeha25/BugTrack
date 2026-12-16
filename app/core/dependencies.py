import logging
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_user_id
from app.database import get_db
from app.models import User, UserRole


logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]
BugId = Annotated[int, Path(gt=0, le=2_147_483_647, description="Bug ID.", examples=[42])]
BearerCredentials = Annotated[
    HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
]


def authentication_error(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_jwt_secret() -> str:
    if settings.jwt_secret is None:
        logger.error("JWT_SECRET is required for authentication")
        raise HTTPException(status_code=500, detail="Authentication is unavailable")
    return settings.jwt_secret.get_secret_value()


def get_current_user(db: DbSession, credentials: BearerCredentials) -> User:
    if credentials is None:
        raise authentication_error("Bearer token required")

    try:
        user_id = decode_user_id(credentials.credentials, get_jwt_secret())
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise authentication_error("Invalid or expired token") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise authentication_error("Invalid or expired token")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required"
        )
    return user


AdminUser = Annotated[User, Depends(require_admin)]
