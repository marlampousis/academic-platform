
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Cm, Pt, RGBColor

from app.ai.services.evaluation_export_service import (
    EvaluationExportData,
)


DOCX_MIME_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document"
)

PRIMARY_COLOR = RGBColor.from_string("17365D")
SECONDARY_COLOR = RGBColor.from_string("64748B")


def configure_document(document):

    section = document.sections[0]

    section.page_width = Cm(21)
    section.page_height = Cm(29.7)

    section.top_margin = Cm(2)
    section.bottom_margin = Cm(2)
    section.left_margin = Cm(2)
    section.right_margin = Cm(2)

    normal = document.styles["Normal"]

    normal.font.name = "Arial"
    normal.font.size = Pt(11)

    normal.paragraph_format.space_after = Pt(4)
    normal.paragraph_format.line_spacing = 1.0

    for name in ("Heading 1", "Heading 2", "Heading 3"):
        paragraph_format = document.styles[name].paragraph_format
        paragraph_format.space_before = Pt(10)
        paragraph_format.space_after = Pt(5)
        paragraph_format.keep_with_next = True

    for name in (
        "Title",
        "Heading 1",
        "Heading 2",
        "Heading 3",
    ):

        style = document.styles[name]

        style.font.name = "Arial"
        style.font.color.rgb = PRIMARY_COLOR

    document.styles["Heading 1"].font.size = Pt(16)
    document.styles["Heading 2"].font.size = Pt(13)
    document.styles["Heading 3"].font.size = Pt(11)

    header = section.header.paragraphs[0]

    header.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = header.add_run(
        "INTELLIGENT ACADEMIC CREDENTIALS PLATFORM"
    )

    run.font.name = "Arial"
    run.font.size = Pt(9)
    run.font.color.rgb = SECONDARY_COLOR

    footer = section.footer.paragraphs[0]

    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER

    run = footer.add_run(
        "Confidential academic assessment | Advisory only"
    )

    run.font.size = Pt(9)
    run.font.color.rgb = SECONDARY_COLOR


def add_metadata_table(document, rows):

    table = document.add_table(
        rows=0,
        cols=2,
    )

    table.style = "Table Grid"

    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    for label, value in rows:

        cells = table.add_row().cells

        label_paragraph = cells[0].paragraphs[0]

        label_paragraph.add_run(
            str(label)
        ).bold = True

        cells[1].text = str(value)
        
        for cell in cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_before = Pt(0)
                paragraph.paragraph_format.space_after = Pt(2)
                paragraph.paragraph_format.line_spacing = 1.0

    spacer = document.add_paragraph()
    spacer.paragraph_format.space_after = Pt(2)
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.line_spacing = Pt(4)

def add_labelled_text(document, label, value):

    paragraph = document.add_paragraph()

    paragraph.add_run(
        f"{label}: "
    ).bold = True

    paragraph.add_run(
        str(value) if value else "Not recorded."
    )


def add_text_list(document, label, values):

    paragraph = document.add_paragraph()

    paragraph.paragraph_format.keep_with_next = True

    paragraph.add_run(label).bold = True

    if not values:

        document.add_paragraph(
            "None recorded."
        )

        return

    for value in values:

        document.add_paragraph(
            str(value),
            style="List Bullet",
        )


def add_evaluation_metadata(document, data):

    document.add_heading(
        "1. Evaluation information",
        level=1,
    )

    rows = []

    if data.metadata is not None:

        metadata = data.metadata

        rows.extend([
            (
                "Candidate",
                metadata.candidate_full_name,
            ),
            (
                "Academic position",
                metadata.position_title,
            ),
            (
                "Field of study",
                metadata.field_of_study,
            ),
            (
                "Institution",
                metadata.institution_name,
            ),
            (
                "Department",
                metadata.department_name,
            ),
            (
                "Evaluation committee",
                metadata.committee_name,
            ),
            (
                "Exporting reviewer",
                metadata.reviewer_full_name,
            ),
        ])

    rows.extend([
        ("Application ID", data.application_id),
        ("Committee ID", data.committee_id),
        (
            "Committee assignment ID",
            data.committee_assignment_id,
        ),
        (
            "Evaluation artifact ID",
            data.artifact_id,
        ),
        (
            "Original version",
            data.original_version,
        ),
        (
            "Current review version",
            data.current_version,
        ),
        ("Human corrections", data.total_edits),
        ("Artifact status", data.artifact_status),
        ("Exported by reviewer", data.exported_by),
        ("Export timestamp (UTC)", data.exported_at),
        ("Document status", "ADVISORY"),
    ])

    add_metadata_table(
        document,
        rows,
    )

def add_original_summary(document, data):

    document.add_heading(
        "2. Original AI-generated summary",
        level=1,
    )

    document.add_paragraph(
        data.original_summary
    )

    paragraph = document.add_paragraph()

    paragraph.add_run(
        data.summary_disclaimer
    ).italic = True


def add_reviewed_criteria(document, data):

    document.add_heading(
        "3. Reviewed evaluation criteria",
        level=1,
    )

    for section in data.reviewed_draft.criterion_drafts:

        document.add_heading(
            section.criterion_name,
            level=2,
        )

        add_labelled_text(
            document,
            "Criterion ID",
            section.criterion_id,
        )

        add_labelled_text(
            document,
            "Criterion code",
            section.criterion_code,
        )

        add_labelled_text(
            document,
            "Assessment",
            section.assessment,
        )

        add_text_list(
            document,
            "Strengths",
            section.strengths,
        )

        add_text_list(
            document,
            "Weaknesses",
            section.weaknesses,
        )

        add_text_list(
            document,
            "Missing information",
            section.missing_information,
        )

        add_labelled_text(
            document,
            "Uncertainty",
            section.uncertainty,
        )

        references = [
            (
                f"{reference.collection} | "
                f"Record ID: {reference.record_id}"
            )
            for reference
            in section.evidence_references
        ]

        add_text_list(
            document,
            "Academic evidence references",
            references,
        )

        paragraph = document.add_paragraph()

        paragraph.add_run(
            "Evidence references identify stored "
            "academic records and do not constitute "
            "independent verification."
        ).italic = True


def add_audit_history(document, data):

    document.add_heading(
        "4. Human correction history",
        level=1,
    )

    if not data.audit_history:

        document.add_paragraph(
            "No human corrections have been recorded."
        )

        return

    for event in data.audit_history:

        document.add_heading(
            f"Edit #{event['event_id']}",
            level=2,
        )

        add_metadata_table(
            document,
            [
                (
                    "Reviewer ID",
                    event["reviewer_id"],
                ),
                (
                    "Criterion ID",
                    event["criterion_id"],
                ),
                (
                    "Previous version",
                    event["previous_version"],
                ),
                (
                    "New version",
                    event["new_version"],
                ),
                (
                    "Correction timestamp",
                    event["created_at"],
                ),
            ],
        )

        add_labelled_text(
            document,
            "Correction reason",
            event["reason"],
        )

        before = event["before_json"]
        after = event["after_json"]

        for field, label in (
            ("assessment", "Assessment"),
            ("strengths", "Strengths"),
            ("weaknesses", "Weaknesses"),
            (
                "missing_information",
                "Missing information",
            ),
            ("uncertainty", "Uncertainty"),
        ):

            if before.get(field) == after.get(field):

                continue

            document.add_heading(
                f"Changed field: {label}",
                level=3,
            )

            for title, source in (
                ("Before", before),
                ("After", after),
            ):

                value = source.get(field)

                if isinstance(value, list):

                    add_text_list(
                        document,
                        title,
                        value,
                    )

                else:

                    add_labelled_text(
                        document,
                        title,
                        value,
                    )


def add_provenance(document, data):

    document.add_heading(
        "5. AI provenance and limitations",
        level=1,
    )

    add_metadata_table(
        document,
        [
            ("AI provider", data.provider),
            ("AI model", data.model_name),
            ("AI run ID", data.run_id),
            (
                "Source matching artifact",
                data.source_matching_artifact_id,
            ),
            (
                "Human review required",
                "Yes" if data.requires_human_review else "No",
            ),
        ],
    )

    paragraph = document.add_paragraph()

    paragraph.add_run(
        data.disclaimer
    ).italic = True


def generate_evaluation_docx(
    data: EvaluationExportData,
) -> bytes:
    """
    Render a validated evaluation snapshot as DOCX.

    Does not access the database, invoke AI models
    or modify the original evaluation data.
    """

    document = Document()

    configure_document(document)

    document.core_properties.title = (
        "AI-Assisted Academic Evaluation Report"
    )

    document.core_properties.author = (
        "Intelligent Academic Credentials Platform"
    )

    document.core_properties.subject = (
        "Advisory academic assessment"
    )

    title = document.add_heading(
        "AI-Assisted Academic Evaluation Report",
        level=0,
    )

    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = document.add_paragraph(
        "Advisory academic assessment"
    )

    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

    disclaimer = document.add_paragraph()

    disclaimer.add_run(
        data.disclaimer
    ).italic = True

    add_evaluation_metadata(document, data)

    add_original_summary(document, data)

    add_reviewed_criteria(document, data)

    add_audit_history(document, data)

    add_provenance(document, data)

    output = BytesIO()

    document.save(output)

    return output.getvalue()


def evaluation_docx_filename(
    data: EvaluationExportData,
) -> str:

    return (
        f"academic_evaluation_"
        f"application_{data.application_id}_"
        f"artifact_{data.artifact_id}_"
        f"v{data.current_version}.docx"
    )
