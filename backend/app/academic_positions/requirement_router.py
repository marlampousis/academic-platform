"""Administrator review of position requirements. Extraction never approves."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.academic_positions.models import AcademicPosition
from app.academic_positions.requirement_versions import PositionRequirementVersion as Version
from app.ai.schemas.matching import PositionRequirements
from app.ai.services.position_context_service import (
    PositionContext, PositionContextError, PositionNotFound, get_position_context,
)
from app.ai.services.position_requirements_service import (
    PositionRequirementsError, create_gemini_requirements_service,
)
from app.ai.services.requirement_version import prepare_requirement_version
from app.auth.permissions import require_roles
from app.core.database import get_db
from app.users.models import User

router = APIRouter(prefix="/positions/{position_id}/requirements", tags=["Position requirements"])
PositionId = Annotated[int, Path(gt=0, le=2147483647)]
Admin = Annotated[User, Depends(require_roles("SUPER_ADMIN"))]
Database = Annotated[Session, Depends(get_db)]


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=0, strict=True)
    source: PositionContext
    position_requirements: PositionRequirements


class Approval(BaseModel):
    version: int
    approved_by: int
    approved_at: datetime
    source: PositionContext
    position_requirements: PositionRequirements


def _context(db, position_id):
    try:
        return get_position_context(db, position_id=position_id)
    except PositionNotFound as exc:
        raise HTTPException(404, "Position not found") from exc
    except PositionContextError as exc:
        raise HTTPException(409, "Position needs a title and description") from exc


def _latest(db, position_id):
    return db.scalar(select(Version).where(Version.position_id == position_id)
                     .order_by(Version.version.desc()).limit(1))


def _response(row):
    return Approval(version=row.version, approved_by=row.approved_by,
                    approved_at=row.approved_at, source=row.payload["source"],
                    position_requirements=row.payload["position_requirements"])


@router.post("/extract")
def extract(position_id: PositionId, admin: Admin, db: Database) -> Review:
    source = _context(db, position_id)
    latest = _latest(db, position_id)
    expected = latest.version if latest else 0
    # Release the read transaction before waiting for the external provider.
    db.rollback()
    try:
        service = create_gemini_requirements_service()
    except ValueError as exc:
        raise HTTPException(503, "Requirements provider unavailable") from exc
    try:
        draft = service.extract(position_id=position_id, position_title=source.title,
                                position_description=source.description)
    except PositionRequirementsError as exc:
        raise HTTPException(502, "Requirements extraction failed") from exc
    return Review(source=source, expected_version=expected, position_requirements=draft)


@router.get("/latest")
def latest_approval(position_id: PositionId, admin: Admin, db: Database) -> Approval:
    row = _latest(db, position_id)
    if row is None:
        raise HTTPException(404, "No approved requirements")
    return _response(row)


@router.post("/approve", status_code=201)
def approve(position_id: PositionId, review: Review, admin: Admin, db: Database) -> Approval:
    try:
        # Serialize first approvals too, when there is no version row to lock.
        position = db.get(AcademicPosition, position_id, populate_existing=True,
                          with_for_update={"of": AcademicPosition})
        if position is None:
            raise HTTPException(404, "Position not found")
        current = _context(db, position_id)
        latest = _latest(db, position_id)
        version = latest.version if latest else 0
        if review.expected_version != version or review.source != current:
            raise HTTPException(409, "Position or approval changed. Review again.")
        try:
            payload = prepare_requirement_version(
                source=current, current=current,
                draft=review.position_requirements.model_dump(mode="json"),
            )
        except ValueError as exc:
            raise HTTPException(422, "Invalid requirements or source excerpts") from exc
        row = Version(position_id=position_id, version=version + 1,
                      approved_by=admin.id, payload=payload)
        db.add(row)
        db.flush()
        db.refresh(row)
        result = _response(row)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Approval conflicted with database constraints") from exc
    except Exception:
        db.rollback()
        raise
