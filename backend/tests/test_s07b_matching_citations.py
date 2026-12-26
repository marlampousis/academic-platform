import unittest
from types import SimpleNamespace

from app.ai.schemas.candidate_context import CandidateAcademicContext
from app.ai.schemas.matching import AcademicMatchingDraft
from app.ai.services.matching_citations import capture_citations, validate_citations


class TestMatchingCitations(unittest.TestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(
            application_id=7, user_id=1, application_status="DRAFT",
            position=SimpleNamespace(position_id=9),
            candidate=CandidateAcademicContext(
                profile_id=3, user_id=1, specialization="private",
                publications=[dict(id=4, title="Paper"), dict(id=5, title="Uncited")],
            ),
        )
        self.draft = AcademicMatchingDraft(
            application_id=7, position_id=9, profile_id=3, summary="Example",
            matches=[dict(requirement_id="R", finding="SUPPORTED", explanation="Paper",
                          evidence=[dict(collection="publications", record_id=4)])],
        )

    def test_only_cited_rows_and_detached_title(self):
        data = capture_citations(self.ctx, self.draft, 1)
        self.ctx.candidate.publications[0].title = "Later"
        saved = validate_citations(data, self.draft, 1)
        self.assertEqual(saved.source, "DRAFT_AT_MATCH")
        self.assertEqual([p.title for p in saved.candidate.publications], ["Paper"])
        self.assertNotIn("specialization", data["candidate"])

    def test_submission_source(self):
        self.ctx.application_status = "ELIGIBLE"
        self.assertEqual(capture_citations(self.ctx, self.draft, 1)["source"], "SUBMISSION_SNAPSHOT")

    def test_reject_wrong_identity(self):
        data = capture_citations(self.ctx, self.draft, 1)
        with self.assertRaises(ValueError):
            validate_citations(data, self.draft, 2)
        with self.assertRaises(ValueError):
            validate_citations({**data, "application_id": 8}, self.draft, 1)

    def test_missing_and_duplicate_rows(self):
        data = capture_citations(self.ctx, self.draft, 1)
        data["candidate"]["publications"] *= 2
        with self.assertRaises(ValueError):
            validate_citations(data, self.draft, 1)
        self.ctx.candidate.publications.clear()
        with self.assertRaises(ValueError):
            capture_citations(self.ctx, self.draft, 1)
