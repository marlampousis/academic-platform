import unittest
from types import SimpleNamespace

from app.ai.services.evidence_summary import summarize_link
from app.ai.services.submitted_candidate import submitted_candidate, SubmittedEvidenceUnavailable


class TestMatchingInputs(unittest.TestCase):
    def setUp(self):
        self.app = SimpleNamespace(id=1, user_id=2, profile_id=3, position_id=4)
        self.data = dict(schema_version=1, application_id=1, position_id=4,
                         profile={"id": 3, "biography": "private text"},
                         degrees=[], publications=[dict(id=8, title="Paper", authors=["Name A", "Name B"],
                                                        document_ids=[99])],
                         research_projects=[], teaching_experience=[])

    def test_redacted_projection(self):
        candidate = submitted_candidate(self.app, self.data)
        self.assertEqual(candidate.publications[0].author_count, 2)
        for token in ("Name A", "Name B", "private text", "document_ids"):
            self.assertNotIn(token, candidate.model_dump_json())

    def test_wrong_version_application_or_position(self):
        for key in ("schema_version", "application_id", "position_id"):
            with self.assertRaises(SubmittedEvidenceUnavailable):
                submitted_candidate(self.app, {**self.data, key: 42})

    def test_repeated_record(self):
        self.data["publications"] *= 2
        with self.assertRaises(SubmittedEvidenceUnavailable):
            submitted_candidate(self.app, self.data)

    def test_declared_pending_and_partial(self):
        self.assertEqual(summarize_link(None, []), "DECLARED")
        self.assertEqual(summarize_link(9, []), "PENDING")
        self.assertEqual(summarize_link(9, [None]), "PENDING")
        self.assertEqual(summarize_link(9, [None, "REJECTED"]), "PARTIALLY_REVIEWED")

    def test_disagreement_precedes_incomplete_reviews(self):
        self.assertEqual(summarize_link(9, ["VERIFIED", "REJECTED", None]), "CONFLICTING")

    def test_consistent_reviews(self):
        for status in ("VERIFIED", "REJECTED"):
            self.assertEqual(summarize_link(9, [status, status]), status)
