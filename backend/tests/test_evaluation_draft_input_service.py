
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app.ai.services.evaluation_draft_input_service import (
    EvaluationDraftInputError,
    build_evaluation_draft_input,
)


def make_record(record_id, title):
    record = Mock()
    record.id = record_id
    record.model_dump.return_value = {
        "id": record_id,
        "title": title,
    }
    return record


def make_context():
    candidate = SimpleNamespace(
        user_id=1,
        profile_id=2,
        degrees=[make_record(7, "PhD in Computer Science")],
        publications=[make_record(12, "Research Paper")],
        research_projects=[make_record(3, "AI Research")],
        teaching_experience=[make_record(5, "Machine Learning")],
    )

    validation = SimpleNamespace(
        application_id=10,
        committee_id=7,
        committee_assignment_id=6,
        active_criteria={
            101: ("RESEARCH", "Research Experience"),
            102: ("TEACHING", "Teaching Experience"),
        },
        allowed_evidence=frozenset({
            ("degrees", 7),
            ("publications", 12),
            ("research_projects", 3),
            ("teaching_experience", 5),
        }),
    )

    matching = Mock()
    matching.application_id = 10
    matching.profile_id = 2
    matching.model_dump.return_value = {
        "application_id": 10,
        "profile_id": 2,
        "matches": [],
    }

    requirements = Mock()
    requirements.model_dump.return_value = {
        "requirements": [],
    }

    return SimpleNamespace(
        authorized=SimpleNamespace(
            validation=validation,
            application=SimpleNamespace(
                candidate=candidate,
            ),
        ),
        matching_report=SimpleNamespace(
            artifact_id=12,
            matching_draft=matching,
            requirements=requirements,
        ),
        review_history=(
            {
                "artifact_id": 12,
                "action": "AGREE",
                "review_scope": "FULL_REPORT",
                "requirement_id": None,
                "comment": "Reviewed overall findings.",
            },
            {
                "artifact_id": 12,
                "action": "DISAGREE",
                "review_scope": "REQUIREMENT",
                "requirement_id": "REQ-002",
                "comment": "Research evidence needs verification.",
            },
        ),
    )


class TestEvaluationDraftInputService(unittest.TestCase):

    def test_builds_structured_input(self):
        result = build_evaluation_draft_input(
            make_context()
        )

        self.assertEqual(result["application_id"], 10)
        self.assertEqual(result["committee_id"], 7)
        self.assertEqual(
            result["committee_assignment_id"], 6
        )
        self.assertEqual(
            len(result["evaluation_criteria"]), 2
        )
        self.assertTrue(result["requires_human_review"])

    def test_includes_allowed_academic_records(self):
        result = build_evaluation_draft_input(
            make_context()
        )

        records = result["candidate_academic_records"]

        self.assertEqual(records["degrees"][0]["id"], 7)
        self.assertEqual(
            records["research_projects"][0]["id"], 3
        )

    def test_preserves_human_disagreement(self):
        result = build_evaluation_draft_input(
            make_context()
        )

        feedback = result["human_review_feedback"]

        self.assertEqual(len(feedback), 2)
        self.assertEqual(feedback[1]["action"], "DISAGREE")
        self.assertEqual(
            feedback[1]["requirement_id"], "REQ-002"
        )

    def test_rejects_foreign_review_event(self):
        context = make_context()
        context.review_history = (
            {
                "artifact_id": 999,
                "action": "AGREE",
                "review_scope": "FULL_REPORT",
            },
        )

        with self.assertRaises(
            EvaluationDraftInputError
        ):
            build_evaluation_draft_input(context)

    def test_rejects_unauthorized_academic_record(self):
        context = make_context()
        context.authorized.validation.allowed_evidence = (
            frozenset({
                ("degrees", 7),
                ("research_projects", 3),
                ("teaching_experience", 5),
            })
        )

        with self.assertRaises(
            EvaluationDraftInputError
        ):
            build_evaluation_draft_input(context)

    def test_rejects_wrong_application(self):
        context = make_context()
        context.matching_report.matching_draft.application_id = 99

        with self.assertRaises(
            EvaluationDraftInputError
        ):
            build_evaluation_draft_input(context)

    def test_rejects_wrong_profile(self):
        context = make_context()
        context.matching_report.matching_draft.profile_id = 999

        with self.assertRaises(
            EvaluationDraftInputError
        ):
            build_evaluation_draft_input(context)


if __name__ == "__main__":
    unittest.main()
