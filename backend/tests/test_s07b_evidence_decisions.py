import unittest

from pydantic import ValidationError

from app.documents.verification import EvidenceDecision


class TestEvidenceDecisions(unittest.TestCase):
    def test_verified(self):
        self.assertIsNone(EvidenceDecision(status="VERIFIED").rejection_reason)
        with self.assertRaises(ValidationError):
            EvidenceDecision(status="VERIFIED", rejection_reason="Mismatch")

    def test_rejection_reason(self):
        reason = "Το έγγραφο αφορά διαφορετικό τίτλο σπουδών."
        decision = EvidenceDecision(status="REJECTED", rejection_reason="  " + reason + "  ")
        self.assertEqual(decision.rejection_reason, reason)
        for value in (None, "", " \n ", "a\x00b", "x" * 2001):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                EvidenceDecision(status="REJECTED", rejection_reason=value)

    def test_no_reset_or_invalid_status(self):
        for status in ("PENDING", "UPLOADED", "verified", None):
            with self.subTest(status=status), self.assertRaises(ValidationError):
                EvidenceDecision(status=status)

    def test_identity_and_context_are_server_controlled(self):
        for key in ("reviewer_id", "verified_at", "assignment_id", "document_id",
                    "snapshot_id", "application_id", "role_in_committee"):
            with self.subTest(key=key), self.assertRaises(ValidationError):
                EvidenceDecision(status="VERIFIED", **{key: 1})
