"""Persist and retrieve cited records without calling an AI provider."""
import unittest
from unittest.mock import patch

import test_s07b_verification_target as targets
from app.ai.schemas.matching import AcademicMatchingDraft, PositionRequirements
from app.ai.services.application_matching_context_service import get_application_matching_context
from app.ai.services.matching_evidence_service import get_matching_evidence_details
from app.ai.services.matching_persistence_service import start_matching_run, complete_matching_run
from app.ai.services.matching_retrieval_service import MatchingArtifactNotFound


class TestCitationHistory(unittest.TestCase):
    execute = targets.TestVerificationTarget.execute
    document = targets.TestVerificationTarget.document
    attach = targets.TestVerificationTarget.attach
    freeze = targets.TestVerificationTarget.freeze

    def setUp(self):
        targets.TestVerificationTarget.setUp(self)

    def save(self):
        ctx = get_application_matching_context(self.db, application_id=self.app)
        pid = ctx.position.position_id
        req = PositionRequirements(position_id=pid, position_title="Example", requirements=[
            dict(requirement_id="R", category="DEGREE", priority="REQUIRED",
                 description="Degree", source_excerpt="Degree")])
        draft = AcademicMatchingDraft(
            application_id=self.app, profile_id=self.profile, position_id=pid, summary="Synthetic",
            matches=[dict(requirement_id="R", finding="SUPPORTED", explanation="Degree",
                          evidence=[dict(collection="degrees", record_id=self.degree)])])
        run = start_matching_run(self.db, user_id=self.owner, model_name="test-only")
        return complete_matching_run(self.db, run_id=run, user_id=self.owner,
                                     application_id=self.app, requirements=req,
                                     draft=draft, latency_ms=1, context=ctx)

    def test_draft_and_submission_keep_distinct_evidence(self):
        first = self.save()
        self.execute("UPDATE degrees SET title='Submitted' WHERE id=:d", d=self.degree)
        self.freeze()
        second = self.save()
        self.execute("UPDATE degrees SET title='Later' WHERE id=:d", d=self.degree)
        self.db.expunge_all()
        with patch("app.ai.services.matching_evidence_service.get_candidate_academic_context",
                   side_effect=AssertionError("Unexpected live lookup")):
            for aid, source, title in ((first, "DRAFT_AT_MATCH", "Οικονομικά"),
                                       (second, "SUBMISSION_SNAPSHOT", "Submitted")):
                data = get_matching_evidence_details(self.db, artifact_id=aid, owner_user_id=self.owner)
                self.assertEqual(data["evidence_source"], source)
                self.assertEqual(data["matches"][0]["evidence"][0]["title"], title)

    def test_other_candidate_cannot_read_archived_evidence(self):
        aid = self.save()
        with self.assertRaises(MatchingArtifactNotFound):
            get_matching_evidence_details(self.db, artifact_id=aid, owner_user_id=self.other)
