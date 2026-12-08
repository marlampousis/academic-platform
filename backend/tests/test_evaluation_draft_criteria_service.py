
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.ai.services.evaluation_draft_criteria_service import (
    EvaluationDraftCriteriaError,
    load_active_evaluation_criteria,
)


MODULE = (
    "app.ai.services."
    "evaluation_draft_criteria_service"
)


def criterion(
    criterion_id,
    committee_id=7,
    active=True,
    code="RESEARCH",
    name="Research Experience",
):
    return SimpleNamespace(
        id=criterion_id,
        committee_id=committee_id,
        is_active=active,
        code=code,
        name=name,
    )


class TestEvaluationDraftCriteriaService(unittest.TestCase):

    def setUp(self):
        self.db = Mock()

    def load(self, records, committee_id=7):
        with patch(
            MODULE + ".get_evaluation_criteria",
            return_value=records,
        ) as service:
            result = load_active_evaluation_criteria(
                self.db,
                committee_id=committee_id,
            )

            service.assert_called_once_with(
                self.db,
                committee_id=committee_id,
            )

            return result

    def test_loads_active_criteria(self):
        result = self.load([
            criterion(101),
            criterion(
                102,
                code="TEACHING",
                name="Teaching Experience",
            ),
        ])

        self.assertEqual(
            result,
            {
                101: ("RESEARCH", "Research Experience"),
                102: ("TEACHING", "Teaching Experience"),
            },
        )

    def test_ignores_inactive_criteria(self):
        result = self.load([
            criterion(101),
            criterion(102, active=False),
        ])

        self.assertEqual(len(result), 1)
        self.assertIn(101, result)

    def test_rejects_empty_criteria(self):
        with self.assertRaises(
            EvaluationDraftCriteriaError
        ):
            self.load([])

    def test_rejects_foreign_committee_criterion(self):
        with self.assertRaises(
            EvaluationDraftCriteriaError
        ):
            self.load([
                criterion(101, committee_id=999),
            ])

    def test_rejects_duplicate_criterion_id(self):
        with self.assertRaises(
            EvaluationDraftCriteriaError
        ):
            self.load([
                criterion(101),
                criterion(101),
            ])

    def test_rejects_missing_criterion_name(self):
        with self.assertRaises(
            EvaluationDraftCriteriaError
        ):
            self.load([
                criterion(101, name=" "),
            ])

    def test_rejects_invalid_committee_id(self):
        with patch(
            MODULE + ".get_evaluation_criteria"
        ) as service:
            with self.assertRaises(
                EvaluationDraftCriteriaError
            ):
                load_active_evaluation_criteria(
                    self.db,
                    committee_id=0,
                )

            service.assert_not_called()


if __name__ == "__main__":
    unittest.main()
