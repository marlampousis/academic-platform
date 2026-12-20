from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.users.models import User
from app.roles.service import get_role_by_code
from app.users.schemas import UserCreate
from app.core.security import hash_password


def _email_matches(db: Session, email: str):
    # Legacy accounts can have mixed case or surrounding spaces.
    return db.query(User).filter(
        func.lower(func.trim(User.email)) == func.lower(email.strip().lower())
    )


def email_in_use(db: Session, email: str) -> bool:
    return _email_matches(db, email).first() is not None


def get_user_by_email(db: Session, email: str):
    # Never choose between legacy accounts with the same normalized email.
    matches = _email_matches(db, email).limit(2).all()
    return matches[0] if len(matches) == 1 else None


def create_user(
    db: Session,
    user_data: UserCreate,
):
    candidate_role = get_role_by_code(
        db,
        "CANDIDATE",
    )

    if not candidate_role:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Default candidate role "
                "is not configured"
            ),
        )

    user = User(
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        email=user_data.email,
        hashed_password=hash_password(
            user_data.password
        ),
        role_id=candidate_role.id,
    )

    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # A concurrent registration may have committed after the initial check.
        if email_in_use(db, user_data.email):
            raise HTTPException(400, "Email already registered") from exc
        raise
    db.refresh(user)

    return user
