
from dataclasses import dataclass
from typing import Iterable

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
    CriterionEvaluationDraft,
)

from app.ai.services.evaluation_draft_edit_validation_service import (
    EDITABLE_FIELDS,
)


EDIT_SOURCE = "EVALUATION_DRAFT_EDIT"
EDIT_ACTION = "EDIT_CRITERION"


class EvaluationDraftHistoryError(ValueError):
    """Stored human-edit history is inconsistent."""


@dataclass(frozen=True)
class ReviewedEvaluationDraft:
    draft: AcademicEvaluationDraft
    original_version: int
    current_version: int
    total_edits: int


def reconstruct_reviewed_evaluation_draft(
    *,
    original_draft: AcademicEvaluationDraft,
    events: Iterable,
    artifact_version: int,
) -> ReviewedEvaluationDraft:
    """
    Replay validated human edits over the original AI draft.

    The original object and stored artifact payload remain
    unchanged.

    Events must be supplied in chronological database order.
    """

    if type(artifact_version) is not int or artifact_version < 1:
        raise EvaluationDraftHistoryError(
            "Invalid artifact version"
        )

    reviewed = original_draft.model_copy(deep=True)
    current_version = 1
    total_edits = 0

    for event in events:
        metadata = event.after_json

        # Do not mix S05 feedback with S06 human edits.
        if (
            event.action != EDIT_ACTION
            and (
                not isinstance(metadata, dict)
                or metadata.get("source") != EDIT_SOURCE
            )
        ):
            continue

        if (
            event.action != EDIT_ACTION
            or not isinstance(metadata, dict)
            or metadata.get("source") != EDIT_SOURCE
            or type(metadata.get("schema_version")) is not int
            or metadata.get("schema_version") != 1
        ):
            raise EvaluationDraftHistoryError(
                "Invalid evaluation edit event"
            )

        criterion_id = metadata.get("criterion_id")
        previous_version = metadata.get("previous_version")
        new_version = metadata.get("new_version")

        if (
            type(criterion_id) is not int
            or type(previous_version) is not int
            or type(new_version) is not int
            or previous_version != current_version
            or new_version != current_version + 1
        ):
            raise EvaluationDraftHistoryError(
                "Human edit version sequence is invalid"
            )

        matches = [
            index
            for index, section in enumerate(
                reviewed.criterion_drafts
            )
            if section.criterion_id == criterion_id
        ]

        if len(matches) != 1:
            raise EvaluationDraftHistoryError(
                "Edited criterion was not found"
            )

        index = matches[0]
        before = reviewed.criterion_drafts[
            index
        ].model_dump(mode="json")

        # JSON numbers and booleans can compare equal in Python. Require
        # schema-valid snapshots before comparing the actual stored values.
        try:
            CriterionEvaluationDraft.model_validate(event.before_json, strict=True)
        except (ValueError, TypeError) as exc:
            raise EvaluationDraftHistoryError("Invalid previous criterion") from exc

        if event.before_json != before:
            raise EvaluationDraftHistoryError(
                "Human edit does not match previous version"
            )

        try:
            after = CriterionEvaluationDraft.model_validate(
                metadata["criterion"], strict=True
            )
        except (ValueError, KeyError, TypeError) as exc:
            raise EvaluationDraftHistoryError(
                "Invalid stored edited criterion"
            ) from exc

        after_data = after.model_dump(mode="json")

        if after.criterion_id != criterion_id:
            raise EvaluationDraftHistoryError(
                "Stored criterion identity mismatch"
            )

        # Only narrative fields may change.
        for field in before:
            if (
                field not in EDITABLE_FIELDS
                and before[field] != after_data[field]
            ):
                raise EvaluationDraftHistoryError(
                    "Human edit changed protected fields"
                )

        if before == after_data:
            raise EvaluationDraftHistoryError(
                "Stored edit contains no changes"
            )

        reviewed.criterion_drafts[index] = after

        current_version = new_version
        total_edits += 1

    if current_version != artifact_version:
        raise EvaluationDraftHistoryError(
            "Artifact version does not match edit history"
        )

    return ReviewedEvaluationDraft(
        draft=reviewed,
        original_version=1,
        current_version=current_version,
        total_edits=total_edits,
    )
