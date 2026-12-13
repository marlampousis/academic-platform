
import os

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import (
    ParagraphStyle,
    getSampleStyleSheet,
)
from reportlab.lib.units import cm

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
)

from app.ai.services.evaluation_export_service import (
    EvaluationExportData,
)


PDF_MIME_TYPE = "application/pdf"

PRIMARY_COLOR = colors.HexColor("#17365D")
SECONDARY_COLOR = colors.HexColor("#64748B")

FONT_REGULAR = "EvaluationRegular"
FONT_BOLD = "EvaluationBold"
FONT_ITALIC = "EvaluationItalic"


def register_evaluation_fonts():
    """
    Register Unicode fonts supporting Greek text.

    Configurable font paths take precedence.
    Windows Arial and Linux DejaVu Sans are fallbacks.
    """

    configured = [
        os.getenv("EVALUATION_PDF_FONT_REGULAR"),
        os.getenv("EVALUATION_PDF_FONT_BOLD"),
        os.getenv("EVALUATION_PDF_FONT_ITALIC"),
    ]

    windows_fonts = (
        Path(os.getenv("WINDIR", "C:/Windows"))
        / "Fonts"
    )

    candidates = []

    if any(configured):

        if not all(configured):
            raise RuntimeError(
                "All three evaluation PDF font paths "
                "must be configured."
            )

        candidates.append(
            tuple(Path(path) for path in configured)
        )

    else:

        candidates.extend([
            (
                windows_fonts / "arial.ttf",
                windows_fonts / "arialbd.ttf",
                windows_fonts / "ariali.ttf",
            ),
            (
                Path(
                    "/usr/share/fonts/truetype/dejavu/"
                    "DejaVuSans.ttf"
                ),
                Path(
                    "/usr/share/fonts/truetype/dejavu/"
                    "DejaVuSans-Bold.ttf"
                ),
                Path(
                    "/usr/share/fonts/truetype/dejavu/"
                    "DejaVuSans-Oblique.ttf"
                ),
            ),
        ])

    for regular, bold, italic in candidates:

        if all(
            path.is_file()
            for path in (regular, bold, italic)
        ):

            pdfmetrics.registerFont(
                TTFont(FONT_REGULAR, str(regular))
            )

            pdfmetrics.registerFont(
                TTFont(FONT_BOLD, str(bold))
            )

            pdfmetrics.registerFont(
                TTFont(FONT_ITALIC, str(italic))
            )

            pdfmetrics.registerFontFamily(
                FONT_REGULAR,
                normal=FONT_REGULAR,
                bold=FONT_BOLD,
                italic=FONT_ITALIC,
                boldItalic=FONT_BOLD,
            )

            return

    raise RuntimeError(
        "Unicode PDF fonts were not found. "
        "Configure the evaluation PDF font paths."
    )


def create_styles():

    styles = getSampleStyleSheet()

    definitions = [
        ParagraphStyle(
            name="EvaluationTitle",
            fontName=FONT_BOLD,
            fontSize=20,
            leading=25,
            alignment=TA_CENTER,
            textColor=PRIMARY_COLOR,
            spaceAfter=10,
        ),
        ParagraphStyle(
            name="EvaluationSubtitle",
            fontName=FONT_REGULAR,
            fontSize=11,
            leading=15,
            alignment=TA_CENTER,
            textColor=SECONDARY_COLOR,
            spaceAfter=10,
        ),
        ParagraphStyle(
            name="EvaluationHeading",
            fontName=FONT_BOLD,
            fontSize=14,
            leading=18,
            textColor=PRIMARY_COLOR,
            spaceBefore=10,
            spaceAfter=6,
            keepWithNext=True,
        ),
        ParagraphStyle(
            name="EvaluationSubheading",
            fontName=FONT_BOLD,
            fontSize=11,
            leading=15,
            textColor=PRIMARY_COLOR,
            spaceBefore=6,
            spaceAfter=6,
            keepWithNext=True,
        ),
        ParagraphStyle(
            name="EvaluationBody",
            fontName=FONT_REGULAR,
            fontSize=10,
            leading=13,
            spaceAfter=4,
            splitLongWords=True,
        ),
        ParagraphStyle(
            name="EvaluationBullet",
            fontName=FONT_REGULAR,
            fontSize=10,
            leading=14,
            leftIndent=12,
            firstLineIndent=-8,
            spaceAfter=3,
            splitLongWords=True,
        ),
        ParagraphStyle(
            name="EvaluationNote",
            fontName=FONT_ITALIC,
            fontSize=9,
            leading=13,
            textColor=SECONDARY_COLOR,
            spaceAfter=6,
            allowWidows=0,
            allowOrphans=0,
        ),
    ]

    for definition in definitions:
        styles.add(definition)

    return styles


def safe_text(value):

    if value is None:
        return "Not recorded."

    value = str(value)

    # Prevent stored academic text from being
    # interpreted as ReportLab markup.
    return escape(value).replace("\n", "<br/>")


def add_paragraph(
    story,
    styles,
    value,
    style="EvaluationBody",
):

    story.append(
        Paragraph(
            safe_text(value),
            styles[style],
        )
    )


def add_heading(
    story,
    styles,
    value,
    level=1,
):

    add_paragraph(
        story,
        styles,
        value,
        (
            "EvaluationHeading"
            if level == 1
            else "EvaluationSubheading"
        ),
    )


def add_labelled_text(
    story,
    styles,
    label,
    value,
):

    story.append(
        Paragraph(
            f"<b>{safe_text(label)}:</b> "
            f"{safe_text(value)}",
            styles["EvaluationBody"],
        )
    )


def add_text_list(
    story,
    styles,
    label,
    values,
):

    story.append(
        Paragraph(
            f"<b>{safe_text(label)}</b>",
            styles["EvaluationBody"],
        )
    )

    if not values:

        add_paragraph(
            story,
            styles,
            "None recorded.",
        )

        return

    for value in values:

        add_paragraph(
            story,
            styles,
            f"• {value}",
            "EvaluationBullet",
        )


def add_metadata(
    story,
    styles,
    rows,
):

    for label, value in rows:

        add_labelled_text(
            story,
            styles,
            label,
            value,
        )

    story.append(Spacer(1, 6))



def add_evaluation_metadata(
    story,
    styles,
    data,
):

    add_heading(
        story,
        styles,
        "1. Evaluation information",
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

    add_metadata(
        story,
        styles,
        rows,
    )

def add_original_summary(
    story,
    styles,
    data,
):

    add_heading(
        story,
        styles,
        "2. Original AI-generated summary",
    )

    add_paragraph(
        story,
        styles,
        data.original_summary,
    )

    add_paragraph(
        story,
        styles,
        data.summary_disclaimer,
        "EvaluationNote",
    )


def add_reviewed_criteria(
    story,
    styles,
    data,
):

    add_heading(
        story,
        styles,
        "3. Reviewed evaluation criteria",
    )

    for section in data.reviewed_draft.criterion_drafts:

        add_heading(
            story,
            styles,
            section.criterion_name,
            level=2,
        )

        add_labelled_text(
            story,
            styles,
            "Criterion ID",
            section.criterion_id,
        )

        add_labelled_text(
            story,
            styles,
            "Criterion code",
            section.criterion_code,
        )

        add_labelled_text(
            story,
            styles,
            "Assessment",
            section.assessment,
        )

        for label, values in (
            ("Strengths", section.strengths),
            ("Weaknesses", section.weaknesses),
            (
                "Missing information",
                section.missing_information,
            ),
        ):

            add_text_list(
                story,
                styles,
                label,
                values,
            )

        add_labelled_text(
            story,
            styles,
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
            story,
            styles,
            "Academic evidence references",
            references,
        )

        add_paragraph(
            story,
            styles,
            "Evidence references identify stored "
            "academic records and do not constitute "
            "independent verification.",
            "EvaluationNote",
        )


def add_audit_history(
    story,
    styles,
    data,
):

    add_heading(
        story,
        styles,
        "4. Human correction history",
    )

    if not data.audit_history:

        add_paragraph(
            story,
            styles,
            "No human corrections have been recorded.",
        )

        return

    for event in data.audit_history:

        add_heading(
            story,
            styles,
            f"Edit #{event['event_id']}",
            level=2,
        )

        add_metadata(
            story,
            styles,
            [
                ("Reviewer ID", event["reviewer_id"]),
                ("Criterion ID", event["criterion_id"]),
                (
                    "Previous version",
                    event["previous_version"],
                ),
                ("New version", event["new_version"]),
                (
                    "Correction timestamp",
                    event["created_at"],
                ),
            ],
        )

        add_labelled_text(
            story,
            styles,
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

            add_heading(
                story,
                styles,
                f"Changed field: {label}",
                level=2,
            )

            for title, source in (
                ("Before", before),
                ("After", after),
            ):

                value = source.get(field)

                if isinstance(value, list):

                    add_text_list(
                        story,
                        styles,
                        title,
                        value,
                    )

                else:

                    add_labelled_text(
                        story,
                        styles,
                        title,
                        value,
                    )


def add_provenance(
    story,
    styles,
    data,
):

    add_heading(
        story,
        styles,
        "5. AI provenance and limitations",
    )

    add_metadata(
        story,
        styles,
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

    add_paragraph(
        story,
        styles,
        data.disclaimer,
        "EvaluationNote",
    )


def draw_page(canvas, document):

    canvas.saveState()

    width, height = A4

    canvas.setFont(FONT_REGULAR, 8)
    canvas.setFillColor(SECONDARY_COLOR)

    canvas.drawCentredString(
        width / 2,
        height - 1.15 * cm,
        "INTELLIGENT ACADEMIC CREDENTIALS PLATFORM",
    )

    canvas.setStrokeColor(PRIMARY_COLOR)

    canvas.line(
        2 * cm,
        height - 1.4 * cm,
        width - 2 * cm,
        height - 1.4 * cm,
    )

    canvas.drawString(
        2 * cm,
        1.1 * cm,
        "Confidential academic assessment | Advisory only",
    )

    canvas.drawRightString(
        width - 2 * cm,
        1.1 * cm,
        f"Page {document.page}",
    )

    canvas.restoreState()


def generate_evaluation_pdf(
    data: EvaluationExportData,
) -> bytes:
    """
    Render a validated evaluation snapshot as PDF.

    No database access, AI calls or source mutations.
    """

    register_evaluation_fonts()

    styles = create_styles()

    output = BytesIO()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title="AI-Assisted Academic Evaluation Report",
        author="Intelligent Academic Credentials Platform",
        subject="Advisory academic assessment",
    )

    story = []

    add_paragraph(
        story,
        styles,
        "AI-Assisted Academic Evaluation Report",
        "EvaluationTitle",
    )

    add_paragraph(
        story,
        styles,
        "Advisory academic assessment",
        "EvaluationSubtitle",
    )

    add_paragraph(
        story,
        styles,
        data.disclaimer,
        "EvaluationNote",
    )

    add_evaluation_metadata(story, styles, data)

    add_original_summary(story, styles, data)

    add_reviewed_criteria(story, styles, data)

    add_audit_history(story, styles, data)

    add_provenance(story, styles, data)

    document.build(
        story,
        onFirstPage=draw_page,
        onLaterPages=draw_page,
    )

    return output.getvalue()


def evaluation_pdf_filename(
    data: EvaluationExportData,
) -> str:

    return (
        f"academic_evaluation_"
        f"application_{data.application_id}_"
        f"artifact_{data.artifact_id}_"
        f"v{data.current_version}.pdf"
    )
