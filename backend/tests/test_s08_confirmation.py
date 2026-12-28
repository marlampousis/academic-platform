import unittest

from pydantic import ValidationError

from app.ai.schemas.approval import ExtractionApprovalRequest


class TestConfirmation(unittest.TestCase):
    def test_explicit_booleans(self):
        for value in (True, False):
            request = ExtractionApprovalRequest(expected_version=2, confirm=value)
            self.assertIs(request.confirm, value)

    def test_no_coerced_confirmation(self):
        for value in ("yes", "true", "1", 1, 0, "false", None):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                ExtractionApprovalRequest(expected_version=2, confirm=value)

    def test_confirmation_required(self):
        with self.assertRaises(ValidationError):
            ExtractionApprovalRequest(expected_version=2)
