
import unittest
from types import SimpleNamespace

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)

from app.ai.services.evaluation_draft_version_service import (
    EDIT_ACTION,
    EDIT_SOURCE,
    EvaluationDraftHistoryError,
    reconstruct_reviewed_evaluation_draft,
)


def make_draft():
    return AcademicEvaluationDraft.model_validate({
        "application_id": 10,
        "committee_id": 7,
        "committee_assignment_id": 6,
        "criterion_drafts": [
            {
                "criterion_id": 21,
                "criterion_code": "INTERVIEW",
                "criterion_name": "Interview",
                "assessment": "No interview records submitted.",
                "strengths": [],
                "weaknesses": [
                    "No interview records have been conducted."
                ],
                "missing_information": [
                    "Interview documentation."
                ],
                "evidence_references": [],
                "uncertainty": "Interview result unknown.",
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })


def make_event(
    original,
    *,
    previous_version=1,
    new_version=2,
    criterion_id=21,
):
    before = original.criterion_drafts[
        0
    ].model_dump(mode="json")

    after = dict(before)
    after["assessment"] = (
        "Interview evidence is unavailable "
        "in the provided records."
    )
    after["weaknesses"] = []

    return SimpleNamespace(
        action=EDIT_ACTION,
        before_json=before,
        after_json={
            "source": EDIT_SOURCE,
            "schema_version": 1,
            "criterion_id": criterion_id,
            "previous_version": previous_version,
            "new_version": new_version,
            "criterion": after,
        },
    )


class TestEvaluationDraftVersionService(unittest.TestCase):

    def replay(
        self,
        *,
        draft=None,
        events=None,
        version=2,
    ):
        original = draft or make_draft()

        if events is None:
            events = [make_event(original)]

        return reconstruct_reviewed_evaluation_draft(
            original_draft=original,
            events=events,
            artifact_version=version,
        )

    def test_reconstructs_human_correction(self):
        result = self.replay()

        self.assertEqual(result.current_version, 2)
        self.assertEqual(result.total_edits, 1)
        self.assertEqual(
            result.draft.criterion_drafts[0].weaknesses,
            [],
        )

    def test_original_ai_draft_is_unchanged(self):
        draft = make_draft()
        original_snapshot = draft.model_dump(mode="json")

        self.replay(draft=draft)

        self.assertEqual(
            draft.model_dump(mode="json"),
            original_snapshot,
        )

    def test_original_version_without_edits(self):
        result = self.replay(
            events=[],
            version=1,
        )

        self.assertEqual(result.current_version, 1)
        self.assertEqual(result.total_edits, 0)

    def test_rejects_stale_event_version(self):
        draft = make_draft()
        event = make_event(
            draft,
            previous_version=2,
            new_version=3,
        )

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.replay(
                draft=draft,
                events=[event],
                version=3,
            )

    def test_rejects_modified_evidence(self):
        draft = make_draft()
        event = make_event(draft)

        event.after_json["criterion"][
            "evidence_references"
        ] = [{
            "collection": "degrees",
            "record_id": 999,
        }]

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.replay(
                draft=draft,
                events=[event],
            )

    def test_rejects_incorrect_before_snapshot(self):
        draft = make_draft()
        event = make_event(draft)

        event.before_json["assessment"] = (
            "Unrelated previous assessment"
        )

        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.replay(
                draft=draft,
                events=[event],
            )

    def test_rejects_version_history_mismatch(self):
        with self.assertRaises(
            EvaluationDraftHistoryError
        ):
            self.replay(version=5)

    def test_ignores_unrelated_s05_feedback(self):
        draft = make_draft()

        unrelated = SimpleNamespace(
            action="AGREE",
            before_json=None,
            after_json={
                "source": "COMMITTEE_REVIEW",
                "schema_version": 1,
            },
        )

        edit = make_event(draft)

        result = self.replay(
            draft=draft,
            events=[unrelated, edit],
        )

        self.assertEqual(result.total_edits, 1)
        self.assertEqual(result.current_version, 2)


if __name__ == "__main__":
    unittest.main()
