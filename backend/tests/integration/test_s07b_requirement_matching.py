"""Candidate HTTP matching with real approval storage and no network calls."""
import unittest
from copy import deepcopy
from sqlalchemy.orm.attributes import set_committed_value
from app.ai.services.matching_retrieval_service import (
    get_saved_matching_report, MatchingArtifactInvalid,
)
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import text

from app.ai.models import AIArtifact
from app.ai.schemas.matching import AcademicMatchingDraft
from app.applications.snapshot_storage import stage_snapshot
from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
import test_s07b_requirement_versions as versions


class TestApprovedMatching(unittest.TestCase):
    insert = versions.TestRequirementVersions.insert

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        fx = stack.enter_context(evaluation_concurrency_fixture(pending_decisions=True))
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.aid, self.admin = fx["application_id"], fx["admin_id"]
        self.pid = self.db.scalar(text("SELECT position_id FROM applications WHERE id=:a"),
                                  {"a": self.aid})
        self.people = [(fx["candidate_id"], self.aid), (fx["other_id"], self.db.scalar(
            text("SELECT id FROM applications WHERE user_id=:u AND position_id=:p"),
            {"u": fx["other_id"], "p": self.pid}))]
        from app.ai.services.position_context_service import get_position_context
        from app.ai.services.requirement_version import prepare_requirement_version

        source = get_position_context(self.db, position_id=self.pid)
        self.payload = prepare_requirement_version(
            source=source, current=source,
            draft=dict(position_id=self.pid, position_title=source.title, requirements=[
                dict(requirement_id="REQ-001", priority="REQUIRED", category="RESEARCH",
                     description="Research experience", source_excerpt=source.description)]))
        stack.enter_context(patch("app.ai.matching_router.settings", SimpleNamespace(
            GEMINI_MODEL="test-model", GOOGLE_API_KEY="test-only")))
        self.factory = stack.enter_context(patch("app.ai.matching_router.create_matching_service"))
        self.factory.return_value.match.side_effect = self.answer

    def answer(self, *, context, requirements):
        return AcademicMatchingDraft(
            application_id=context.application_id, position_id=self.pid,
            profile_id=context.candidate.profile_id, summary="Manual review required",
            matches=[dict(requirement_id=requirements.requirements[0].requirement_id,
                          finding="INSUFFICIENT_EVIDENCE", explanation="Review needed",
                          uncertainty="Missing research evidence")])

    def freeze(self, index):
        uid, aid = self.people[index]
        self.db.execute(text("UPDATE applications SET status='DRAFT', submitted_at=NULL "
                             "WHERE id=:a"), {"a": aid})
        stage_snapshot(self.db, application_id=aid, owner_id=uid, upload_dir=self.root)
        self.db.execute(text("UPDATE applications SET status='ELIGIBLE', submitted_at=now() "
                             "WHERE id=:a"), {"a": aid})
        self.db.commit()

    def post(self, index=0):
        uid, aid = self.people[index]
        return self.client.post(f"/ai/applications/{aid}/matching-drafts", headers={
            "Authorization": "Bearer " + create_access_token(str(uid))})

    def locked(self):
        return self.db.scalar(text("SELECT version FROM position_requirement_locks "
                                   "WHERE position_id=:p"), {"p": self.pid})

    def test_missing_approval_stops_before_provider(self):
        self.freeze(0)
        self.assertEqual(self.post().status_code, 409)
        self.factory.assert_not_called()
        self.assertIsNone(self.locked())

    def test_missing_snapshot_rolls_back_lock_before_failure_audit(self):
        self.insert()
        self.db.commit()
        self.assertEqual(self.post().status_code, 409)
        self.factory.assert_not_called()
        self.assertIsNone(self.locked())

    def test_provider_failure_keeps_first_submitted_version(self):
        self.insert()
        self.freeze(0)
        self.factory.return_value.match.side_effect = RuntimeError("Simulated outage")
        self.assertEqual(self.post().status_code, 502)
        self.assertEqual(self.locked(), 1)

    def test_two_candidates_reuse_original_approval_and_advert(self):
        approval_id = self.insert().id
        self.freeze(0)
        self.freeze(1)
        for index, (_, aid) in enumerate(self.people):
            if index:
                self.db.execute(text("UPDATE academic_positions SET title='Edited' WHERE id=:p"),
                                {"p": self.pid})
                self.db.commit()
            response = self.post(index)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertTrue(response.json()["requires_human_review"])
            call = self.factory.return_value.match.call_args.kwargs
            self.assertEqual(call["context"].position.title, self.payload["source"]["title"])
            saved = self.db.query(AIArtifact).filter_by(
                application_id=aid, artifact_type="ACADEMIC_MATCHING"
            ).order_by(AIArtifact.id.desc()).first().payload_json
            self.assertEqual(saved["requirement_approval"], dict(
                id=approval_id, version=1, position_id=self.pid))
            self.assertEqual(saved["position_requirements"], self.payload["position_requirements"])
        self.assertEqual(self.locked(), 1)

    def test_preview_follows_new_approval_without_rewriting_history(self):
        self.db.execute(text("UPDATE applications SET status='DRAFT', submitted_at=NULL "
                             "WHERE id=:a"), {"a": self.aid})
        self.insert()
        self.db.commit()
        first = self.post()
        self.assertEqual(first.status_code, 200, first.text)
        artifact_id = self.db.query(AIArtifact.id).filter_by(
            application_id=self.aid, artifact_type="ACADEMIC_MATCHING"
        ).order_by(AIArtifact.id.desc()).first()[0]
        self.payload["position_requirements"]["requirements"][0]["priority"] = "DESIRABLE"
        self.insert(version=2)
        self.db.commit()
        second = self.post()
        self.assertEqual(second.status_code, 200, second.text)
        self.assertIsNone(self.locked())
        current = self.factory.return_value.match.call_args.kwargs["requirements"]
        self.assertEqual(current.requirements[0].priority, "DESIRABLE")
        old = self.client.get(f"/ai/matching-artifacts/{artifact_id}", headers={
            "Authorization": "Bearer " + create_access_token(str(self.people[0][0]))})
        self.assertEqual(old.status_code, 200, old.text)
        self.assertEqual(old.json()["position_requirements"]["requirements"][0]["priority"],
                         "REQUIRED")

    def submitted_artifact(self):
        self.insert()
        self.freeze(0)
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        return self.db.query(AIArtifact).filter_by(
            application_id=self.aid, artifact_type="ACADEMIC_MATCHING"
        ).order_by(AIArtifact.id.desc()).first()

    def read_report(self, row):
        return get_saved_matching_report(
            self.db, artifact_id=row.id, owner_user_id=self.people[0][0])

    def test_submitted_provenance(self):
        row = self.submitted_artifact()
        trace = self.read_report(row).provenance
        self.assertEqual(trace.run_id, row.run_id)
        self.assertEqual((trace.provider, trace.model_name), ("gemini", "test-model"))
        self.assertEqual(trace.prompt_version, "academic-matching-v1")
        self.assertEqual(trace.evidence_source, "SUBMISSION_SNAPSHOT")
        self.assertEqual(trace.snapshot_application_id, self.aid)
        self.assertTrue(trace.snapshot_captured_at.endswith("+00:00"))
        self.assertEqual(trace.approval.version, self.locked())
        self.assertEqual(trace.approval.position_id, self.pid)

    def test_legacy_report_has_no_invented_trace(self):
        row = self.submitted_artifact()
        payload = deepcopy(row.payload_json)
        del payload["matching_provenance"]
        # Simulate the old format only in memory. Never rewrite historical artifacts.
        set_committed_value(row, "payload_json", payload)
        self.assertIsNone(self.read_report(row).provenance)

    def test_inconsistent_trace_is_rejected(self):
        row = self.submitted_artifact()
        original = deepcopy(row.payload_json)
        for key, value in (("run_id", row.run_id + 1), ("provider", "other"),
                           ("model_name", "wrong"), ("prompt_version", "unknown"),
                           ("snapshot_application_id", self.aid + 1),
                           ("snapshot_captured_at", None), ("evidence_source", "DRAFT_AT_MATCH")):
            payload = deepcopy(original)
            payload["matching_provenance"][key] = value
            set_committed_value(row, "payload_json", payload)
            with self.subTest(field=key), self.assertRaises(MatchingArtifactInvalid):
                self.read_report(row)

    def test_approval_is_checked_against_database(self):
        row = self.submitted_artifact()
        payload = deepcopy(row.payload_json)
        payload["requirement_approval"]["id"] += 1
        payload["matching_provenance"]["approval"] = payload["requirement_approval"]
        set_committed_value(row, "payload_json", payload)
        with self.assertRaises(MatchingArtifactInvalid):
            self.read_report(row)

    def test_preview_has_no_submission_reference(self):
        self.db.execute(text("UPDATE applications SET status='DRAFT', submitted_at=NULL "
                             "WHERE id=:a"), {"a": self.aid})
        self.insert()
        self.db.commit()
        self.assertEqual(self.post().status_code, 200)
        row = self.db.query(AIArtifact).filter_by(
            application_id=self.aid, artifact_type="ACADEMIC_MATCHING"
        ).order_by(AIArtifact.id.desc()).first()
        trace = self.read_report(row).provenance
        self.assertEqual(trace.evidence_source, "DRAFT_AT_MATCH")
        self.assertIsNone(trace.snapshot_application_id)
        self.assertIsNone(trace.snapshot_captured_at)
