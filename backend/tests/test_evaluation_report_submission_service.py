
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.evaluation_reports.service import (
    submit_evaluation_report,
)

from app.evaluation_reports.service import (
    EvaluationReportSubmissionConflict,
)

SERVICE = "app.evaluation_reports.service"


class TestEvaluationReportSubmissionService(
    unittest.TestCase
):

    def setUp(self):
        self.db = MagicMock()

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
            submitted_at=None,
        )

    def test_submission_recalculates_weighted_score(self):
        with (
            patch(
                f"{SERVICE}.lock_evaluation_assignment",
                return_value=self.assignment,
            ) as mock_lock,
            patch(
                f"{SERVICE}.reviewer_scoring_is_complete",
                return_value=True,
            ) as mock_complete,
            patch(
                f"{SERVICE}.calculate_reviewer_weighted_score",
                return_value=Decimal("85.00"),
            ) as mock_calculate,
            patch(
                f"{SERVICE}.get_evaluation_report_by_id",
                return_value=self.report,
            ),
        ):
            result = submit_evaluation_report(
                db=self.db,
                report=self.report,
            )

        mock_lock.assert_called_once_with(
            self.db,
            assignment_id=25,
        )

        mock_complete.assert_called_once_with(
            db=self.db,
            committee_id=10,
            committee_application_id=25,
            reviewer_id=1,
        )

        mock_calculate.assert_called_once_with(
            db=self.db,
            committee_application_id=25,
            reviewer_id=1,
        )

        self.assertEqual(
            result.weighted_score,
            Decimal("85.00"),
        )

        self.assertEqual(
            result.status,
            "SUBMITTED",
        )

        self.assertIsNotNone(result.submitted_at)

        self.db.commit.assert_called_once()
        self.db.rollback.assert_not_called()

    
    def test_submitted_report_cannot_be_submitted_again(self):
        self.report.status = "SUBMITTED"

        with (
            patch(
                f"{SERVICE}.lock_evaluation_assignment",
                return_value=self.assignment,
            ),
            self.assertRaises(
                EvaluationReportSubmissionConflict
            ),
        ):
            submit_evaluation_report(
                db=self.db,
                report=self.report,
            )

        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_completed_assignment_blocks_submission(self):
        self.assignment.status = "COMPLETED"

        with (
            patch(
                f"{SERVICE}.lock_evaluation_assignment",
                return_value=self.assignment,
            ),
            self.assertRaises(
                EvaluationReportSubmissionConflict
            ),
        ):
            submit_evaluation_report(
                db=self.db,
                report=self.report,
            )

        self.assertEqual(self.report.status, "DRAFT")
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

    def test_score_calculation_failure_rolls_back(self):
        with (
            patch(
                f"{SERVICE}.lock_evaluation_assignment",
                return_value=self.assignment,
            ),
            patch(
                f"{SERVICE}.reviewer_scoring_is_complete",
                return_value=True,
            ),
            patch(
                f"{SERVICE}.calculate_reviewer_weighted_score",
                side_effect=RuntimeError(
                    "Simulated scoring failure"
                ),
            ),
            self.assertRaises(RuntimeError),
        ):
            submit_evaluation_report(
                db=self.db,
                report=self.report,
            )

        self.assertEqual(self.report.status, "DRAFT")
        self.db.commit.assert_not_called()
        self.db.rollback.assert_called_once()

if __name__ == "__main__":
    unittest.main()
