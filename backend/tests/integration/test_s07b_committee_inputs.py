"""Committee evidence summaries and audit data without external provider calls."""
import unittest
from copy import deepcopy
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

    def save_assessment(self):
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
        return aid, draft, run, context

    def test_saved_version_survives_correction(self):
        aid, draft, run, context = self.save_assessment()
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

    def edit_case(self):
        aid, draft, _, _ = self.save_assessment()
        path = f"/ai/committee/applications/{self.app}/evaluation-drafts/{aid}"
        headers = {"Authorization": "Bearer " + create_access_token(str(self.reviewer))}
        request = dict(criterion_id=draft.criterion_drafts[0].criterion_id, expected_version=1,
                       assessment="Review the submitted evidence.", reason="Clarify the scope",
                       uncertainty="Evidence incomplete", missing_information=["Additional detail"])
        return aid, path, headers, request

    def test_two_edits_preserve_original_after_live_changes(self):
        aid, path, headers, request = self.edit_case()
        original = deepcopy(self.db.get(AIArtifact, aid).payload_json)
        first = self.client.post(path + "/edits", headers=headers, json=request)
        self.assertEqual(first.status_code, 201, first.text)
        self.execute("UPDATE degrees SET title='New live title' WHERE id=:d", d=self.degree)
        self.execute("""UPDATE academic_positions SET title='New live advert'
                        WHERE id=(SELECT position_id FROM applications WHERE id=:a)""", a=self.app)
        self.db.commit()
        self.decide(self.reviewer, 1, "REJECTED")
        second = dict(request, expected_version=2, assessment="Additional review required.",
                      reason="Clarify uncertainty")
        response = self.client.post(path + "/edits", headers=headers, json=second)
        self.assertEqual(response.status_code, 201, response.text)
        self.db.expunge_all()
        reviewed = self.client.get(path + "/reviewed", headers=headers)
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()["current_version"], 3)
        section = reviewed.json()["evaluation_draft"]["criterion_drafts"][0]
        self.assertEqual(section["assessment"], second["assessment"])
        history = self.client.get(path + "/history", headers=headers)
        self.assertEqual(history.status_code, 200, history.text)
        events = history.json()["events"]
        self.assertEqual([e["new_version"] for e in events], [2, 3])
        self.assertEqual([e["reason"] for e in events], [request["reason"], second["reason"]])
        self.assertTrue(all(e["reviewer_id"] == self.reviewer and e["created_at"] for e in events))
        self.assertEqual(events[0]["before_json"], original["evaluation_draft"]["criterion_drafts"][0])
        self.assertEqual(events[0]["after_json"], events[1]["before_json"])
        self.assertEqual(events[1]["after_json"], section)
        self.assertEqual(self.db.get(AIArtifact, aid).payload_json, original)

    def test_stale_correction_does_not_append_history(self):
        _, path, headers, request = self.edit_case()
        first = self.client.post(path + "/edits", headers=headers, json=request)
        self.assertEqual(first.status_code, 201, first.text)
        stale = self.client.post(path + "/edits", headers=headers,
                                 json=dict(request, assessment="Stale correction"))
        self.assertEqual(stale.status_code, 409, stale.text)
        history = self.client.get(path + "/history", headers=headers).json()
        self.assertEqual((history["current_version"], len(history["events"])), (2, 1))
        self.assertEqual(history["events"][0]["event_id"], first.json()["event_id"])

    def test_candidate_cannot_read_or_append_committee_corrections(self):
        aid, path, headers, request = self.edit_case()
        candidate = {"Authorization": "Bearer " + create_access_token(str(self.owner))}
        for suffix in ("", "/history", "/reviewed"):
            response = self.client.get(path + suffix, headers=candidate)
            self.assertIn(response.status_code, (403, 404))
        response = self.client.post(path + "/edits", headers=candidate, json=request)
        self.assertIn(response.status_code, (403, 404))
        self.db.expire_all()
        self.assertEqual(self.db.get(AIArtifact, aid).version, 1)
        self.assertEqual(self.client.get(path + "/history", headers=headers).json()["events"], [])
