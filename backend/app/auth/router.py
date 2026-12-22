from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.users.models import User

from app.core.database import get_db
from app.core.security import verify_password, create_access_token
from app.users.service import get_user_by_email
from app.auth.schemas import LoginRequest, TokenResponse


router = APIRouter(
    prefix="/auth",
    tags=["Auth"]
)


@router.post("/login", response_model=TokenResponse)
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    user = get_user_by_email(db, credentials.email)

    denied = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password",
    )
    if user is None or not user.is_active:
        raise denied
    if not verify_password(credentials.password, user.hashed_password):
        raise denied

    # Recheck the account in the write in case it changed during verification.
    try:
        uid = db.execute(
            update(User)
            .where(User.id == user.id, User.is_active.is_(True),
                   User.hashed_password == user.hashed_password, User.email == user.email)
            .values(last_login_at=func.clock_timestamp())
            .returning(User.id)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()
        if uid is None:
            raise denied
        response = TokenResponse(access_token=create_access_token(subject=str(uid)))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return response
