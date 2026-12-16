
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.users.models import User
from app.profiles.models import AcademicProfile
from app.profiles.service import get_profile_by_id


def require_profile_read_access(
    db: Session,
    profile_id: int,
    current_user: User,
) -> AcademicProfile:

    profile = get_profile_by_id(db, profile_id)

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic profile not found",
        )

    if profile.user_id == current_user.id:
        return profile

    role_code = getattr(
        current_user.role, "code", None
    )

    if role_code == "SUPER_ADMIN":
        return profile

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Academic profile not found",
    )
