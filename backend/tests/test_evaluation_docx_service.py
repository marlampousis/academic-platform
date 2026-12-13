
import unittest

from copy import deepcopy
from io import BytesIO
from unittest.mock import MagicMock, patch

from docx import Document

from test_evaluation_export_service import (
    make_saved_evaluation,
    make_edit_event,
)

from app.ai.services.evaluation_export_service import (
    build_evaluation_export_data,
    EXPORT_DISCLAIMER,
    SUMMARY_DISCLAIMER,
)

from app.ai.services.evaluation_docx_service import (
    generate_evaluation_docx,
    evaluation_docx_filename,
    DOCX_MIME_TYPE,
)


SERVICE = "app.ai.services.evaluation_export_service"


def build_test_export_data(
    *,
    edited=True,
    greek=False,
    multiple_criteria=False,
):

    saved = make_saved_evaluation(
        version=2 if edited else 1
    )

    draft = saved.evaluation_draft

    if greek:

        draft.overall_summary = (
            "Ακαδημαϊκή αξιολόγηση υποψηφίου."
        )

        draft.criterion_drafts[0].criterion_name = (
            "Ερευνητική εμπειρία"
        )

        draft.criterion_drafts[0].assessment = (
            "Ο υποψήφιος διαθέτει ερευνητική εμπειρία."
        )

    if multiple_criteria:

        second = (
            draft.criterion_drafts[0]
            .model_copy(deep=True)
        )

        second.criterion_id = 22

        second.criterion_code = "TEACHING"

        second.criterion_name = (
            "Teaching Experience"
        )

        second.assessment = (
            "Teaching experience requires evaluation."
        )

        draft.criterion_drafts.append(second)

    events = []

    if edited:

        events.append(
            make_edit_event(saved)
        )

    db = MagicMock()

    (
        db.query.return_value
        .filter.return_value
        .order_by.return_value
        .all.return_value
    ) = events

    with patch(
        f"{SERVICE}."
        "authorize_committee_matching_access"
    ), patch(
        f"{SERVICE}.get_saved_evaluation_draft",
        return_value=saved,
    ):

        return build_evaluation_export_data(
            db,
            application_id=10,
            artifact_id=13,
            reviewer_id=3,
            reviewer_role="REVIEWER",
        )


def extract_document_text(content):

    document = Document(
        BytesIO(content)
    )

    parts = [
        paragraph.text
        for paragraph in document.paragraphs
    ]

    for table in document.tables:

        for row in table.rows:

            for cell in row.cells:

                parts.append(cell.text)

    return "\n".join(parts)


class TestEvaluationDocxService(unittest.TestCase):

    def setUp(self):

        self.data = build_test_export_data()

        self.content = generate_evaluation_docx(
            self.data
        )

        self.text = extract_document_text(
            self.content
        )

    # DOCX-01: Valid Word document.

    def test_generates_valid_docx_bytes(self):

        self.assertIsInstance(
            self.content,
            bytes,
        )

        self.assertTrue(
            self.content.startswith(b"PK")
        )

        document = Document(
            BytesIO(self.content)
        )

        self.assertGreater(
            len(document.paragraphs),
            0,
        )

    # DOCX-02: Correct document title.

    def test_document_contains_title(self):

        self.assertIn(
            "AI-Assisted Academic Evaluation Report",
            self.text,
        )

    # DOCX-03: Latest reviewed assessment.

    def test_contains_reviewed_assessment(self):

        self.assertIn(
            "Human-reviewed research assessment.",
            self.text,
        )

        self.assertIn(
            "Documented research experience.",
            self.text,
        )

    # DOCX-04: Original summary preservation.

    def test_contains_original_ai_summary(self):

        self.assertIn(
            self.data.original_summary,
            self.text,
        )

        self.assertIn(
            SUMMARY_DISCLAIMER,
            self.text,
        )

    # DOCX-05: Evaluation version metadata.

    def test_contains_version_metadata(self):

        document = Document(
            BytesIO(self.content)
        )

        metadata = {
            row.cells[0].text: row.cells[1].text
            for row in document.tables[0].rows
        }

        self.assertEqual(
            metadata["Original version"],
            "1",
        )

        self.assertEqual(
            metadata["Current review version"],
            "2",
        )

        self.assertEqual(
            metadata["Human corrections"],
            "1",
        )

        self.assertEqual(
            metadata["Document status"],
            "ADVISORY",
        )

    # DOCX-06: Evidence references.

    def test_contains_evidence_references(self):

        self.assertIn(
            "publications | Record ID: 31",
            self.text,
        )

    # DOCX-07: Correction reason and before/after.

    def test_contains_human_correction_history(self):

        self.assertIn(
            "Edit #48",
            self.text,
        )

        self.assertIn(
            "Clarified academic research evidence.",
            self.text,
        )

        self.assertIn(
            "Before: Original AI assessment.",
            self.text,
        )

        self.assertIn(
            "After: Human-reviewed research assessment.",
            self.text,
        )

    # DOCX-08: AI provenance.

    def test_contains_ai_provenance(self):

        self.assertIn(
            "gemini",
            self.text,
        )

        self.assertIn(
            "synthetic-test-model",
            self.text,
        )

        self.assertIn(
            "Source matching artifact",
            self.text,
        )

    # DOCX-09: Mandatory advisory disclaimer.

    def test_contains_advisory_disclaimer(self):

        self.assertIn(
            EXPORT_DISCLAIMER,
            self.text,
        )

    # DOCX-10: Evaluation without corrections.

    def test_handles_empty_audit_history(self):

        data = build_test_export_data(
            edited=False,
        )

        content = generate_evaluation_docx(
            data
        )

        text = extract_document_text(content)

        self.assertIn(
            "No human corrections have been recorded.",
            text,
        )

        self.assertEqual(
            data.current_version,
            1,
        )

    # DOCX-11: Greek Unicode content.

    def test_preserves_greek_text(self):

        data = build_test_export_data(
            edited=False,
            greek=True,
        )

        content = generate_evaluation_docx(
            data
        )

        text = extract_document_text(content)

        self.assertIn(
            "Ακαδημαϊκή αξιολόγηση υποψηφίου.",
            text,
        )

        self.assertIn(
            "Ερευνητική εμπειρία",
            text,
        )

        self.assertIn(
            "Ο υποψήφιος διαθέτει ερευνητική εμπειρία.",
            text,
        )

    # DOCX-12: Multiple criteria.

    def test_exports_all_evaluation_criteria(self):

        data = build_test_export_data(
            multiple_criteria=True,
        )

        content = generate_evaluation_docx(
            data
        )

        text = extract_document_text(content)

        self.assertIn(
            "Research Experience",
            text,
        )

        self.assertIn(
            "Teaching Experience",
            text,
        )

        self.assertIn(
            "Teaching experience requires evaluation.",
            text,
        )

    # DOCX-13: Input snapshot immutability.

    def test_generator_does_not_modify_snapshot(self):

        draft_before = (
            self.data.reviewed_draft
            .model_dump(mode="json")
        )

        history_before = deepcopy(
            self.data.audit_history
        )

        generate_evaluation_docx(
            self.data
        )

        self.assertEqual(
            self.data.reviewed_draft
            .model_dump(mode="json"),
            draft_before,
        )

        self.assertEqual(
            self.data.audit_history,
            history_before,
        )

    # DOCX-14: Correct versioned filename.

    def test_generates_correct_filename(self):

        filename = evaluation_docx_filename(
            self.data
        )

        self.assertEqual(
            filename,
            "academic_evaluation_"
            "application_10_artifact_13_v2.docx",
        )

    # DOCX-15: Correct MIME type.

    def test_docx_mime_type(self):

        self.assertEqual(
            DOCX_MIME_TYPE,
            "application/vnd.openxmlformats-"
            "officedocument.wordprocessingml.document",
        )


if __name__ == "__main__":
    unittest.main()
