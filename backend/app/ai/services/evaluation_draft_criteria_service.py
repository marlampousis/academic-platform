
from sqlalchemy.orm import Session

from app.evaluation_criteria.service import (
    get_evaluation_criteria,
)


class EvaluationDraftCriteriaError(ValueError):
    """Official evaluation criteria are missing or invalid."""


def load_active_evaluation_criteria(
    db: Session,
    *,
    committee_id: int,
) -> dict[int, tuple[str, str]]:
    """
    Return trusted active committee criteria.

    The output maps:
        criterion_id -> (official code, official name)

    Only database records are trusted.
    """

    if committee_id <= 0:
        raise EvaluationDraftCriteriaError(
            "Invalid committee ID"
        )

    records = get_evaluation_criteria(
        db,
        committee_id=committee_id,
    )

    active_criteria = {}

    for criterion in records:
        if not criterion.is_active:
            continue

        if criterion.committee_id != committee_id:
            raise EvaluationDraftCriteriaError(
                "Criterion belongs to another committee"
            )

        if criterion.id in active_criteria:
            raise EvaluationDraftCriteriaError(
                "Duplicate criterion ID"
            )

        if (
            not criterion.code
            or not criterion.code.strip()
            or not criterion.name
            or not criterion.name.strip()
        ):
            raise EvaluationDraftCriteriaError(
                "Criterion code or name is missing"
            )

        active_criteria[criterion.id] = (
            criterion.code,
            criterion.name,
        )

    if not active_criteria:
        raise EvaluationDraftCriteriaError(
            "No active criteria for this committee"
        )

    return active_criteria
