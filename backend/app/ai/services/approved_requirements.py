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
