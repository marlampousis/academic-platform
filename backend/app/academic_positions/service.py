from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.departments.service import validate_affiliation
from app.academic_positions.models import AcademicPosition
from app.academic_positions.schemas import (
    AcademicPositionCreate,
    AcademicPositionUpdate,
)


def create_position(
    db: Session,
    user_id: int,
    position_data: AcademicPositionCreate,
):
    position = AcademicPosition(
        created_by=user_id,
        **position_data.model_dump(),
    )

    try:
        db.add(position)
        db.commit()
        db.refresh(position)

        return position

    except SQLAlchemyError:
        db.rollback()
        raise


def get_positions(
    db: Session,
):
    return (
        db.query(AcademicPosition)
        .order_by(AcademicPosition.created_at.desc())
        .all()
    )


def get_position_by_id(
    db: Session,
    position_id: int,
):
    return (
        db.query(AcademicPosition)
        .filter(AcademicPosition.id == position_id)
        .first()
    )


def update_position(
    db: Session,
    position: AcademicPosition,
    position_data: AcademicPositionUpdate,
):
    update_data = position_data.model_dump(exclude_unset=True)

    # Use the same position row lock as final selection. Refresh before
    # comparing a partial update with the other stored fields.
    db.refresh(position, with_for_update={"of": AcademicPosition})
    if {"institution_id", "department_id"} & update_data.keys():
        validate_affiliation(
            db,
            update_data.get("institution_id", position.institution_id),
            update_data.get("department_id", position.department_id),
        )

    if {"application_start_date", "application_deadline"} & update_data.keys():
        start = update_data.get("application_start_date", position.application_start_date)
        deadline = update_data.get("application_deadline", position.application_deadline)
        if start and start > deadline:
            raise HTTPException(422, "Application start cannot be after deadline")

    if "positions_available" in update_data:
        selected = db.execute(text("""
            SELECT count(*) FROM evaluation_results r
            JOIN committee_applications a ON a.id = r.committee_application_id
            JOIN evaluation_committees c ON c.id = a.committee_id
            WHERE c.position_id = :position AND r.decision = 'SELECTED'
        """), {"position": position.id}).scalar_one()
        if update_data["positions_available"] < selected:
            raise HTTPException(409, "Vacancies cannot be lower than confirmed selections")

    for field, value in update_data.items():
        setattr(position, field, value)

    db.commit()
    db.refresh(position)

    return position


def delete_position(
    db: Session,
    position: AcademicPosition,
):
    db.delete(position)
    db.commit()
