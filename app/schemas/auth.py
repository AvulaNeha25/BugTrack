from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

from app.models import UserRole


def validate_password_length(password: str) -> str:
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must be at most 72 bytes in UTF-8")
    return password


Email = Annotated[EmailStr, AfterValidator(str.lower), Field(max_length=254)]
Password = Annotated[str, AfterValidator(validate_password_length)]


class LoginRequest(BaseModel):
    email: Email = Field(examples=["maya@example.com"])
    password: Password = Field(min_length=1, examples=["example-pass-123"])


class RegisterRequest(LoginRequest):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ] = Field(examples=["Maya Patel"])
    password: Password = Field(min_length=8, examples=["example-pass-123"])


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(examples=[1])
    name: str = Field(examples=["Maya Patel"])
    email: EmailStr = Field(examples=["maya@example.com"])
    role: UserRole = Field(examples=["user"])
    is_active: bool = Field(examples=[True])
    created_at: datetime = Field(examples=["2026-01-01T09:00:00"])


class TokenResponse(BaseModel):
    access_token: str = Field(examples=["eyJhbGciOiJIUzI1NiJ9.payload.signature"])
    token_type: Literal["bearer"] = Field(default="bearer", examples=["bearer"])
