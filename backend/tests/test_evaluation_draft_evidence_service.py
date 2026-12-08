
import unittest
from types import SimpleNamespace

from app.ai.services.evaluation_draft_evidence_service import (
    EvaluationDraftEvidenceError,
    load_allowed_evidence_references,
)


def record(record_id):
    return SimpleNamespace(id=record_id)


def candidate_context():
    return SimpleNamespace(
        user_id=1,
        profile_id=2,
        degrees=[record(7)],
        publications=[record(12)],
        research_projects=[record(3)],
        teaching_experience=[record(5)],
    )


class TestEvaluationDraftEvidenceService(unittest.TestCase):

    def load(self, candidate, user_id=1, profile_id=2):
        return load_allowed_evidence_references(
            candidate,
            expected_user_id=user_id,
            expected_profile_id=profile_id,
        )

    def test_loads_all_evidence_collections(self):
        result = self.load(candidate_context())

        self.assertEqual(
            result,
            frozenset({
                ("degrees", 7),
                ("publications", 12),
                ("research_projects", 3),
                ("teaching_experience", 5),
            }),
        )

    def test_empty_evidence_is_allowed(self):
        candidate = candidate_context()
        candidate.degrees = []
        candidate.publications = []
        candidate.research_projects = []
        candidate.teaching_experience = []

        result = self.load(candidate)

        self.assertEqual(result, frozenset())

    def test_rejects_wrong_candidate_user(self):
        with self.assertRaises(
            EvaluationDraftEvidenceError
        ):
            self.load(candidate_context(), user_id=999)

    def test_rejects_wrong_profile(self):
        with self.assertRaises(
            EvaluationDraftEvidenceError
        ):
            self.load(candidate_context(), profile_id=999)

    def test_rejects_duplicate_evidence(self):
        candidate = candidate_context()
        candidate.degrees.append(record(7))

        with self.assertRaises(
            EvaluationDraftEvidenceError
        ):
            self.load(candidate)

    def test_rejects_invalid_record_id(self):
        candidate = candidate_context()
        candidate.publications = [record(0)]

        with self.assertRaises(
            EvaluationDraftEvidenceError
        ):
            self.load(candidate)

    def test_rejects_invalid_expected_identity(self):
        with self.assertRaises(
            EvaluationDraftEvidenceError
        ):
            self.load(candidate_context(), user_id=0)


if __name__ == "__main__":
    unittest.main()
