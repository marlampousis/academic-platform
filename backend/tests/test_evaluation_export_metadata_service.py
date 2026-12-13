
import unittest

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.applications.models import Application
from app.academic_positions.models import AcademicPosition
from app.institutions.models import Institution
from app.departments.models import Department
from app.evaluation_committees.models import EvaluationCommittee
from app.users.models import User

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccess,
    CommitteeMatchingAccessDenied,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftInvalid,
)

from app.ai.services.evaluation_export_metadata_service import (
    EvaluationExportMetadata,
    load_evaluation_export_metadata,
)

from app.ai.services.evaluation_export_service import (
    build_evaluation_export_data,
)

from app.ai.services.evaluation_docx_service import (
    generate_evaluation_docx,
)

from app.ai.services.evaluation_pdf_service import (
    generate_evaluation_pdf,
)

from test_evaluation_export_service import (
    make_saved_evaluation,
    make_edit_event,
)

from test_evaluation_docx_service import (
    extract_document_text,
)

from test_evaluation_pdf_service import (
    extract_pdf_text,
    normalize_text,
)


SERVICE = "app.ai.services.evaluation_export_service"


class TestEvaluationExportMetadataService(unittest.TestCase):

    def setUp(self):

        self.db = MagicMock()

        self.access = CommitteeMatchingAccess(
            committee_id=7,
            application_id=10,
            reviewer_id=3,
            assignment_id=6,
            candidate_user_id=1,
            assignment_status="IN_EVALUATION",
            committee_status="ACTIVE",
        )

        self.application = SimpleNamespace(
            id=10,
            user_id=1,
            position_id=8,
        )

        self.candidate = SimpleNamespace(
            id=1,
            first_name="Ιωάννης",
            last_name="Παπαδόπουλος",
        )

        self.reviewer = SimpleNamespace(
            id=3,
            first_name="Μαρία",
            last_name="Δημητρίου",
        )

        self.committee = SimpleNamespace(
            id=7,
            position_id=8,
            name="Academic Evaluation Committee",
        )

        self.position = SimpleNamespace(
            id=8,
            institution_id=4,
            department_id=5,
            title="Assistant Professor of Data Science",
            field_of_study="Data Science",
        )

        self.institution = SimpleNamespace(
            id=4,
            name_el="Οικονομικό Πανεπιστήμιο Αθηνών",
            name_en="Athens University of Economics and Business",
        )

        self.department = SimpleNamespace(
            id=5,
            institution_id=4,
            name_el="Τμήμα Πληροφορικής",
            name_en="Department of Informatics",
        )

        self.records = {
            (Application, 10): self.application,
            (User, 1): self.candidate,
            (User, 3): self.reviewer,
            (EvaluationCommittee, 7): self.committee,
            (AcademicPosition, 8): self.position,
            (Institution, 4): self.institution,
            (Department, 5): self.department,
        }

        self.db.get.side_effect = (
            lambda model, record_id:
            self.records.get((model, record_id))
        )

    def load(self):

        return load_evaluation_export_metadata(
            self.db,
            access=self.access,
        )

    def build_export(self, *, include_metadata=True):

        saved = make_saved_evaluation(version=2)

        event = make_edit_event(saved)

        (
            self.db.query.return_value
            .filter.return_value
            .order_by.return_value
            .all.return_value
        ) = [event]

        with patch(
            f"{SERVICE}."
            "authorize_committee_matching_access",
            return_value=self.access,
        ), patch(
            f"{SERVICE}.get_saved_evaluation_draft",
            return_value=saved,
        ):

            return build_evaluation_export_data(
                self.db,
                application_id=10,
                artifact_id=13,
                reviewer_id=3,
                reviewer_role="REVIEWER",
                include_metadata=include_metadata,
            )

    # META-01: Complete metadata retrieval.

    def test_loads_complete_academic_metadata(self):

        metadata = self.load()

        self.assertIsInstance(
            metadata,
            EvaluationExportMetadata,
        )

        self.assertEqual(
            metadata.candidate_user_id, 1
        )

        self.assertEqual(
            metadata.candidate_full_name,
            "Ιωάννης Παπαδόπουλος",
        )

        self.assertEqual(
            metadata.position_id, 8
        )

        self.assertEqual(
            metadata.position_title,
            self.position.title,
        )

        self.assertEqual(
            metadata.field_of_study,
            "Data Science",
        )

        self.assertEqual(
            metadata.institution_id, 4
        )

        self.assertEqual(
            metadata.institution_name,
            self.institution.name_el,
        )

        self.assertEqual(
            metadata.department_id, 5
        )

        self.assertEqual(
            metadata.department_name,
            self.department.name_el,
        )

        self.assertEqual(
            metadata.committee_id, 7
        )

        self.assertEqual(
            metadata.committee_name,
            self.committee.name,
        )

        self.assertEqual(
            metadata.reviewer_id, 3
        )

        self.assertEqual(
            metadata.reviewer_full_name,
            "Μαρία Δημητρίου",
        )

    # META-02: Missing application.

    def test_missing_application_is_rejected(self):

        del self.records[(Application, 10)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-03: Candidate identity mismatch.

    def test_candidate_identity_mismatch_is_rejected(self):

        self.application.user_id = 999

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-04: Missing committee.

    def test_missing_committee_is_rejected(self):

        del self.records[(EvaluationCommittee, 7)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-05: Committee position mismatch.

    def test_committee_position_mismatch_is_rejected(self):

        self.committee.position_id = 999

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-06: Missing candidate.

    def test_missing_candidate_is_rejected(self):

        del self.records[(User, 1)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-07: Missing exporting reviewer.

    def test_missing_reviewer_is_rejected(self):

        del self.records[(User, 3)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-08: Missing academic position.

    def test_missing_position_is_rejected(self):

        del self.records[(AcademicPosition, 8)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-09: Missing institution.

    def test_missing_institution_is_rejected(self):

        del self.records[(Institution, 4)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-10: Missing department.

    def test_missing_department_is_rejected(self):

        del self.records[(Department, 5)]

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-11: Department/institution mismatch.

    def test_department_institution_mismatch_is_rejected(self):

        self.department.institution_id = 999

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-12: Missing descriptive metadata.

    def test_blank_position_title_is_rejected(self):

        self.position.title = "   "

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-13: Invalid candidate name.

    def test_blank_candidate_name_is_rejected(self):

        self.candidate.first_name = " "
        self.candidate.last_name = ""

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.load()

    # META-14: Correct name formatting.

    def test_names_are_trimmed(self):

        self.candidate.first_name = "  Ιωάννης "
        self.candidate.last_name = " Παπαδόπουλος  "

        result = self.load()

        self.assertEqual(
            result.candidate_full_name,
            "Ιωάννης Παπαδόπουλος",
        )

    # META-15: Read-only metadata retrieval.

    def test_metadata_retrieval_is_read_only(self):

        self.load()

        self.db.add.assert_not_called()
        self.db.add_all.assert_not_called()
        self.db.delete.assert_not_called()
        self.db.execute.assert_not_called()
        self.db.flush.assert_not_called()
        self.db.commit.assert_not_called()

    # META-16: Shared export integration.

    def test_export_contains_academic_metadata(self):

        data = self.build_export()

        self.assertIsNotNone(data.metadata)

        self.assertEqual(
            data.metadata.candidate_full_name,
            "Ιωάννης Παπαδόπουλος",
        )

        self.assertEqual(
            data.metadata.position_title,
            self.position.title,
        )

        self.assertEqual(
            data.current_version, 2
        )

        self.assertEqual(
            data.total_edits, 1
        )

    # META-17: Backward compatibility.

    def test_metadata_can_be_omitted_in_internal_tests(self):

        data = self.build_export(
            include_metadata=False
        )

        self.assertIsNone(data.metadata)

        self.db.get.assert_not_called()

    # META-18: Authorization before metadata retrieval.

    def test_unauthorized_export_cannot_load_metadata(self):

        with patch(
            f"{SERVICE}."
            "authorize_committee_matching_access",
            side_effect=CommitteeMatchingAccessDenied(),
        ), patch(
            f"{SERVICE}.load_evaluation_export_metadata"
        ) as load_metadata, patch(
            f"{SERVICE}.get_saved_evaluation_draft"
        ) as get_saved:

            with self.assertRaises(
                CommitteeMatchingAccessDenied
            ):

                build_evaluation_export_data(
                    self.db,
                    application_id=10,
                    artifact_id=13,
                    reviewer_id=3,
                    reviewer_role="REVIEWER",
                    include_metadata=True,
                )

            load_metadata.assert_not_called()
            get_saved.assert_not_called()

        self.db.get.assert_not_called()

    # META-19: Invalid metadata prevents export.

    def test_invalid_metadata_prevents_export(self):

        self.department.institution_id = 999

        with self.assertRaises(
            EvaluationDraftInvalid
        ):
            self.build_export()

    # META-20: DOCX contains descriptive metadata.

    def test_docx_contains_academic_metadata(self):

        data = self.build_export()

        content = generate_evaluation_docx(data)

        text = normalize_text(
            extract_document_text(content)
        )

        self.assert_metadata_content(
            data,
            text,
        )

    # META-21: PDF contains descriptive metadata.

    def test_pdf_contains_academic_metadata(self):

        data = self.build_export()

        content = generate_evaluation_pdf(data)

        text = extract_pdf_text(
            content,
            body_only=True,
        )

        self.assert_metadata_content(
            data,
            text,
        )

    def assert_metadata_content(self, data, text):

        metadata = data.metadata

        expected_values = [
            metadata.candidate_full_name,
            metadata.position_title,
            metadata.field_of_study,
            metadata.institution_name,
            metadata.department_name,
            metadata.committee_name,
            metadata.reviewer_full_name,
        ]

        for expected in expected_values:

            with self.subTest(expected=expected):

                self.assertIn(
                    normalize_text(expected),
                    text,
                )

        self.assertIn(
            "Human-reviewed research assessment.",
            text,
        )


if __name__ == "__main__":
    unittest.main()
