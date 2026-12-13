
import unittest
from copy import deepcopy
from decimal import Decimal

from sqlalchemy import select

from app.ai.models import AIArtifact, AIReviewEvent

from app.ai.services.evaluation_assignment_lock_service import (
    lock_evaluation_assignment,
)

from app.ai.services.evaluation_draft_edit_service import (
    save_evaluation_criterion_edit,
)

from app.ai.services.evaluation_draft_edit_validation_service import (
    EvaluationDraftVersionConflict,
)

from app.ai.services.evaluation_draft_edit_eligibility_service import (
    EvaluationDraftEditLockedError,
)

from app.evaluation_reports.models import EvaluationReport

from app.evaluation_reports.service import (
    submit_evaluation_report,
)

from db_setup import (
    TestSessionLocal,
    verify_test_database,
)

from concurrency_helpers import run_contended_operations

from evaluation_concurrency_fixture import (
    evaluation_concurrency_fixture,
    make_edit_request,
)


class TestEvaluationConcurrency(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        verify_test_database()

    def lock_assignment(self, db, fixture):
        return lock_evaluation_assignment(
            db,
            assignment_id=fixture["assignment_id"],
        )

    def save_edit(
        self,
        db,
        fixture,
        label,
        expected_version=1,
    ):
        try:
            result = save_evaluation_criterion_edit(
                db,
                application_id=fixture["application_id"],
                artifact_id=fixture["evaluation_artifact_id"],
                reviewer_id=fixture["reviewer_id"],
                reviewer_role="REVIEWER",
                request=make_edit_request(
                    criterion_id=fixture["criterion_id"],
                    label=label,
                    expected_version=expected_version,
                ),
            )

            return {
                "outcome": "SUCCESS",
                "version": result.new_version,
                "event_id": result.event_id,
            }

        except EvaluationDraftVersionConflict:
            db.rollback()
            return {"outcome": "VERSION_CONFLICT"}

        except EvaluationDraftEditLockedError:
            db.rollback()
            return {"outcome": "REPORT_LOCKED"}

    def submit_report(self, db, fixture):

        report = db.get(
            EvaluationReport,
            fixture["report_id"],
        )

        self.assertIsNotNone(report)

        result = submit_evaluation_report(
            db,
            report,
        )

        return {
            "outcome": "SUBMITTED",
            "report_id": result.id,
            "status": result.status,
        }

    def snapshot(self, fixture):

        with TestSessionLocal() as db:

            artifact = db.get(
                AIArtifact,
                fixture["evaluation_artifact_id"],
            )

            report = db.get(
                EvaluationReport,
                fixture["report_id"],
            )

            events = db.execute(
                select(AIReviewEvent)
                .where(
                    AIReviewEvent.artifact_id
                    == artifact.id
                )
                .order_by(AIReviewEvent.id)
            ).scalars().all()

            return {
                "version": artifact.version,
                "artifact_status": artifact.status,
                "payload": deepcopy(
                    artifact.payload_json
                ),
                "report_status": report.status,
                "weighted_score": report.weighted_score,
                "events": [
                    {
                        "id": event.id,
                        "action": event.action,
                        "reviewer_id": event.reviewer_id,
                        "comment": event.comment,
                        "before": deepcopy(
                            event.before_json
                        ),
                        "after": deepcopy(
                            event.after_json
                        ),
                    }
                    for event in events
                ],
            }

    # -----------------------------------------------
    # TEST A: Two simultaneous human corrections.
    # -----------------------------------------------

    def test_concurrent_edits_only_one_succeeds(self):

        with evaluation_concurrency_fixture() as fixture:

            before = self.snapshot(fixture)

            first, second = run_contended_operations(
                acquire_first_lock=lambda db: (
                    self.lock_assignment(db, fixture)
                ),
                first_operation=lambda db: (
                    self.save_edit(db, fixture, "A")
                ),
                second_operation=lambda db: (
                    self.save_edit(db, fixture, "B")
                ),
            )

            after = self.snapshot(fixture)

            self.assertEqual(
                first["outcome"], "SUCCESS"
            )

            self.assertEqual(
                second["outcome"], "VERSION_CONFLICT"
            )

            self.assertEqual(after["version"], 2)

            self.assertEqual(
                after["artifact_status"],
                "IN_REVIEW",
            )

            self.assertEqual(
                len(after["events"]), 1
            )

            self.assertEqual(
                after["payload"], before["payload"]
            )

            event = after["events"][0]

            self.assertEqual(
                event["action"], "EDIT_CRITERION"
            )

            self.assertEqual(
                event["reviewer_id"],
                fixture["reviewer_id"],
            )

            self.assertEqual(
                event["after"]["previous_version"], 1
            )

            self.assertEqual(
                event["after"]["new_version"], 2
            )

            self.assertEqual(
                event["comment"],
                "S06 concurrency test A.",
            )

            self.assertEqual(
                event["id"], first["event_id"]
            )

            self.assertEqual(
                event["before"]["evidence_references"],
                event["after"]["criterion"][
                    "evidence_references"
                ],
            )

            self.assertEqual(
                after["report_status"], "DRAFT"
            )

            self.assertEqual(
                after["weighted_score"],
                before["weighted_score"],
            )

    # -----------------------------------------------
    # TEST B: Official submission wins first.
    # -----------------------------------------------

    def test_submission_wins_before_edit(self):

        with evaluation_concurrency_fixture() as fixture:

            before = self.snapshot(fixture)

            first, second = run_contended_operations(
                acquire_first_lock=lambda db: (
                    self.lock_assignment(db, fixture)
                ),
                first_operation=lambda db: (
                    self.submit_report(db, fixture)
                ),
                second_operation=lambda db: (
                    self.save_edit(db, fixture, "B")
                ),
            )

            after = self.snapshot(fixture)

            self.assertEqual(
                first["outcome"], "SUBMITTED"
            )

            self.assertEqual(
                second["outcome"], "REPORT_LOCKED"
            )

            self.assertEqual(
                after["report_status"], "SUBMITTED"
            )

            self.assertEqual(after["version"], 1)

            self.assertEqual(
                after["artifact_status"],
                "REVIEW_REQUIRED",
            )

            self.assertEqual(
                len(after["events"]), 0
            )

            self.assertEqual(
                after["payload"], before["payload"]
            )

            self.assertEqual(
                after["weighted_score"],
                Decimal("80.00"),
            )

    # -----------------------------------------------
    # TEST C: Human correction wins first.
    # -----------------------------------------------

    def test_edit_wins_before_submission(self):

        with evaluation_concurrency_fixture() as fixture:

            before = self.snapshot(fixture)

            first, second = run_contended_operations(
                acquire_first_lock=lambda db: (
                    self.lock_assignment(db, fixture)
                ),
                first_operation=lambda db: (
                    self.save_edit(db, fixture, "A")
                ),
                second_operation=lambda db: (
                    self.submit_report(db, fixture)
                ),
            )

            after = self.snapshot(fixture)

            self.assertEqual(
                first["outcome"], "SUCCESS"
            )

            self.assertEqual(
                second["outcome"], "SUBMITTED"
            )

            self.assertEqual(after["version"], 2)

            self.assertEqual(
                after["artifact_status"],
                "IN_REVIEW",
            )

            self.assertEqual(
                after["report_status"], "SUBMITTED"
            )

            self.assertEqual(
                len(after["events"]), 1
            )

            self.assertEqual(
                after["payload"], before["payload"]
            )

            self.assertEqual(
                after["weighted_score"],
                Decimal("80.00"),
            )

            # Further corrections must be rejected,
            # even with the correct current version.

            with TestSessionLocal() as db:

                rejected = self.save_edit(
                    db,
                    fixture,
                    "C",
                    expected_version=2,
                )

            self.assertEqual(
                rejected["outcome"], "REPORT_LOCKED"
            )

            final = self.snapshot(fixture)

            self.assertEqual(final, after)


if __name__ == "__main__":
    unittest.main()
