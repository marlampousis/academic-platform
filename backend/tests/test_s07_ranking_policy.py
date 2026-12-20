import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from app.evaluation_results import service


class TestRankingPolicy(unittest.TestCase):
    def setUp(self):
        self.db = MagicMock()
        self.assignment = SimpleNamespace(id=12, committee_id=5, status="IN_EVALUATION")
        self.db.get.return_value = self.assignment
        self.members = [
            SimpleNamespace(user_id=i, role_in_committee=role, is_active=i != 4)
            for i, role in enumerate(("CHAIR", "MEMBER", "SECRETARY", "MEMBER"), 1)
        ]
        self.reports = [
            SimpleNamespace(reviewer_id=i, status="SUBMITTED", weighted_score=score)
            for i, score in enumerate((90, 80, 70, 0, 10), 1)
        ]
        for name, rows in (("get_committee_members", self.members),
                           ("get_reports_for_assignment", self.reports)):
            mock = patch.object(service, name, return_value=rows)
            mock.start()
            self.addCleanup(mock.stop)

    def test_inactive_and_former_reviewers_excluded_from_generation(self):
        self.db.query.return_value.filter.return_value.all.return_value = [self.assignment]
        # Exercise real scoring with a lightweight result. ORM persistence is
        # covered by tests/integration/test_s07_ranking.py.
        with (
            patch.object(service, "get_evaluation_result_by_assignment", return_value=None),
            patch.object(service, "EvaluationResult", SimpleNamespace),
        ):
            ranked = service.generate_committee_ranking(self.db, 5)
        self.assertEqual(ranked[0][1].final_score, Decimal("80.00"))
        self.db.commit.assert_called_once()

    def test_each_active_role_required(self):
        for report in self.reports[:3]:
            with self.subTest(reviewer=report.reviewer_id):
                report.status = "DRAFT"
                with self.assertRaises(HTTPException) as error:
                    service.calculate_application_final_score(self.db, 12)
                self.assertEqual(error.exception.status_code, 409)
                report.status = "SUBMITTED"

    def test_duplicate_active_report_blocks_ranking(self):
        self.reports.append(self.reports[0])
        with self.assertRaises(HTTPException) as error:
            service.calculate_application_final_score(self.db, 12)
        self.assertEqual(error.exception.status_code, 409)

    def test_cancelled_assignment_has_no_score(self):
        self.assignment.status = "CANCELLED"
        self.assertIsNone(service.calculate_application_final_score(self.db, 12))
        self.db.commit.assert_not_called()
