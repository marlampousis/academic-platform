
import unittest

from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from docx import Document
from pypdf import PdfReader
from sqlalchemy import select

from app.ai.models import AIArtifact, AIReviewEvent, AIRun
from app.users.models import User
from app.evaluation_reports.models import EvaluationReport

from app.ai.services.evaluation_draft_edit_service import (
    save_evaluation_criterion_edit,
)

from app.ai.services.evaluation_export_service import (
    EXPORT_DISCLAIMER,
)

from db_setup import (
    TestSessionLocal,
    verify_test_database,
    isolated_api_client,
)

from evaluation_concurrency_fixture import (
    evaluation_concurrency_fixture,
    make_edit_request,
)

from test_ai_extraction_api import auth_headers

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from sqlalchemy import text as sql_text

from app.ai.services.evaluation_draft_retrieval_service import (
    get_saved_evaluation_draft,
)

ROUTER = "app.ai.evaluation_draft_router"

DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document"
)


def normalize_text(value):
    return " ".join(value.split())


def read_docx(content):

    document = Document(BytesIO(content))

    parts = [
        paragraph.text
        for paragraph in document.paragraphs
    ]

    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)

    return normalize_text("\n".join(parts))


def read_pdf(content):

    reader = PdfReader(BytesIO(content))

    return normalize_text(
        "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )
    )


class TestEvaluationExportAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        verify_test_database()

    def headers(self, user_id):

        return auth_headers(
            SimpleNamespace(id=user_id)
        )

    def endpoint(
        self,
        fixture,
        export_format="docx",
        *,
        application_id=None,
        artifact_id=None,
    ):

        if application_id is None:
            application_id = fixture["application_id"]

        if artifact_id is None:
            artifact_id = fixture[
                "evaluation_artifact_id"
            ]

        return (
            f"/ai/committee/applications/"
            f"{application_id}/evaluation-drafts/"
            f"{artifact_id}/export/{export_format}"
        )

    def download(
        self,
        client,
        fixture,
        export_format="docx",
        version=1,
    ):

        return client.get(
            self.endpoint(fixture, export_format),
            headers=self.headers(
                fixture["reviewer_id"]
            ),
            params={"expected_version": version},
        )

    def save_correction(self, fixture):

        with TestSessionLocal() as db:

            return save_evaluation_criterion_edit(
                db,
                application_id=fixture[
                    "application_id"
                ],
                artifact_id=fixture[
                    "evaluation_artifact_id"
                ],
                reviewer_id=fixture["reviewer_id"],
                reviewer_role="REVIEWER",
                request=make_edit_request(
                    criterion_id=fixture["criterion_id"],
                    label="EXPORT",
                    expected_version=1,
                ),
            )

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

            runs = db.execute(
                select(AIRun.id)
                .where(
                    AIRun.user_id.in_([
                        fixture["candidate_id"],
                        fixture["reviewer_id"],
                    ])
                )
                .order_by(AIRun.id)
            ).scalars().all()

            return {
                "version": artifact.version,
                "artifact_status": artifact.status,
                "payload": deepcopy(
                    artifact.payload_json
                ),
                "report_status": report.status,
                "weighted_score": report.weighted_score,
                "final_comment": report.final_comment,
                "run_ids": list(runs),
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

    def assert_download_headers(
        self,
        response,
        fixture,
        export_format,
        version,
    ):

        self.assertEqual(
            response.status_code,
            200,
            response.text,
        )

        expected_mime = (
            DOCX_MIME
            if export_format == "docx"
            else "application/pdf"
        )

        self.assertEqual(
            response.headers["content-type"],
            expected_mime,
        )

        filename = (
            f"academic_evaluation_"
            f"application_{fixture['application_id']}_"
            f"artifact_{fixture['evaluation_artifact_id']}_"
            f"v{version}.{export_format}"
        )

        self.assertEqual(
            response.headers["content-disposition"],
            f'attachment; filename="{filename}"',
        )

        self.assertIn(
            "no-store",
            response.headers["cache-control"],
        )

        self.assertIn(
            "private",
            response.headers["cache-control"],
        )

        self.assertEqual(
            response.headers["x-evaluation-version"],
            str(version),
        )

        self.assertEqual(
            response.headers["x-content-type-options"],
            "nosniff",
        )

    # API-01: Actual authenticated DOCX download.

    def test_authorized_docx_download(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = self.download(
                    client, fixture, "docx"
                )

                self.assert_download_headers(
                    response, fixture, "docx", 1
                )

                self.assertTrue(
                    response.content.startswith(b"PK")
                )

                text = read_docx(response.content)

                self.assertIn(
                    "S06 Candidate", text
                )

                self.assertIn(
                    "Synthetic Research Position", text
                )

                self.assertIn(
                    EXPORT_DISCLAIMER, text
                )

    # API-02: Actual authenticated PDF download.

    def test_authorized_pdf_download(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = self.download(
                    client, fixture, "pdf"
                )

                self.assert_download_headers(
                    response, fixture, "pdf", 1
                )

                self.assertTrue(
                    response.content.startswith(b"%PDF-")
                )

                text = read_pdf(response.content)

                self.assertIn(
                    "S06 Candidate", text
                )

                self.assertIn(
                    "Synthetic Research Position", text
                )

                self.assertIn(
                    EXPORT_DISCLAIMER, text
                )

    # API-03: Real academic metadata.

    def test_exports_actual_postgresql_metadata(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                for export_format in ("docx", "pdf"):

                    with self.subTest(
                        export_format=export_format
                    ):

                        response = self.download(
                            client,
                            fixture,
                            export_format,
                        )

                        self.assertEqual(
                            response.status_code, 200
                        )

                        text = (
                            read_docx(response.content)
                            if export_format == "docx"
                            else read_pdf(response.content)
                        )

                        for expected in (
                            "S06 Candidate",
                            "S06 Reviewer",
                            "S06 University",
                            "S06 Department",
                            "S06 Committee",
                            "Synthetic Research Position",
                            "Data Science",
                        ):

                            self.assertIn(
                                expected, text
                            )

    # API-04: Missing authentication.

    def test_unauthenticated_export_is_rejected(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = client.get(
                    self.endpoint(fixture),
                    params={"expected_version": 1},
                )

                self.assertEqual(
                    response.status_code, 401
                )

    # API-05: Candidate cannot export committee report.

    def test_candidate_cannot_export(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = client.get(
                    self.endpoint(fixture),
                    headers=self.headers(
                        fixture["candidate_id"]
                    ),
                    params={"expected_version": 1},
                )

                self.assertEqual(
                    response.status_code, 403
                )

    # API-06: Reviewer outside the assigned committee.

    def test_unassigned_reviewer_cannot_export(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                reviewer = db.get(
                    User,
                    fixture["reviewer_id"],
                )

                outsider = User(
                    first_name="External",
                    last_name="Reviewer",
                    email=(
                        f"outsider-{uuid4().hex}"
                        "@example.test"
                    ),
                    hashed_password="synthetic-only",
                    role_id=reviewer.role_id,
                )

                db.add(outsider)
                db.flush()

                response = client.get(
                    self.endpoint(fixture),
                    headers=self.headers(outsider.id),
                    params={"expected_version": 1},
                )

                self.assertEqual(
                    response.status_code, 404
                )

    # API-07: Nonexistent artifact.

    def test_missing_artifact_returns_404(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = client.get(
                    self.endpoint(
                        fixture,
                        artifact_id=2147483647,
                    ),
                    headers=self.headers(
                        fixture["reviewer_id"]
                    ),
                    params={"expected_version": 1},
                )

                self.assertEqual(
                    response.status_code, 404
                )

    # API-08: Wrong artifact type.

    def test_matching_artifact_cannot_be_exported(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = client.get(
                    self.endpoint(
                        fixture,
                        artifact_id=fixture[
                            "matching_artifact_id"
                        ],
                    ),
                    headers=self.headers(
                        fixture["reviewer_id"]
                    ),
                    params={"expected_version": 1},
                )

                self.assertEqual(
                    response.status_code, 404
                )

    # API-09: Unsupported export format.

    def test_invalid_export_format_returns_422(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = self.download(
                    client, fixture, "xlsx"
                )

                self.assertEqual(
                    response.status_code, 422
                )

    # API-10: Required version parameter.

    def test_missing_expected_version_returns_422(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = client.get(
                    self.endpoint(fixture),
                    headers=self.headers(
                        fixture["reviewer_id"]
                    ),
                )

                self.assertEqual(
                    response.status_code, 422
                )

    # API-11: Invalid version parameter.

    def test_invalid_version_returns_422(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                response = self.download(
                    client,
                    fixture,
                    version=0,
                )

                self.assertEqual(
                    response.status_code, 422
                )

    # API-12: Stale version protection.

    def test_stale_version_returns_409(self):

        with evaluation_concurrency_fixture() as fixture:

            self.save_correction(fixture)

            with isolated_api_client() as (client, db):

                with patch(
                    f"{ROUTER}.generate_evaluation_docx"
                ) as renderer:

                    response = self.download(
                        client,
                        fixture,
                        "docx",
                        version=1,
                    )

                    self.assertEqual(
                        response.status_code, 409
                    )

                    renderer.assert_not_called()

    # API-13: Export actual human correction.

    def test_exports_latest_reviewed_version(self):

        with evaluation_concurrency_fixture() as fixture:

            result = self.save_correction(fixture)

            with isolated_api_client() as (client, db):

                for export_format in ("docx", "pdf"):

                    with self.subTest(
                        export_format=export_format
                    ):

                        response = self.download(
                            client,
                            fixture,
                            export_format,
                            version=2,
                        )

                        self.assert_download_headers(
                            response,
                            fixture,
                            export_format,
                            2,
                        )

                        text = (
                            read_docx(response.content)
                            if export_format == "docx"
                            else read_pdf(response.content)
                        )

                        self.assertIn(
                            "Review EXPORT: Research experience "
                            "requires independent verification.",
                            text,
                        )

                        self.assertIn(
                            "S06 concurrency test EXPORT.",
                            text,
                        )

                        self.assertIn(
                            f"Edit #{result.event_id}",
                            text,
                        )

    # API-14: Export is read-only and AI-independent.

    def test_export_preserves_database_and_ai_runs(self):

        with evaluation_concurrency_fixture() as fixture:

            self.save_correction(fixture)

            before = self.snapshot(fixture)

            with isolated_api_client() as (client, db):

                with patch(
                    f"{ROUTER}.create_evaluation_draft_service",
                    side_effect=AssertionError(
                        "AI generation must not be invoked"
                    ),
                ) as ai_service:

                    for export_format in ("docx", "pdf"):

                        response = self.download(
                            client,
                            fixture,
                            export_format,
                            version=2,
                        )

                        self.assertEqual(
                            response.status_code, 200
                        )

                    ai_service.assert_not_called()

            after = self.snapshot(fixture)

            self.assertEqual(before, after)

    # API-15: Inconsistent audit history.

    def test_inconsistent_history_returns_409(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                artifact = db.get(
                    AIArtifact,
                    fixture["evaluation_artifact_id"],
                )

                # Simulate a version increment without
                # a corresponding audit event.
                artifact.version = 2
                db.flush()

                response = self.download(
                    client,
                    fixture,
                    version=2,
                )

                self.assertEqual(
                    response.status_code, 409
                )

    # API-16: Document generation failure.

    def test_rendering_failure_returns_500(self):

        with evaluation_concurrency_fixture() as fixture:

            with isolated_api_client() as (client, db):

                with patch(
                    f"{ROUTER}.generate_evaluation_docx",
                    side_effect=RuntimeError(
                        "Simulated document rendering failure"
                    ),
                ):

                    response = self.download(
                        client,
                        fixture,
                    )

                self.assertEqual(
                    response.status_code, 500
                )

                self.assertEqual(
                    response.json()["detail"],
                    "Could not generate evaluation document",
                )

    # API-17: Correction commits during export reconstruction.

    def test_concurrent_correction_during_export(self):

        with evaluation_concurrency_fixture() as fixture:

            before = self.snapshot(fixture)

            artifact_read = Event()
            correction_committed = Event()

            connection_ids = {}

            retrieval_target = (
                "app.ai.services."
                "evaluation_export_service."
                "get_saved_evaluation_draft"
            )

            def paused_retrieval(db, **kwargs):

                saved = get_saved_evaluation_draft(
                    db,
                    **kwargs,
                )

                connection_ids["export"] = (
                    db.execute(
                        sql_text("SELECT pg_backend_pid()")
                    ).scalar_one()
                )

                artifact_read.set()

                if not correction_committed.wait(
                    timeout=10
                ):

                    raise TimeoutError(
                        "Concurrent correction did not commit"
                    )

                return saved

            def concurrent_correction():

                if not artifact_read.wait(timeout=10):

                    raise TimeoutError(
                        "Export did not retrieve the artifact"
                    )

                try:

                    with TestSessionLocal() as db:

                        db.execute(
                            sql_text(
                                "SET LOCAL lock_timeout = '5s'"
                            )
                        )

                        connection_ids["correction"] = (
                            db.execute(
                                sql_text(
                                    "SELECT pg_backend_pid()"
                                )
                            ).scalar_one()
                        )

                        save_evaluation_criterion_edit(
                            db,
                            application_id=fixture[
                                "application_id"
                            ],
                            artifact_id=fixture[
                                "evaluation_artifact_id"
                            ],
                            reviewer_id=fixture[
                                "reviewer_id"
                            ],
                            reviewer_role="REVIEWER",
                            request=make_edit_request(
                                criterion_id=fixture[
                                    "criterion_id"
                                ],
                                label="EXPORT-RACE",
                                expected_version=1,
                            ),
                        )

                finally:

                    correction_committed.set()

            with isolated_api_client() as (client, db):

                with patch(
                    retrieval_target,
                    side_effect=paused_retrieval,
                ):

                    with ThreadPoolExecutor(
                        max_workers=1
                    ) as executor:

                        future = executor.submit(
                            concurrent_correction
                        )

                        response = self.download(
                            client,
                            fixture,
                            "docx",
                            version=1,
                        )

                        future.result(timeout=15)

                # Separate PostgreSQL connections.

                self.assertNotEqual(
                    connection_ids["export"],
                    connection_ids["correction"],
                )

                # The retrieved artifact was version 1,
                # but the audit history now contains
                # a committed version 2 correction.

                self.assertEqual(
                    response.status_code,
                    409,
                    response.text,
                )

                self.assertNotIn(
                    "content-disposition",
                    response.headers,
                )

            after = self.snapshot(fixture)

            self.assertEqual(after["version"], 2)

            self.assertEqual(
                len(after["events"]),
                1,
            )

            self.assertEqual(
                before["payload"],
                after["payload"],
            )

            self.assertEqual(
                before["run_ids"],
                after["run_ids"],
            )

            self.assertEqual(
                before["report_status"],
                after["report_status"],
            )

            # Reloading the latest version must allow
            # a valid export after the conflict.

            with isolated_api_client() as (client, db):

                response = self.download(
                    client,
                    fixture,
                    "docx",
                    version=2,
                )

                self.assert_download_headers(
                    response,
                    fixture,
                    "docx",
                    2,
                )

                text = read_docx(response.content)

                self.assertIn(
                    "Review EXPORT-RACE:",
                    text,
                )

                self.assertIn(
                    "S06 concurrency test EXPORT-RACE.",
                    text,
                )

            self.assertEqual(
                self.snapshot(fixture),
                after,
            )

    # API-18: Correction commits after snapshot preparation.

    def test_prepared_export_snapshot_remains_consistent(self):

        from app.ai.services.evaluation_docx_service import (
            generate_evaluation_docx,
        )

        with evaluation_concurrency_fixture() as fixture:

            before = self.snapshot(fixture)

            def render_after_correction(data):

                self.assertEqual(
                    data.current_version,
                    1,
                )

                self.assertEqual(
                    data.total_edits,
                    0,
                )

                # Commit a correction using a separate
                # PostgreSQL session after the export
                # snapshot has already been prepared.

                self.save_correction(fixture)

                # Render the original validated snapshot.

                return generate_evaluation_docx(data)

            with isolated_api_client() as (client, db):

                with patch(
                    f"{ROUTER}.generate_evaluation_docx",
                    side_effect=render_after_correction,
                ):

                    response = self.download(
                        client,
                        fixture,
                        "docx",
                        version=1,
                    )

                self.assert_download_headers(
                    response,
                    fixture,
                    "docx",
                    1,
                )

                text = read_docx(response.content)

                self.assertIn(
                    "No human corrections have been recorded.",
                    text,
                )

                self.assertNotIn(
                    "Review EXPORT:",
                    text,
                )

            after = self.snapshot(fixture)

            self.assertEqual(
                after["version"],
                2,
            )

            self.assertEqual(
                len(after["events"]),
                1,
            )

            self.assertEqual(
                before["payload"],
                after["payload"],
            )

            self.assertEqual(
                before["run_ids"],
                after["run_ids"],
            )

            with isolated_api_client() as (client, db):

                stale_response = self.download(
                    client,
                    fixture,
                    "docx",
                    version=1,
                )

                self.assertEqual(
                    stale_response.status_code,
                    409,
                )

                current_response = self.download(
                    client,
                    fixture,
                    "docx",
                    version=2,
                )

                self.assert_download_headers(
                    current_response,
                    fixture,
                    "docx",
                    2,
                )

                text = read_docx(
                    current_response.content
                )

                self.assertIn(
                    "Review EXPORT:",
                    text,
                )

            self.assertEqual(
                self.snapshot(fixture),
                after,
            )

if __name__ == "__main__":
    unittest.main()
