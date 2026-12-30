"""Offline checks for the exact reviewer query and snapshot projection."""
import sqlite3
import unittest

import test_s08_submission as fixture
from s08_reviewer import ACCESS, reviewer_packet


class ReviewerEvidence(unittest.TestCase):
    def setUp(self):
        db = self.db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            ATTACH DATABASE ':memory:' AS public;
            CREATE TABLE public.committee_applications AS
                SELECT 7 id, 8 committee_id, 1 application_id, 'IN_EVALUATION' status;
            CREATE TABLE public.evaluation_committees AS
                SELECT 8 id, 2 position_id, 'ACTIVE' status;
            CREATE TABLE public.committee_members AS
                SELECT 8 committee_id, 6 user_id, 1 is_active, 'CHAIR' role_in_committee;
            CREATE TABLE public.users AS
                SELECT 6 id, 1 is_active, 9 role_id, 'thesis.r01@example.org' email
                UNION ALL SELECT 4,1,10,'thesis.c01@example.org'
                UNION ALL SELECT 5,1,11,'thesis.admin@example.org';
            CREATE TABLE public.roles AS SELECT 9 id, 'REVIEWER' code;
            CREATE TABLE public.applications AS
                SELECT 1 id, 3 profile_id, 2 position_id, 4 user_id, 'ELIGIBLE' status, 1 submitted_at;
            CREATE TABLE public.academic_positions AS SELECT 2 id, 'Brief' description;
        """)

    def read(self, uid=6, cid=8, sid=7):
        return self.db.execute(ACCESS, dict(uid=uid, cid=cid, sid=sid)).fetchone()

    def test_scope(self):
        self.assertIsNotNone(self.read())
        for uid in (4, 5, 99):
            self.assertIsNone(self.read(uid=uid))
        self.assertIsNone(self.read(cid=9))
        self.assertIsNone(self.read(sid=9))

    def test_restrictions(self):
        for change in ("committee_members SET is_active=0", "users SET is_active=0",
                       "committee_applications SET status='ASSIGNED'",
                       "applications SET status='REJECTED'", "applications SET position_id=10",
                       "evaluation_committees SET status='DRAFT'"):
            with self.subTest(change=change):
                self.db.execute("UPDATE public." + change)
                self.assertIsNone(self.read())
                self.db.rollback()

    def test_evidence_without_admin_history(self):
        case = fixture.TestSubmission()
        case.setUp()
        snapshot = dict(evidence=case.payload, file_contents=case.files)
        events = [dict(previous_status=a, new_status=b, changed_by=user)
                  for a,b,user in [('DRAFT','SUBMITTED',4), ('SUBMITTED','UNDER_REVIEW',5),
                                   ('UNDER_REVIEW','ELIGIBLE',5)]]
        for role in ("CHAIR", "MEMBER", "SECRETARY"):
            self.db.execute("UPDATE public.committee_members SET role_in_committee=?", (role,))
            data = reviewer_packet(self.read(), snapshot, events, case.hashes)
            self.assertNotIn("history", data)
            self.assertEqual(role, data["role"])
            self.assertEqual(5, len(data["documents"]))
            self.assertEqual(9, sum(map(len, data["records"].values())))
        case.files[0] = b"changed"
        with self.assertRaises(ValueError):
            reviewer_packet(self.read(), snapshot, events, case.hashes)
