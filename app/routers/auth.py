import logging

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.dependencies import CurrentUser, DbSession, authentication_error, get_jwt_secret
from app.core.security import create_access_token, hash_password, verify_password
from app.models import User, UserRole
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a user",
    description="Create an account with the user role.",
    responses={400: {"description": "An account with this email already exists."}},
)
def register(payload: RegisterRequest, db: DbSession) -> User:
    user = User(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.USER,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
            raise HTTPException(status_code=400, detail="Email is already registered") from exc
        raise

    db.refresh(user)
    logger.info("Registered user %s", user.id)
    return user


@router.post(
    "/login",
    summary="Log in",
    description="Verify an active user's credentials and return a bearer access token.",
    responses={401: {"description": "The email or password is invalid."}},
)
def login(payload: LoginRequest, db: DbSession) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    password_hash = user.password_hash if user is not None else None
    if not verify_password(payload.password, password_hash) or user is None or not user.is_active:
        raise authentication_error("Invalid email or password")

    access_token = create_access_token(user.id, get_jwt_secret(), settings.jwt_expire_minutes)
    return TokenResponse(access_token=access_token)


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get the current user",
    description="Return the profile associated with the bearer access token.",
    responses={401: {"description": "A valid bearer token is required."}},
)
def me(user: CurrentUser) -> User:
    return user
