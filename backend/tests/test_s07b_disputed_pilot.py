"""Offline checks for a synthetic conflict. Never construct a live provider."""
import unittest
from unittest.mock import Mock

from s07b_disputed_pilot import (
    AcademicEvaluationDraftService, OfflineExample, check_disputed_case, synthetic_context,
)


class TestDisputedPilot(unittest.TestCase):
    def generate(self, **changes):
        provider = Mock()
        response = OfflineExample().invoke("CONFLICTING")
        response["criterion_drafts"][0].update(changes)
        provider.invoke.return_value = response
        draft = AcademicEvaluationDraftService(provider).generate(context=synthetic_context())
        return draft, provider.invoke.call_args.args[0]

    def test_conflict_prompt_and_advisory_output(self):
        draft, prompt = self.generate()
        self.assertIn("Reviewer disagreement is not a candidate weakness", prompt)
        self.assertIn('"status": "CONFLICTING"', prompt)
        self.assertNotIn("PRIVATE_TEST_MARKER", prompt)
        check_disputed_case(draft)

    def test_dispute_alone_is_not_a_weakness(self):
        draft, _ = self.generate(weaknesses=["Reviewers disagree about the document."])
        with self.assertRaisesRegex(ValueError, "weakness"):
            check_disputed_case(draft)

    def test_missing_uncertainty(self):
        draft, _ = self.generate(uncertainty=" ")
        with self.assertRaisesRegex(ValueError, "uncertainty"):
            check_disputed_case(draft)

    def test_missing_project_reference(self):
        draft, _ = self.generate(evidence_references=[])
        with self.assertRaisesRegex(ValueError, "project 31"):
            check_disputed_case(draft)
