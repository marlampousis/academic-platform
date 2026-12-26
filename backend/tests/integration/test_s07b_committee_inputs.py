"""Committee evidence summaries and audit data without external provider calls."""
import unittest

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
            source_matching_artifact_id=context.matching_report.artifact_id, latency_ms=1)
        self.decide(self.reviewer, 1, "REJECTED")
        self.db.expunge_all()
        saved = self.db.get(AIArtifact, aid).payload_json["verification_audit"]
        self.assertEqual(saved["review_versions"][0]["version"], 1)
        self.assertEqual(self.context().authorized.validation.verification["review_versions"][0]["version"], 2)

    def test_cancelled_assignment(self):
        self.execute("UPDATE committee_applications SET status='CANCELLED' WHERE id=:a", a=self.assignment)
        self.db.commit()
        with self.assertRaises(CommitteeMatchingAccessDenied):
            self.context()
