
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app.committee_applications.models import (
    CommitteeApplication,
)
from app.ai.services.evaluation_assignment_lock_service import (
    EvaluationAssignmentLockError,
    lock_evaluation_assignment,
)


class TestEvaluationAssignmentLock(unittest.TestCase):

    def setUp(self):
        self.db = Mock()
        self.assignment = SimpleNamespace(
            id=6,
            application_id=10,
            committee_id=7,
            status="IN_EVALUATION",
        )

        self.query = Mock()
        self.query.filter.return_value = self.query
        self.query.with_for_update.return_value = self.query
        self.query.one_or_none.return_value = self.assignment

        self.db.query.return_value = self.query

    def test_locks_existing_assignment(self):
        result = lock_evaluation_assignment(
            self.db,
            assignment_id=6,
        )

        self.assertIs(result, self.assignment)

        self.db.query.assert_called_once_with(
            CommitteeApplication
        )
        self.query.with_for_update.assert_called_once()
        self.query.one_or_none.assert_called_once()

    def test_rejects_missing_assignment(self):
        self.query.one_or_none.return_value = None

        with self.assertRaises(
            EvaluationAssignmentLockError
        ):
            lock_evaluation_assignment(
                self.db,
                assignment_id=999,
            )

    def test_rejects_invalid_id(self):
        with self.assertRaises(
            EvaluationAssignmentLockError
        ):
            lock_evaluation_assignment(
                self.db,
                assignment_id=0,
            )

        self.db.query.assert_not_called()

    def test_does_not_commit_transaction(self):
        lock_evaluation_assignment(
            self.db,
            assignment_id=6,
        )

        self.db.commit.assert_not_called()
        self.db.rollback.assert_not_called()
        self.db.add.assert_not_called()


if __name__ == "__main__":
    unittest.main()
