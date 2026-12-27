"""Committee evidence summaries and audit data without external provider calls."""
import unittest
from unittest.mock import Mock

from app.ai.services.academic_matching_service import AcademicMatchingService
from app.ai.services.application_matching_context_service import get_application_matching_context
from app.ai.schemas.matching import PositionRequirements
from app.core.security import create_access_token

import test_s07b_matching_snapshot as snapshots
from app.ai.schemas.evaluation_draft import AcademicEvaluationDraft
from app.ai.services.evaluation_draft_review_context_service import build_evaluation_draft_review_context
from app.ai.services.evaluation_draft_input_service import build_evaluation_draft_input
from app.ai.services.evaluation_draft_persistence_service import (
    start_evaluation_draft_run, complete_evaluation_draft_run,
)
from app.ai.services.committee_matching_access_service import CommitteeMatchingAccessDenied
from app.ai.models import AIArtifact


class TestCommitteeInputs(unittest.TestCase):
    execute = snapshots.TestMatchingSnapshot.execute
    document = snapshots.TestMatchingSnapshot.document
    attach = snapshots.TestMatchingSnapshot.attach
    freeze = snapshots.TestMatchingSnapshot.freeze
    decide = snapshots.TestMatchingSnapshot.decide

    def setUp(self):
        snapshots.TestMatchingSnapshot.setUp(self)
        self.freeze()

    def context(self):
        return build_evaluation_draft_review_context(
            self.db, application_id=self.app, reviewer_id=self.reviewer, reviewer_role="REVIEWER"
        )

    def test_prompt_has_no_private_review_data(self):
        self.decide(self.reviewer, 0, "REJECTED")
        data = build_evaluation_draft_input(self.context())
        rows = data["document_verification"]
        self.assertEqual({r["document_id"]: r["status"] for r in rows},
                         {self.one: "PENDING", self.two: "REJECTED"})
        self.assertNotIn("Private reason", str(data))
        self.assertNotIn("review_versions", str(data))
        self.assertNotIn("membership_id", str(data))

    def test_saved_version_survives_correction(self):
        self.decide(self.reviewer, 0, "VERIFIED")
        context = self.context()
        validation = context.authorized.validation
        draft = AcademicEvaluationDraft(
            application_id=self.app, committee_id=validation.committee_id,
            committee_assignment_id=self.assignment, overall_summary="Advisory test",
            criterion_drafts=[dict(criterion_id=key, criterion_code=code, criterion_name=name,
                                   assessment="Review required")
                              for key, (code, name) in validation.active_criteria.items()])
        run = start_evaluation_draft_run(self.db, reviewer_id=self.reviewer, model_name="test-only")
        aid = complete_evaluation_draft_run(
            self.db, run_id=run, reviewer_id=self.reviewer, application_id=self.app,
            committee_assignment_id=self.assignment, draft=draft, validation_context=validation,
            source_matching_artifact_id=context.matching_report.artifact_id, latency_ms=1,
            review_context=context)
        self.decide(self.reviewer, 1, "REJECTED")
        self.db.expunge_all()
        from app.ai.services.committee_matching_access_service import authorize_committee_matching_access
        from app.ai.services.evaluation_draft_retrieval_service import get_saved_evaluation_draft

        access = authorize_committee_matching_access(
            self.db, application_id=self.app, reviewer_id=self.reviewer, reviewer_role="REVIEWER")
        original = get_saved_evaluation_draft(self.db, artifact_id=aid, access=access)
        self.assertEqual(original.evaluation_draft, draft)
        self.assertEqual(original.provenance.run_id, run)
        self.assertEqual(original.provenance.source_run_id, context.matching_report.run_id)
        self.assertEqual(original.provenance.model_name, "test-only")
        self.assertEqual(original.provenance.feedback_event_ids,
                         [event["event_id"] for event in context.review_history])
        saved = self.db.get(AIArtifact, aid).payload_json["verification_audit"]
        self.assertEqual(saved["review_versions"][0]["version"], 1)
        self.assertEqual(self.context().authorized.validation.verification["review_versions"][0]["version"], 2)

    def test_cancelled_assignment(self):
        self.execute("UPDATE committee_applications SET status='CANCELLED' WHERE id=:a", a=self.assignment)
        self.db.commit()
        with self.assertRaises(CommitteeMatchingAccessDenied):
            self.context()

    def test_candidate_matching_prompt_unchanged_after_private_reviews(self):
        def capture():
            context = get_application_matching_context(self.db, application_id=self.app)
            requirements = PositionRequirements(
                position_id=context.position.position_id, position_title=context.position.title,
                requirements=[dict(requirement_id="REQ-001", category="RESEARCH",
                                   priority="REQUIRED", description="Research experience",
                                   source_excerpt=context.position.description)],
            )
            provider = Mock()
            provider.invoke.return_value = dict(
                application_id=self.app, position_id=context.position.position_id,
                profile_id=context.candidate.profile_id, summary="Manual review required",
                matches=[dict(requirement_id="REQ-001", finding="INSUFFICIENT_EVIDENCE",
                              explanation="Insufficient records", uncertainty="Review needed")],
            )
            draft = AcademicMatchingService(runnable=provider).match(
                context=context, requirements=requirements)
            provider.invoke.assert_called_once()
            return provider.invoke.call_args.args[0], draft.model_dump(mode="json")

        before = capture()
        for version, status in enumerate(("REJECTED", "VERIFIED")):
            self.decide(self.reviewer, version, status)
            self.db.expire_all()
            self.assertEqual(capture(), before)
        for marker in ("Private reason", "document_verification", "review_versions",
                       "eligible_membership_ids", "rejection_reason"):
            self.assertNotIn(marker, before[0])

    def test_candidate_report_does_not_expose_private_review_history(self):
        headers = {"Authorization": "Bearer " + create_access_token(str(self.owner))}
        artifact_id = self.context().matching_report.artifact_id
        path = f"/ai/matching-artifacts/{artifact_id}"
        before = self.client.get(path, headers=headers)
        self.assertEqual(before.status_code, 200, before.text)
        self.decide(self.reviewer, 0, "REJECTED")
        private = self.client.get(self.url, headers=headers)
        self.assertIn(private.status_code, (403, 404))
        after = self.client.get(path, headers=headers)
        self.assertEqual(after.status_code, 200, after.text)
        self.assertEqual(before.json(), after.json())
        for marker in ("Private reason", "verification_audit", "review_versions",
                       "eligible_membership_ids", "rejection_reason"):
            self.assertNotIn(marker, after.text)
            self.assertNotIn(marker, private.text)
