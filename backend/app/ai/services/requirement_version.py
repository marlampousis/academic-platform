"""Prepare a reviewed requirement set. Persistence supplies authority and time."""

from dataclasses import asdict
from typing import TYPE_CHECKING
from unicodedata import normalize

from app.ai.schemas.matching import PositionRequirements

if TYPE_CHECKING:
    from app.ai.services.position_context_service import PositionContext


def _key(value: str) -> str:
    return normalize("NFC", " ".join(value.split())).casefold()


def prepare_requirement_version(
    *,
    source: "PositionContext",
    current: "PositionContext",
    draft: dict,
) -> dict:
    """Compare the server's extraction snapshot with the position at approval.

    The caller must reload the current position under lock in the write
    transaction. Literal quotations establish provenance, not semantic accuracy.
    """
    if source != current:
        raise ValueError("Position changed since extraction")
    if not source.title.strip() or not source.description.strip():
        raise ValueError("Missing position title or description")
    if not isinstance(draft, dict) or type(draft.get("position_id")) is not int:
        raise ValueError("Invalid position ID")
    reviewed = PositionRequirements.model_validate(draft)
    if (reviewed.position_id, reviewed.position_title) != (
        source.position_id, source.title
    ):
        raise ValueError("Requirements belong to a different position")
    if not reviewed.requirements:
        raise ValueError("At least one requirement is necessary")

    ids, criteria, excerpts = set(), set(), set()
    for item in reviewed.requirements:
        identifier = item.requirement_id
        criterion = _key(item.description)
        excerpt = _key(item.source_excerpt)
        if not criterion or not excerpt:
            raise ValueError("Blank criterion or quotation")
        if not identifier.strip() or identifier != identifier.strip():
            raise ValueError("Invalid requirement ID")
        if _key(identifier) in ids:
            raise ValueError("Duplicate requirement ID")
        if criterion in criteria:
            raise ValueError("Duplicate criterion")
        if item.source_excerpt not in source.description:
            raise ValueError("Quotation missing from position description")
        if excerpt in excerpts:
            raise ValueError("Duplicate quotation")
        ids.add(_key(identifier))
        criteria.add(criterion)
        excerpts.add(excerpt)

    return {
        "schema_version": 1,
        "source": asdict(source),
        "position_requirements": reviewed.model_dump(mode="json"),
    }
