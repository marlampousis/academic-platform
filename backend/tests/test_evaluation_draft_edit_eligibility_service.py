
import unittest
from unittest.mock import Mock

from app.ai.services.evaluation_draft_edit_eligibility_service import (
    EvaluationDraftEditLockedError,
    ensure_evaluation_draft_edit_allowed,
)


class TestEvaluationDraftEditEligibility(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        self.query = self.db.query.return_value
        self.query.filter.return_value = self.query
        self.query.first.return_value = None

    def check(self, reviewer_id=3, assignment_id=6):
        return ensure_evaluation_draft_edit_allowed(
            self.db,
            committee_assignment_id=assignment_id,
            reviewer_id=reviewer_id,
        )

    def test_allows_reviewer_without_submitted_report(self):
        self.check()
        self.query.first.assert_called_once()

    def test_rejects_submitted_report(self):
        self.query.first.return_value = (6,)

        with self.assertRaises(
            EvaluationDraftEditLockedError
        ):
            self.check()

    def test_rejects_invalid_assignment(self):
        with self.assertRaises(ValueError):
            self.check(assignment_id=0)

        self.db.query.assert_not_called()

    def test_does_not_modify_database(self):
        self.check()

        self.db.add.assert_not_called()
        self.db.commit.assert_not_called()
        self.db.delete.assert_not_called()
        self.db.flush.assert_not_called()


if __name__ == "__main__":
    unittest.main()
