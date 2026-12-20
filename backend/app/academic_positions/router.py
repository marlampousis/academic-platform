from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.auth.permissions import require_roles
from app.core.database import get_db

from app.users.models import User
from app.users.router import get_current_user

from app.academic_positions.schemas import (
    AcademicPositionCreate,
    AcademicPositionRead,
    AcademicPositionUpdate,
)

from app.academic_positions.service import (
    create_position,
    get_positions,
    get_position_by_id,
    update_position,
    delete_position,
)
from app.departments.service import validate_affiliation

from app.academic_ranks.models import AcademicRank
from app.employment_types.models import EmploymentType
from app.position_statuses.models import PositionStatus

router = APIRouter(
    prefix="/positions",
    tags=["Academic Positions"],
)


@router.post(
    "/",
    response_model=AcademicPositionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_new_position(
    position_data: AcademicPositionCreate,
    current_user: User = Depends(require_roles("SUPER_ADMIN")),
    db: Session = Depends(get_db),
):
    validate_affiliation(db, position_data.institution_id, position_data.department_id)

    academic_rank = (
        db.query(AcademicRank)
        .filter(AcademicRank.id == position_data.academic_rank_id)
        .first()
    )

    if not academic_rank:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Academic rank not found",
        )

    employment_type = (
        db.query(EmploymentType)
        .filter(EmploymentType.id == position_data.employment_type_id)
        .first()
    )

    if not employment_type:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employment type not found",
        )

    position_status = (
        db.query(PositionStatus)
        .filter(PositionStatus.id == position_data.position_status_id)
        .first()
    )

    if not position_status:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position status not found",
        )
    
    return create_position(
        db=db,
        user_id=current_user.id,
        position_data=position_data,
    )

@router.get(
    "/",
    response_model=list[AcademicPositionRead],
)
def read_positions(
    db: Session = Depends(get_db),
):
    return get_positions(db)


@router.get(
    "/{position_id}",
    response_model=AcademicPositionRead,
)
def read_position(
    position_id: int,
    db: Session = Depends(get_db),
):
    position = get_position_by_id(db, position_id)

    if not position:
        raise HTTPException(
            status_code=404,
            detail="Position not found",
        )

    return position


@router.put(
    "/{position_id}",
    response_model=AcademicPositionRead,
)
def edit_position(
    position_id: int,
    position_data: AcademicPositionUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(
        require_roles("SUPER_ADMIN")
    ),
):
    position = get_position_by_id(db, position_id)

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found",
        )

    return update_position(
        db,
        position,
        position_data,
    )


@router.delete(
    "/{position_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_position(
    position_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(
        require_roles("SUPER_ADMIN")
    ),
):
    position = get_position_by_id(db, position_id)

    if not position:
        raise HTTPException(
            status_code=404,
            detail="Position not found",
        )

    delete_position(
        db,
        position,
    )
