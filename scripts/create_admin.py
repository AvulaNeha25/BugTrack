import argparse
import logging
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.database import SessionLocal
from app.models import User, UserRole
from app.schemas.auth import RegisterRequest


logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Create the first BugTrack admin.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()

    password = getpass("Admin password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")

    try:
        payload = RegisterRequest(name=args.name, email=args.email, password=password)
    except ValidationError as exc:
        messages = [f"{'.'.join(error['loc'])}: {error['msg']}" for error in exc.errors()]
        parser.error("\n".join(messages))

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.role == UserRole.ADMIN).limit(1)) is not None:
            parser.error("An admin already exists")

        admin = User(
            name=payload.name,
            email=payload.email,
            password_hash=hash_password(payload.password),
            role=UserRole.ADMIN,
        )
        db.add(admin)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.scalar(select(User.id).where(User.email == payload.email)) is not None:
                parser.error("Email is already registered")
            raise

        logger.info("Created admin user %s", admin.id)


if __name__ == "__main__":
    main()
