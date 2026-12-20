from sqlalchemy.orm import Session

from app.departments.service import validate_affiliation
from app.profiles.models import AcademicProfile


def get_profile_by_user_id(
    db: Session,
    user_id: int
):
    return (
        db.query(AcademicProfile)
        .filter(AcademicProfile.user_id == user_id)
        .first()
    )
    
def create_profile(
    db: Session,
    user_id: int,
    profile_data
):
    data = profile_data.model_dump()
    data["institution_id"] = validate_affiliation(
        db, data["institution_id"], data["department_id"],
        infer_institution="institution_id" not in profile_data.model_fields_set,
    )
    profile = AcademicProfile(user_id=user_id, **data)

    db.add(profile)
    db.commit()
    db.refresh(profile)

    return profile

def get_profile_by_id(db: Session, profile_id: int):
    return (
        db.query(AcademicProfile)
        .filter(AcademicProfile.id == profile_id)
        .first()
    )


def update_profile(db: Session, profile: AcademicProfile, profile_data):
    update_data = profile_data.model_dump(exclude_unset=True)

    if {"institution_id", "department_id"} & update_data.keys():
        db.refresh(profile, with_for_update={"of": AcademicProfile})
        update_data["institution_id"] = validate_affiliation(
            db,
            update_data.get("institution_id", profile.institution_id),
            update_data.get("department_id", profile.department_id),
            infer_institution="institution_id" not in update_data,
        )

    for field, value in update_data.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)

    return profile
