
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app.evaluation_reports.router import (
    submit_my_evaluation_report,
)


ROUTER = "app.evaluation_reports.router"


class TestReportSubmissionConsistency(unittest.TestCase):

    def setUp(self):
        self.db = MagicMock()
        self.reviewer = SimpleNamespace(id=1)

        self.assignment = SimpleNamespace(
            id=25,
            committee_id=10,
            status="IN_EVALUATION",
        )

        self.report = SimpleNamespace(
            id=50,
            committee_application_id=25,
            reviewer_id=1,
            status="DRAFT",
            weighted_score=Decimal("60.00"),
        )

        self.patchers = [
            patch(
                f"{ROUTER}.validate_report_reviewer"
            ),
            patch(
                f"{ROUTER}.get_evaluation_committee_by_id",
                return_value=SimpleNamespace(
                    id=10,
                    status="ACTIVE",
                ),
            ),
            patch(
                f"{ROUTER}.get_committee_application_by_id",
                return_value=self.assignment,
            ),
            patch(
                f"{ROUTER}.get_evaluation_report_by_id",
                return_value=self.report,
            ),
            patch(
                f"{ROUTER}.reviewer_scoring_is_complete",
                return_value=True,
            ),
            patch(
                f"{ROUTER}.submit_evaluation_report",
                return_value=self.report,
            ),
        ]

        self.mocks = [
            patcher.start()
            for patcher in self.patchers
        ]

        for patcher in self.patchers:
            self.addCleanup(patcher.stop)

        self.mock_scoring_complete = self.mocks[4]
        self.mock_submit = self.mocks[5]

    def submit(self):
        return submit_my_evaluation_report(
            committee_id=10,
            assignment_id=25,
            report_id=50,
            db=self.db,
            current_reviewer=self.reviewer,
        )

    def test_router_delegates_submission_to_service(self):
        result = self.submit()

        self.assertIs(result, self.report)

        self.mock_scoring_complete.assert_called_once_with(
            db=self.db,
            committee_id=10,
            committee_application_id=25,
            reviewer_id=1,
        )

        self.mock_submit.assert_called_once_with(
            db=self.db,
            report=self.report,
        )

        # The router no longer recalculates the score.
        # The submission service owns that responsibility.
        self.assertEqual(
            self.report.weighted_score,
            Decimal("60.00"),
        )

    def test_incomplete_scores_block_submission(self):
        self.mock_scoring_complete.return_value = False

        with self.assertRaises(
            HTTPException
        ) as context:
            self.submit()

        self.assertEqual(
            context.exception.status_code,
            409,
        )

        self.assertEqual(
            self.report.weighted_score,
            Decimal("60.00"),
        )

        self.mock_submit.assert_not_called()

    def test_invalid_assignment_status_blocks_submission(self):
        self.assignment.status = "COMPLETED"

        with self.assertRaises(
            HTTPException
        ) as context:
            self.submit()

        self.assertEqual(
            context.exception.status_code,
            409,
        )

        self.mock_scoring_complete.assert_not_called()
        self.mock_submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
