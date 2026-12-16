from datetime import UTC, datetime, timedelta

import bcrypt
import jwt


JWT_ALGORITHM = "HS256"
# This hash keeps the bcrypt check on the login path for unknown emails.
_DUMMY_PASSWORD_HASH = "$2b$12$V2CxMru9.bf5hyks3bijf.hbbE0YB4M2bPHQfi3AUdnHLw8X.zNPK"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str | None) -> bool:
    stored_hash = password_hash if password_hash is not None else _DUMMY_PASSWORD_HASH
    return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("ascii"))


def create_access_token(user_id: int, secret: str, expire_minutes: int) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=expire_minutes)}
    return jwt.encode(claims, secret, algorithm=JWT_ALGORITHM)


def decode_user_id(token: str, secret: str) -> int:
    claims = jwt.decode(
        token,
        secret,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
    return int(claims["sub"])
