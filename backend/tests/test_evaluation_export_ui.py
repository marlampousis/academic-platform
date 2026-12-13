
import unittest

from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from demo.evaluation_export import (
    validate_export_response,
    evaluation_export_filename,
    EXPORT_FORMATS,
)


UI_SCRIPT = """
import streamlit as st
import requests

from types import SimpleNamespace

from demo.evaluation_export import (
    render_evaluation_exports,
    clear_evaluation_exports,
    EXPORT_FORMATS,
    evaluation_export_filename,
)

if "calls" not in st.session_state:
    st.session_state.calls = []

if "version" not in st.session_state:
    st.session_state.version = 3

if "artifact_id" not in st.session_state:
    st.session_state.artifact_id = 16

if "mode" not in st.session_state:
    st.session_state.mode = "success"


def api_request(method, endpoint, timeout=60):

    st.session_state.calls.append({
        "method": method,
        "endpoint": endpoint,
        "timeout": timeout,
    })

    mode = st.session_state.mode

    if mode == "network_error":
        raise requests.ConnectionError(
            "Simulated connection failure"
        )

    if mode == "conflict":
        return SimpleNamespace(
            status_code=409,
            headers={},
            content=b"",
        )

    if mode == "forbidden":
        return SimpleNamespace(
            status_code=403,
            headers={},
            content=b"",
        )

    export_format = (
        endpoint.split("?")[0].split("/")[-1]
    )

    configuration = EXPORT_FORMATS[export_format]

    filename = evaluation_export_filename(
        application_id=3,
        artifact_id=st.session_state.artifact_id,
        version=st.session_state.version,
        export_format=export_format,
    )

    headers = {
        "Content-Type": configuration["mime"],
        "X-Evaluation-Version": str(
            st.session_state.version
        ),
        "Content-Disposition":
            f'attachment; filename="{filename}"',
    }

    content = (
        configuration["signature"]
        + b"synthetic test document"
    )

    if mode == "invalid_mime":
        headers["Content-Type"] = "application/json"

    if mode == "invalid_version":
        headers["X-Evaluation-Version"] = "999"

    if mode == "invalid_filename":
        headers["Content-Disposition"] = (
            'attachment; filename="wrong.pdf"'
        )

    if mode == "invalid_binary":
        content = b"invalid document"

    return SimpleNamespace(
        status_code=200,
        headers=headers,
        content=content,
    )


def display_api_error(response):

    st.error(
        f"API error: {response.status_code}"
    )


if st.button("Reload Evaluation"):

    clear_evaluation_exports(3)

if st.button("Change Version"):

    st.session_state.version += 1

if st.button("Change Artifact"):

    st.session_state.artifact_id += 1


render_evaluation_exports(
    api_request=api_request,
    display_api_error=display_api_error,
    application_id=3,
    artifact_id=st.session_state.artifact_id,
    current_version=st.session_state.version,
)
"""


def make_response(
    export_format="pdf",
    version=3,
):

    configuration = EXPORT_FORMATS[export_format]

    filename = evaluation_export_filename(
        application_id=3,
        artifact_id=16,
        version=version,
        export_format=export_format,
    )

    return SimpleNamespace(
        status_code=200,
        headers={
            "Content-Type": configuration["mime"],
            "X-Evaluation-Version": str(version),
            "Content-Disposition":
                f'attachment; filename="{filename}"',
        },
        content=(
            configuration["signature"]
            + b"test content"
        ),
    )


class TestEvaluationExportResponse(unittest.TestCase):

    def validate(self, response, export_format="pdf"):

        return validate_export_response(
            response,
            application_id=3,
            artifact_id=16,
            version=3,
            export_format=export_format,
        )

    def test_valid_pdf_response(self):

        result = self.validate(make_response())

        self.assertEqual(result["version"], 3)
        self.assertEqual(result["mime"], "application/pdf")

        self.assertEqual(
            result["filename"],
            "academic_evaluation_"
            "application_3_artifact_16_v3.pdf",
        )

    def test_valid_docx_response(self):

        response = make_response("docx")

        result = self.validate(response, "docx")

        self.assertTrue(
            result["content"].startswith(b"PK")
        )

    def test_invalid_mime_is_rejected(self):

        response = make_response()

        response.headers["Content-Type"] = (
            "application/json"
        )

        with self.assertRaises(ValueError):
            self.validate(response)

    def test_wrong_version_is_rejected(self):

        response = make_response()

        response.headers["X-Evaluation-Version"] = "2"

        with self.assertRaises(ValueError):
            self.validate(response)

    def test_wrong_filename_is_rejected(self):

        response = make_response()

        response.headers["Content-Disposition"] = (
            'attachment; filename="wrong.pdf"'
        )

        with self.assertRaises(ValueError):
            self.validate(response)

    def test_invalid_binary_is_rejected(self):

        response = make_response()

        response.content = b"invalid document"

        with self.assertRaises(ValueError):
            self.validate(response)

    def test_failed_response_is_rejected(self):

        response = make_response()

        response.status_code = 403

        with self.assertRaises(ValueError):
            self.validate(response)

    def test_unsupported_format_is_rejected(self):

        with self.assertRaises(ValueError):

            self.validate(
                make_response(),
                "xlsx",
            )


class TestEvaluationExportUI(unittest.TestCase):

    def start(self, mode="success"):

        at = AppTest.from_string(
            UI_SCRIPT,
            default_timeout=10,
        )

        at.session_state["mode"] = mode

        at.run()

        self.assertEqual(len(at.exception), 0)

        return at

    def click(self, at, label):

        button = next(
            button
            for button in at.button
            if button.label == label
        )

        at = button.click().run()

        self.assertEqual(len(at.exception), 0)

        return at

    def state(self, at):

        return at.session_state[
            "evaluation_exports_3"
        ]

    def test_prepare_buttons_are_visible(self):

        at = self.start()

        labels = [
            button.label
            for button in at.button
        ]

        self.assertIn("Prepare DOCX", labels)
        self.assertIn("Prepare PDF", labels)

        self.assertEqual(
            at.session_state["calls"],
            [],
        )

    def test_prepare_docx_uses_correct_endpoint(self):

        at = self.start()

        at = self.click(at, "Prepare DOCX")

        calls = at.session_state["calls"]

        self.assertEqual(len(calls), 1)

        self.assertEqual(
            calls[0]["endpoint"],
            "/ai/committee/applications/3/"
            "evaluation-drafts/16/export/docx"
            "?expected_version=3",
        )

        self.assertIn(
            "docx",
            self.state(at)["documents"],
        )

        self.assertEqual(
            len(at.get("download_button")),
            1,
        )

    def test_prepare_pdf_uses_correct_endpoint(self):

        at = self.start()

        at = self.click(at, "Prepare PDF")

        calls = at.session_state["calls"]

        self.assertEqual(len(calls), 1)

        self.assertEqual(
            calls[0]["endpoint"],
            "/ai/committee/applications/3/"
            "evaluation-drafts/16/export/pdf"
            "?expected_version=3",
        )

        self.assertIn(
            "pdf",
            self.state(at)["documents"],
        )

        self.assertEqual(
            len(at.get("download_button")),
            1,
        )

    def test_preparing_pdf_replaces_docx(self):

        at = self.start()

        at = self.click(at, "Prepare DOCX")

        at = self.click(at, "Prepare PDF")

        documents = self.state(at)["documents"]

        self.assertNotIn("docx", documents)

        self.assertIn("pdf", documents)

        self.assertEqual(
            len(at.get("download_button")),
            1,
        )

    def test_conflict_clears_prepared_document(self):

        at = self.start()

        at = self.click(at, "Prepare PDF")

        at.session_state["mode"] = "conflict"

        at = self.click(at, "Prepare DOCX")

        self.assertTrue(
            self.state(at)["conflict"]
        )

        self.assertEqual(
            self.state(at)["documents"],
            {},
        )

        self.assertGreater(
            len(at.warning), 0
        )

        self.assertEqual(
            len(at.get("download_button")),
            0,
        )

    def test_reload_recovers_from_conflict(self):

        at = self.start("conflict")

        at = self.click(at, "Prepare PDF")

        self.assertTrue(
            self.state(at)["conflict"]
        )

        at.session_state["mode"] = "success"

        at = self.click(at, "Reload Evaluation")

        self.assertFalse(
            self.state(at)["conflict"]
        )

        at = self.click(at, "Prepare PDF")

        self.assertIn(
            "pdf",
            self.state(at)["documents"],
        )

    def test_forbidden_export_is_rejected(self):

        at = self.start("forbidden")

        at = self.click(at, "Prepare PDF")

        self.assertEqual(
            self.state(at)["documents"],
            {},
        )

        self.assertGreater(
            len(at.error), 0
        )

        self.assertEqual(
            len(at.get("download_button")),
            0,
        )

    def test_network_failure_is_handled(self):

        at = self.start("network_error")

        at = self.click(at, "Prepare PDF")

        self.assertEqual(
            self.state(at)["documents"],
            {},
        )

        self.assertGreater(
            len(at.error), 0
        )

    def test_invalid_responses_are_rejected(self):

        for mode in (
            "invalid_mime",
            "invalid_filename",
            "invalid_version",
            "invalid_binary",
        ):

            with self.subTest(mode=mode):

                at = self.start(mode)

                at = self.click(at, "Prepare PDF")

                self.assertEqual(
                    self.state(at)["documents"],
                    {},
                )

                self.assertGreater(
                    len(at.error), 0
                )

                self.assertEqual(
                    len(at.get("download_button")),
                    0,
                )

    def test_reload_clears_prepared_document(self):

        at = self.start()

        at = self.click(at, "Prepare PDF")

        at = self.click(at, "Reload Evaluation")

        self.assertEqual(
            self.state(at)["documents"],
            {},
        )

        self.assertEqual(
            len(at.get("download_button")),
            0,
        )

    def test_version_change_invalidates_document(self):

        at = self.start()

        at = self.click(at, "Prepare PDF")

        at = self.click(at, "Change Version")

        self.assertEqual(
            self.state(at)["identity"],
            (3, 16, 4),
        )

        self.assertEqual(
            self.state(at)["documents"],
            {},
        )

        self.assertEqual(
            len(at.get("download_button")),
            0,
        )

    def test_artifact_change_invalidates_document(self):

        at = self.start()

        at = self.click(at, "Prepare DOCX")

        at = self.click(at, "Change Artifact")

        self.assertEqual(
            self.state(at)["identity"],
            (3, 17, 3),
        )

        self.assertEqual(
            self.state(at)["documents"],
            {},
        )

        self.assertEqual(
            len(at.get("download_button")),
            0,
        )


if __name__ == "__main__":
    unittest.main()
