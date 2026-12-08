
import unittest

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)
from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
)
from app.ai.services.evaluation_draft_edit_validation_service import (
    EvaluationDraftEditError,
    EvaluationDraftVersionConflict,
    prepare_evaluation_criterion_edit,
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
                "assessment": (
                    "No interview evidence is available."
                ),
                "strengths": [],
                "weaknesses": [
                    "No interview records have been conducted."
                ],
                "missing_information": [
                    "Interview documentation is unavailable."
                ],
                "evidence_references": [],
                "uncertainty": (
                    "Interview performance is unknown."
                ),
            }
        ],
        "overall_summary": "Human review required.",
        "requires_human_review": True,
    })


def make_request(**changes):
    data = {
        "criterion_id": 21,
        "expected_version": 1,
        "assessment": (
            "The available records do not contain "
            "interview evidence."
        ),
        "strengths": [],
        "weaknesses": [],
        "missing_information": [
            "Interview assessment documentation."
        ],
        "uncertainty": (
            "Interview performance cannot be assessed "
            "from the available records."
        ),
        "reason": (
            "Corrected unsupported AI wording."
        ),
    }
    data.update(changes)

    return EvaluationCriterionEditRequest(**data)


class TestEvaluationDraftEditValidation(unittest.TestCase):

    def prepare(
        self,
        *,
        draft=None,
        request=None,
        version=1,
    ):
        return prepare_evaluation_criterion_edit(
            draft=draft if draft is not None else make_draft(),
            request=(
                request
                if request is not None
                else make_request()
            ),
            current_version=version,
        )

    def test_prepares_valid_interview_correction(self):
        result = self.prepare()

        self.assertEqual(result.criterion_id, 21)
        self.assertEqual(result.previous_version, 1)
        self.assertEqual(result.new_version, 2)
        self.assertEqual(
            result.after_json["weaknesses"], []
        )

    def test_original_draft_is_not_modified(self):
        draft = make_draft()
        original = draft.model_dump(mode="json")

        self.prepare(draft=draft)

        self.assertEqual(
            draft.model_dump(mode="json"),
            original,
        )

    def test_preserves_criterion_identity(self):
        result = self.prepare()

        self.assertEqual(
            result.after_json["criterion_code"],
            "INTERVIEW",
        )
        self.assertEqual(
            result.after_json["criterion_name"],
            "Interview",
        )
        self.assertEqual(
            result.after_json["evidence_references"],
            result.before_json["evidence_references"],
        )

    def test_rejects_stale_version(self):
        with self.assertRaises(
            EvaluationDraftVersionConflict
        ):
            self.prepare(version=2)

    def test_rejects_unknown_criterion(self):
        request = make_request(criterion_id=999)

        with self.assertRaises(
            EvaluationDraftEditError
        ):
            self.prepare(request=request)

    def test_rejects_no_op_edit(self):
        draft = make_draft()
        section = draft.criterion_drafts[0]

        request = make_request(
            assessment=section.assessment,
            strengths=section.strengths,
            weaknesses=section.weaknesses,
            missing_information=section.missing_information,
            uncertainty=section.uncertainty,
        )

        with self.assertRaises(
            EvaluationDraftEditError
        ):
            self.prepare(
                draft=draft,
                request=request,
            )

    def test_rejects_unsupported_interview_weakness(self):
        request = make_request(
            weaknesses=[
                "Candidate lacks interview experience."
            ]
        )

        with self.assertRaises(
            EvaluationDraftEditError
        ):
            self.prepare(request=request)

    def test_rejects_unsupported_interview_strength(self):
        request = make_request(
            strengths=[
                "Candidate performed excellently."
            ]
        )

        with self.assertRaises(
            EvaluationDraftEditError
        ):
            self.prepare(request=request)

    def test_rejects_invalid_current_version(self):
        with self.assertRaises(
            EvaluationDraftEditError
        ):
            self.prepare(version=0)


if __name__ == "__main__":
    unittest.main()
