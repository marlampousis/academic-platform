from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.degrees.models import Degree
from app.degrees.schemas import DegreeCreate, DegreeUpdate
from app.profiles.models import AcademicProfile


def create_degree(db: Session, profile_id: int, degree_data):
    degree = Degree(
        profile_id=profile_id,
        **degree_data.model_dump()
    )

    db.add(degree)
    db.commit()
    db.refresh(degree)

    return degree

def get_duplicate_degree(
    db: Session,
    profile_id: int,
    degree_type: str,
    title: str,
    institution_name: str,
    end_year: int | None,
    exclude_id: int | None = None,
):
    query = db.query(Degree)
    if exclude_id is not None:
        query = query.filter(Degree.id != exclude_id)
    return (
        query.filter(
            Degree.profile_id == profile_id,
            Degree.degree_type == degree_type,
            Degree.title == title,
            Degree.institution_name == institution_name,
            Degree.end_year == end_year
        )
        .first()
    )

def get_degrees_by_profile_id(
    db: Session,
    profile_id: int,
    skip: int = 0,
    limit: int = 20
):
    return (
        db.query(Degree)
        .filter(Degree.profile_id == profile_id)
        .order_by(Degree.end_year.desc().nullslast())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_degree_by_id(db: Session, degree_id: int):
    return (
        db.query(Degree)
        .filter(Degree.id == degree_id)
        .first()
    )


def delete_degree(db: Session, degree: Degree):
    db.delete(degree)
    db.commit()


def update_degree(db: Session, profile: AcademicProfile, degree_id: int, data: DegreeUpdate):
    db.refresh(profile, with_for_update={"of": AcademicProfile})
    degree = (db.query(Degree).filter(Degree.id == degree_id, Degree.profile_id == profile.id)
              .with_for_update(of=Degree).populate_existing().first())
    if degree is None:
        raise HTTPException(404, "Degree not found")

    changes = data.model_dump(exclude_unset=True)
    merged = {field: getattr(degree, field) for field in DegreeCreate.model_fields}
    try:
        valid = DegreeCreate.model_validate({**merged, **changes})
    except ValidationError as exc:
        raise HTTPException(422, exc.errors()[0]["msg"]) from exc

    duplicate = get_duplicate_degree(
        db, profile.id, valid.degree_type, valid.title, valid.institution_name,
        valid.end_year, exclude_id=degree.id,
    )
    if duplicate:
        raise HTTPException(400, "Degree already exists")
    for field in changes:
        setattr(degree, field, getattr(valid, field))
    db.commit()
    db.refresh(degree)
    return degree
