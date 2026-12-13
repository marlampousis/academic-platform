import re
import unittest
import unicodedata

from copy import deepcopy
from io import BytesIO

from pypdf import PdfReader

from test_evaluation_docx_service import (
    build_test_export_data,
    extract_document_text,
)

from app.ai.services.evaluation_export_service import (
    EXPORT_DISCLAIMER,
    SUMMARY_DISCLAIMER,
)

from app.ai.services.evaluation_docx_service import (
    generate_evaluation_docx,
)

from app.ai.services.evaluation_pdf_service import (
    generate_evaluation_pdf,
    evaluation_pdf_filename,
    PDF_MIME_TYPE,
)


def normalize_text(value):

    return " ".join(
        unicodedata.normalize("NFC", value).split()
    )



def extract_pdf_text(content, *, body_only=False):

    reader = PdfReader(BytesIO(content))

    pages = []

    for index, page in enumerate(
        reader.pages, start=1
    ):

        text = page.extract_text() or ""

        if body_only:

            text = text.replace(
                "INTELLIGENT ACADEMIC "
                "CREDENTIALS PLATFORM",
                "",
            )

            text = text.replace(
                "Confidential academic assessment "
                "| Advisory only",
                "",
            )

            text = re.sub(
                rf"(?m)^[ \t]*Page {index}[ \t]*$",
                "",
                text,
            )

        pages.append(text)

    return normalize_text(
        "\n".join(pages)
    )


class TestEvaluationPdfService(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.data = build_test_export_data()

        cls.content = generate_evaluation_pdf(
            cls.data
        )

        cls.text = extract_pdf_text(
            cls.content
        )

    # PDF-01: Valid PDF document.

    def test_generates_valid_pdf_bytes(self):

        self.assertIsInstance(
            self.content, bytes
        )

        self.assertTrue(
            self.content.startswith(b"%PDF-")
        )

        reader = PdfReader(
            BytesIO(self.content)
        )

        self.assertGreater(
            len(reader.pages), 0
        )

    # PDF-02: Document title.

    def test_document_contains_title(self):

        self.assertIn(
            "AI-Assisted Academic Evaluation Report",
            self.text,
        )

    # PDF-03: Latest reviewed assessment.

    def test_contains_reviewed_assessment(self):

        self.assertIn(
            "Human-reviewed research assessment.",
            self.text,
        )

        self.assertIn(
            "Documented research experience.",
            self.text,
        )

    # PDF-04: Original AI summary.

    def test_contains_original_ai_summary(self):

        self.assertIn(
            normalize_text(
                self.data.original_summary
            ),
            self.text,
        )

        self.assertIn(
            normalize_text(SUMMARY_DISCLAIMER),
            self.text,
        )

    # PDF-05: Version and evaluation metadata.

    def test_contains_version_metadata(self):

        for expected in (
            "Application ID: 10",
            "Evaluation artifact ID: 13",
            "Original version: 1",
            "Current review version: 2",
            "Human corrections: 1",
            "Document status: ADVISORY",
        ):

            with self.subTest(expected=expected):

                self.assertIn(
                    expected, self.text
                )

    # PDF-06: Evidence references.

    def test_contains_evidence_references(self):

        self.assertIn(
            "publications | Record ID: 31",
            self.text,
        )

    # PDF-07: Human correction audit history.

    def test_contains_human_correction_history(self):

        for expected in (
            "Edit #48",
            "Reviewer ID: 3",
            "Previous version: 1",
            "New version: 2",
            "Clarified academic research evidence.",
            "Before: Original AI assessment.",
            "After: Human-reviewed research assessment.",
        ):

            with self.subTest(expected=expected):

                self.assertIn(
                    expected, self.text
                )

    # PDF-08: AI provenance.

    def test_contains_ai_provenance(self):

        for expected in (
            "AI provider: gemini",
            "AI model: synthetic-test-model",
            "AI run ID: 15",
            "Source matching artifact: 12",
            "Human review required: Yes",
        ):

            with self.subTest(expected=expected):

                self.assertIn(
                    expected, self.text
                )

    # PDF-09: Mandatory advisory disclaimer.

    def test_contains_advisory_disclaimer(self):

        self.assertIn(
            normalize_text(EXPORT_DISCLAIMER),
            self.text,
        )

    # PDF-10: Evaluation without corrections.

    def test_handles_empty_audit_history(self):

        data = build_test_export_data(
            edited=False
        )

        text = extract_pdf_text(
            generate_evaluation_pdf(data)
        )

        self.assertIn(
            "No human corrections have been recorded.",
            text,
        )

        self.assertIn(
            "Current review version: 1",
            text,
        )

        self.assertIn(
            "Human corrections: 0",
            text,
        )

    # PDF-11: Greek Unicode support.

    def test_preserves_greek_text(self):

        data = build_test_export_data(
            edited=False,
            greek=True,
        )

        content = generate_evaluation_pdf(data)

        text = extract_pdf_text(content)

        criterion = (
            data.reviewed_draft.criterion_drafts[0]
        )

        for expected in (
            data.original_summary,
            criterion.criterion_name,
            criterion.assessment,
        ):

            self.assertIn(
                normalize_text(expected),
                text,
            )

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

    # PDF-12: Multiple criteria.

    def test_exports_all_evaluation_criteria(self):

        data = build_test_export_data(
            multiple_criteria=True
        )

        text = extract_pdf_text(
            generate_evaluation_pdf(data)
        )

        for criterion in (
            data.reviewed_draft.criterion_drafts
        ):

            self.assertIn(
                normalize_text(
                    criterion.criterion_name
                ),
                text,
            )

            self.assertIn(
                normalize_text(
                    criterion.assessment
                ),
                text,
            )

    # PDF-13: Long assessment and pagination.

    def test_handles_long_assessment(self):

        data = build_test_export_data(
            edited=False
        )

        criterion = (
            data.reviewed_draft.criterion_drafts[0]
        )

        sentence = (
            "Academic evidence requires "
            "independent verification."
        )

        expected_assessment = (
            "START OF LONG ASSESSMENT. "
            + (sentence + " ") * 140
            + "END OF LONG ASSESSMENT."
        )

        criterion.assessment = expected_assessment

        content = generate_evaluation_pdf(data)

        reader = PdfReader(BytesIO(content))

        raw_text = extract_pdf_text(content)

        body_text = extract_pdf_text(
            content,
            body_only=True,
        )

        self.assertGreater(
            len(reader.pages), 2
        )

        self.assertIn(
            "START OF LONG ASSESSMENT.",
            body_text,
        )

        self.assertIn(
            "END OF LONG ASSESSMENT.",
            body_text,
        )

        raw_count = raw_text.count(sentence)

        body_count = body_text.count(sentence)

        print(
            "\nLong assessment diagnostic:"
        )

        print("Pages:", len(reader.pages))
        print("Expected repetitions:", 140)
        print("Raw extracted repetitions:", raw_count)
        print("Body-only repetitions:", body_count)

        self.assertEqual(
            body_count,
            140,
            "Long assessment content may be incomplete.",
        )

        # Verify the complete assessment, not
        # only individual repeated sentences.

        self.assertIn(
            normalize_text(expected_assessment),
            body_text,
            "The complete assessment was not preserved.",
        )

    # PDF-14: Safe special-character rendering.

    def test_preserves_special_characters(self):

        data = build_test_export_data(
            edited=False
        )

        criterion = (
            data.reviewed_draft.criterion_drafts[0]
        )

        criterion.assessment = (
            "Research A & B; "
            "score < 10 and score > 2. "
            "<b>Literal text</b>"
        )

        text = extract_pdf_text(
            generate_evaluation_pdf(data)
        )

        self.assertIn(
            "Research A & B;",
            text,
        )

        self.assertIn(
            "score < 10 and score > 2.",
            text,
        )

        self.assertIn(
            "<b>Literal text</b>",
            text,
        )

    # PDF-15: Headers, footers and page numbers.

    def test_contains_page_headers_and_footers(self):

        reader = PdfReader(
            BytesIO(self.content)
        )

        for index, page in enumerate(
            reader.pages, start=1
        ):

            text = normalize_text(
                page.extract_text() or ""
            )

            self.assertIn(
                "INTELLIGENT ACADEMIC "
                "CREDENTIALS PLATFORM",
                text,
            )

            self.assertIn(
                "Confidential academic assessment "
                "| Advisory only",
                text,
            )

            self.assertIn(
                f"Page {index}",
                text,
            )

    # PDF-16: DOCX and PDF content parity.

    def test_docx_and_pdf_content_parity(self):

        docx_content = generate_evaluation_docx(
            self.data
        )

        docx_text = normalize_text(
            extract_document_text(docx_content)
        )

        expected_values = [
            self.data.original_summary,
            self.data.disclaimer,
            self.data.summary_disclaimer,
            self.data.model_name,
            self.data.provider,
        ]

        for criterion in (
            self.data.reviewed_draft.criterion_drafts
        ):

            expected_values.extend([
                criterion.criterion_name,
                criterion.criterion_code,
                criterion.assessment,
                *criterion.strengths,
                *criterion.weaknesses,
                *criterion.missing_information,
            ])

            if criterion.uncertainty:

                expected_values.append(
                    criterion.uncertainty
                )

            for reference in (
                criterion.evidence_references
            ):

                expected_values.append(
                    f"{reference.collection} | "
                    f"Record ID: {reference.record_id}"
                )

        for event in self.data.audit_history:

            expected_values.append(
                event["reason"]
            )

        for value in expected_values:

            with self.subTest(value=value):

                expected = normalize_text(value)

                self.assertIn(
                    expected, docx_text
                )

                self.assertIn(
                    expected, self.text
                )

    # PDF-17: Source snapshot immutability.

    def test_generator_does_not_modify_snapshot(self):

        data = build_test_export_data()

        draft_before = (
            data.reviewed_draft.model_dump(
                mode="json"
            )
        )

        history_before = deepcopy(
            data.audit_history
        )

        generate_evaluation_pdf(data)

        self.assertEqual(
            data.reviewed_draft.model_dump(
                mode="json"
            ),
            draft_before,
        )

        self.assertEqual(
            data.audit_history,
            history_before,
        )

    # PDF-18: Correct versioned filename.

    def test_generates_correct_filename(self):

        self.assertEqual(
            evaluation_pdf_filename(self.data),
            "academic_evaluation_"
            "application_10_artifact_13_v2.pdf",
        )

    # PDF-19: Correct MIME type.

    def test_pdf_mime_type(self):

        self.assertEqual(
            PDF_MIME_TYPE,
            "application/pdf",
        )


if __name__ == "__main__":
    unittest.main()
