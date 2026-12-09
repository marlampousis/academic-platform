
import unittest

from demo.evaluation_edit_form import (
    build_evaluation_edit_payload,
    parse_editable_list,
)


class TestEvaluationEditForm(unittest.TestCase):

    def make_payload(self, **overrides):
        data = {
            "criterion_id": 21,
            "expected_version": 2,
            "assessment": "Insufficient interview evidence.",
            "strengths": "",
            "weaknesses": "",
            "missing_information": (
                "Interview records\nCommittee notes"
            ),
            "uncertainty": "Interview status unknown.",
            "reason": "Correct unsupported inference.",
        }
        data.update(overrides)
        return build_evaluation_edit_payload(**data)

    def test_builds_valid_payload(self):
        result = self.make_payload()

        self.assertEqual(result["criterion_id"], 21)
        self.assertEqual(result["expected_version"], 2)
        self.assertEqual(result["weaknesses"], [])
        self.assertEqual(
            result["missing_information"],
            ["Interview records", "Committee notes"],
        )

    def test_parses_multiline_lists(self):
        self.assertEqual(
            parse_editable_list("A\n\n B \n"),
            ["A", "B"],
        )

    def test_rejects_missing_reason(self):
        with self.assertRaises(ValueError):
            self.make_payload(reason=" ")

    def test_rejects_empty_assessment(self):
        with self.assertRaises(ValueError):
            self.make_payload(assessment="")

    def test_rejects_invalid_version(self):
        with self.assertRaises(ValueError):
            self.make_payload(expected_version=0)

    def test_rejects_invalid_criterion(self):
        with self.assertRaises(ValueError):
            self.make_payload(criterion_id=-1)


if __name__ == "__main__":
    unittest.main()
