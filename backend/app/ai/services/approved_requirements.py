"""Read the exact approved advert and criteria together, without calling an AI."""
from dataclasses import dataclass

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academic_positions.requirement_versions import PositionRequirementVersion
from app.ai.schemas.matching import PositionRequirements
from app.ai.services.position_context_service import PositionContext
from app.ai.services.requirement_version import prepare_requirement_version


class ApprovalUnavailable(Exception):
    """The selected approval is missing or inconsistent. Do not silently substitute another."""


@dataclass(frozen=True)
class ApprovedRequirements:
    approval_id: int
    version: int
    position: PositionContext
    requirements: PositionRequirements


def load_approved_requirements(
    db: Session, *, position_id: int, version: int
) -> ApprovedRequirements:
    row = db.scalar(select(PositionRequirementVersion).where(
        PositionRequirementVersion.position_id == position_id,
        PositionRequirementVersion.version == version,
    ))
    if row is None:
        raise ApprovalUnavailable("Missing approved requirements")
    try:
        # Validate against the stored advertisement, even after live advert edits.
        source = TypeAdapter(PositionContext).validate_python(row.payload["source"])
        if source.position_id != position_id:
            raise ValueError("Position mismatch")
        checked = prepare_requirement_version(
            source=source, current=source, draft=row.payload["position_requirements"],
        )
        if checked != row.payload:
            raise ValueError("Unexpected approval format")
        requirements = PositionRequirements.model_validate(checked["position_requirements"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ApprovalUnavailable("Invalid approved requirements") from exc
    return ApprovedRequirements(row.id, row.version, source, requirements)


def select_matching_requirements(db: Session, *, application_id: int,
                                 position_id: int, owner_id: int) -> ApprovedRequirements:
    """Stage a lock for submitted matches. Caller commits or rolls back before AI work."""
    from app.academic_positions.models import AcademicPosition
    from app.academic_positions.requirement_versions import PositionRequirementLock
    from app.applications.models import Application
    from app.ai.services.position_context_service import get_position_context

    position = db.get(AcademicPosition, position_id, populate_existing=True,
                      with_for_update={"of": AcademicPosition})
    application = db.get(Application, application_id, populate_existing=True,
                         with_for_update={"of": Application})
    if (position is None or application is None or application.position_id != position_id
            or application.user_id != owner_id):
        raise ApprovalUnavailable("Application mismatch")
    preview = application.status == "DRAFT" and application.submitted_at is None
    if not preview and (application.status not in {"SUBMITTED", "UNDER_REVIEW", "ELIGIBLE"}
                        or application.submitted_at is None):
        raise ApprovalUnavailable("Invalid application state")

    locked = db.get(PositionRequirementLock, position_id)
    if locked is not None:
        return load_approved_requirements(db, position_id=position_id, version=locked.version)
    version = db.scalar(select(PositionRequirementVersion.version)
                        .where(PositionRequirementVersion.position_id == position_id)
                        .order_by(PositionRequirementVersion.version.desc()).limit(1))
    if version is None:
        raise ApprovalUnavailable("No approved requirements")
    approval = load_approved_requirements(db, position_id=position_id, version=version)
    if approval.position != get_position_context(db, position_id=position_id):
        raise ApprovalUnavailable("Advert changed since approval")
    if not preview:
        db.add(PositionRequirementLock(position_id=position_id, application_id=application_id,
                                       version=version))
        db.flush()
    return approval
