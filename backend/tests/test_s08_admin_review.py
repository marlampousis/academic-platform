from types import SimpleNamespace
import unittest

from s08_admin_review import packet
import test_s08_submission as fixture


class TestAdminReview(unittest.TestCase):
    def setUp(self):
        case = fixture.TestSubmission()
        case.setUp()
        self.hashes = case.hashes
        self.row = SimpleNamespace(id=1, position_id=2, profile_id=3, user_id=4, admin_id=5,
                                   email="thesis.c01@example.org", status="UNDER_REVIEW",
                                   submitted_at=True, evidence=case.payload, file_contents=case.files)
        self.events = [dict(previous_status="DRAFT", new_status="SUBMITTED", changed_by=4),
                       dict(previous_status="SUBMITTED", new_status="UNDER_REVIEW", changed_by=5)]

    def read(self):
        return packet(self.row, self.events, self.hashes)

    def test_review_and_decision(self):
        self.assertEqual(len(self.read()["documents"]), 5)
        self.assertEqual(sum(map(len, self.read()["records"].values())), 9)
        self.row.status = "ELIGIBLE"
        with self.assertRaises(ValueError):
            self.read()
        self.events.append(dict(previous_status="UNDER_REVIEW", new_status="ELIGIBLE", changed_by=5))
        self.assertEqual(len(self.read()["history"]), 3)

    def test_draft(self):
        self.row.status = "DRAFT"
        with self.assertRaises(ValueError):
            self.read()

    def test_different_candidate(self):
        self.row.email = "thesis.c04@example.org"
        with self.assertRaises(ValueError):
            self.read()

    def test_changed_bytes(self):
        self.row.file_contents[0] = b"changed"
        with self.assertRaises(ValueError):
            self.read()

    def test_wrong_actor(self):
        self.events[-1]["changed_by"] = 4
        with self.assertRaises(ValueError):
            self.read()
