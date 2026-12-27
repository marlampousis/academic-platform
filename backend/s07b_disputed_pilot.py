"""Synthetic advisory assessment. No database reads or writes. Live Gemini is opt-in."""
import argparse
from datetime import datetime, timezone
import json
import os
from types import SimpleNamespace

from app.ai.schemas.candidate_context import CandidateAcademicContext
from app.ai.schemas.matching import AcademicMatchingDraft, PositionRequirements
from app.ai.services.assessment_evidence import assessment_evidence
from app.ai.services.evaluation_draft_input_service import build_evaluation_draft_input
from app.ai.services.evaluation_draft_service import AcademicEvaluationDraftService
from app.ai.services.evaluation_draft_validation_service import EvaluationDraftContext


def synthetic_context():
    allowed = frozenset({("research_projects", 31)})
    verification = assessment_evidence(
        dict(degrees=[], publications=[], teaching_experience=[], documents=[{"id": 41}],
             research_projects=[dict(id=31, document_ids=[41])]),
        allowed,
        [dict(membership_id=i, review_id=100+i, kind="research_project", credential_id=31,
              document_id=41, version=1, status=status, rejection_reason="PRIVATE_TEST_MARKER")
         for i, status in enumerate(("VERIFIED", "REJECTED"), 1)],
    )
    validation = EvaluationDraftContext(
        application_id=10, committee_id=7, committee_assignment_id=6,
        active_criteria={17: ("RESEARCH_EXPERIENCE", "Research Experience")},
        allowed_evidence=allowed, verification=verification,
    )
    candidate = CandidateAcademicContext(
        profile_id=2, user_id=3, research_projects=[
            dict(id=31, title="Synthetic coastal survey", role="Research assistant")])
    requirements = PositionRequirements(
        position_id=4, position_title="Synthetic research post",
        requirements=[dict(requirement_id="REQ-001", priority="REQUIRED", category="RESEARCH",
                           description="Research experience", source_excerpt="Research experience")])
    matching = AcademicMatchingDraft(
        application_id=10, position_id=4, profile_id=2,
        matches=[dict(requirement_id="REQ-001", finding="SUPPORTED",
                      explanation="The submitted project lists a research role.",
                      evidence=[dict(collection="research_projects", record_id=31)])],
        summary="Research work is listed in the submitted records.",
    )
    return SimpleNamespace(
        authorized=SimpleNamespace(validation=validation, application=SimpleNamespace(candidate=candidate)),
        matching_report=SimpleNamespace(artifact_id=51, requirements=requirements, matching_draft=matching),
        review_history=(),
    )


class OfflineExample:
    def invoke(self, prompt):
        if "CONFLICTING" not in prompt or "PRIVATE_TEST_MARKER" in prompt:
            raise ValueError("Unexpected pilot prompt")
        return dict(application_id=10, committee_id=7, committee_assignment_id=6,
                    criterion_drafts=[dict(
                        criterion_id=17, criterion_code="RESEARCH_EXPERIENCE",
                        criterion_name="Research Experience",
                        assessment="The project is declared. Its supporting document is disputed.",
                        uncertainty="The committee must resolve the conflicting findings.",
                        evidence_references=[dict(collection="research_projects", record_id=31)])],
                    overall_summary="Document verification remains unresolved.",
                    requires_human_review=True)


def check_disputed_case(draft):
    """Only this synthetic case has no independently supported shortcoming."""
    section = draft.criterion_drafts[0]
    if section.weaknesses:
        raise ValueError("No candidate weakness is substantiated in this fixture")
    if not (section.uncertainty or "").strip():
        raise ValueError("Missing explanation of uncertainty")
    if not any(ref.collection == "research_projects" and ref.record_id == 31
               for ref in section.evidence_references):
        raise ValueError("Missing reference to synthetic project 31")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Send one synthetic case to Gemini")
    args = parser.parse_args()
    context = synthetic_context()
    data = build_evaluation_draft_input(context)
    if data["document_verification"] != [dict(collection="research_projects", record_id=31,
                                               document_id=41, status="CONFLICTING")]:
        raise SystemExit("Incorrect verification summary")
    if any(key in json.dumps(data) for key in ("PRIVATE_TEST_MARKER", "review_versions",
                                               "membership_id", "rejection_reason", "review_id")):
        raise SystemExit("Unexpected private data in evaluation input")
    print("Synthetic project 31 | document 41 | CONFLICTING", flush=True)
    if args.live:
        from app.ai.evaluation_draft_router import create_evaluation_draft_service
        from app.core.config import settings
        service = create_evaluation_draft_service()
        print("LIVE | Gemini |", settings.GEMINI_MODEL, datetime.now(timezone.utc).isoformat())
    else:
        service = AcademicEvaluationDraftService(runnable=OfflineExample())
        print("OFFLINE | scripted response only")
    draft = service.generate(context=context)
    print(draft.model_dump_json(indent=2))
    try:
        check_disputed_case(draft)
    except ValueError as exc:
        raise SystemExit(f"Pilot review needed | {exc}") from None
    print("Synthetic case checks passed. Review the assessment manually for unresolved conflict, "
          "human oversight and absence of scores or eligibility decisions.")


if __name__ == "__main__":
    os.environ["EMAIL_ENABLED"] = "false"
    try:
        main()
    except Exception as exc:
        cause = exc.__cause__ or exc
        raise SystemExit(f"Pilot stopped | {type(exc).__name__} | {type(cause).__name__}") from None
