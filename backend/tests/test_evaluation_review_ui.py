
import unittest

from demo.evaluation_review import (
    evaluation_base_url,
    validate_evaluation_responses,
)


def valid_payloads():
    original = {
        "artifact_id": 13,
        "run_id": 15,
        "application_id": 10,
        "source_matching_artifact_id": 12,
        "evaluation_draft": {
            "application_id": 10,
            "criterion_drafts": [
                {"criterion_id": 21}
            ],
        },
    }

    reviewed = {
        "artifact_id": 13,
        "run_id": 15,
        "application_id": 10,
        "source_matching_artifact_id": 12,
        "current_version": 2,
        "total_edits": 1,
        "evaluation_draft": {
            "application_id": 10,
            "criterion_drafts": [
                {"criterion_id": 21}
            ],
        },
    }

    history = {
        "artifact_id": 13,
        "current_version": 2,
        "total_edits": 1,
        "events": [
            {"event_id": 48}
        ],
    }

    return original, reviewed, history


class TestEvaluationReviewUI(unittest.TestCase):

    def validate(self, original, reviewed, history):
        validate_evaluation_responses(
            application_id=10,
            artifact_id=13,
            original=original,
            reviewed=reviewed,
            history=history,
        )

    def test_builds_correct_api_url(self):
        self.assertEqual(
            evaluation_base_url(10),
            "/ai/committee/applications/10/"
            "evaluation-drafts",
        )

    def test_accepts_consistent_responses(self):
        self.validate(*valid_payloads())

    def test_rejects_wrong_application(self):
        original, reviewed, history = valid_payloads()
        reviewed["application_id"] = 99

        with self.assertRaises(ValueError):
            self.validate(original, reviewed, history)

    def test_rejects_wrong_artifact(self):
        original, reviewed, history = valid_payloads()
        history["artifact_id"] = 99

        with self.assertRaises(ValueError):
            self.validate(original, reviewed, history)

    def test_rejects_mismatched_review_history(self):
        original, reviewed, history = valid_payloads()
        history["total_edits"] = 0

        with self.assertRaises(ValueError):
            self.validate(original, reviewed, history)

    def test_rejects_changed_criterion_identity(self):
        original, reviewed, history = valid_payloads()

        reviewed["evaluation_draft"][
            "criterion_drafts"
        ][0]["criterion_id"] = 999

        with self.assertRaises(ValueError):
            self.validate(original, reviewed, history)


if __name__ == "__main__":
    unittest.main()
