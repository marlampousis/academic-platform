
from app.ai.services.evaluation_draft_review_context_service import (
    EvaluationDraftReviewContext,
)


class EvaluationDraftInputError(ValueError):
    """The generation input is inconsistent."""


EVIDENCE_COLLECTIONS = (
    "degrees",
    "publications",
    "research_projects",
    "teaching_experience",
)


def build_evaluation_draft_input(
    context: EvaluationDraftReviewContext,
) -> dict:
    """
    Prepare a bounded, structured input for Gemini.

    Only permitted candidate academic records are included.
    Historical AI findings and human feedback are labeled
    as separate sources.
    """
    validation = context.authorized.validation
    candidate = context.authorized.application.candidate
    report = context.matching_report

    matching = report.matching_draft

    if (
        matching.application_id != validation.application_id
        or matching.profile_id != candidate.profile_id
    ):
        raise EvaluationDraftInputError(
            "Matching context identity mismatch"
        )

    records = {}

    for collection in EVIDENCE_COLLECTIONS:
        permitted_records = []

        for record in getattr(candidate, collection):
            reference = (collection, record.id)

            if reference not in validation.allowed_evidence:
                raise EvaluationDraftInputError(
                    f"Unauthorized evidence reference: {reference}"
                )

            permitted_records.append(
                record.model_dump(mode="json")
            )

        records[collection] = permitted_records

    review_history = []

    for event in context.review_history:
        if event.get("artifact_id") != report.artifact_id:
            raise EvaluationDraftInputError(
                "Review event belongs to another artifact"
            )

        review_history.append({
            "action": event["action"],
            "review_scope": event["review_scope"],
            "requirement_id": event.get("requirement_id"),
            "comment": event.get("comment"),
        })

    criteria = [
        {
            "criterion_id": criterion_id,
            "criterion_code": code,
            "criterion_name": name,
        }
        for criterion_id, (code, name)
        in sorted(validation.active_criteria.items())
    ]

    verification = getattr(validation, "verification", None)
    return {
        **({"document_verification": verification["summaries"]} if verification else {}),
        "application_id": validation.application_id,
        "committee_id": validation.committee_id,
        "committee_assignment_id": (
            validation.committee_assignment_id
        ),
        "evaluation_criteria": criteria,
        "candidate_academic_records": records,
        "historical_ai_matching": {
            "artifact_id": report.artifact_id,
            "position_requirements": (
                report.requirements.model_dump(mode="json")
            ),
            "matching_draft": (
                matching.model_dump(mode="json")
            ),
        },
        "human_review_feedback": review_history,
        "requires_human_review": True,
    }
