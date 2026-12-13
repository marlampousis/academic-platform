
import requests
import streamlit as st


EXPORT_FORMATS = {
    "docx": {
        "label": "DOCX",
        "mime": (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
        "signature": b"PK",
    },
    "pdf": {
        "label": "PDF",
        "mime": "application/pdf",
        "signature": b"%PDF-",
    },
}


def evaluation_export_filename(
    *,
    application_id: int,
    artifact_id: int,
    version: int,
    export_format: str,
) -> str:

    return (
        f"academic_evaluation_"
        f"application_{application_id}_"
        f"artifact_{artifact_id}_"
        f"v{version}.{export_format}"
    )


def validate_export_response(
    response,
    *,
    application_id: int,
    artifact_id: int,
    version: int,
    export_format: str,
) -> dict:
    """
    Validate the binary response before making
    an evaluation report available for download.
    """

    if export_format not in EXPORT_FORMATS:
        raise ValueError("Unsupported export format")

    if response.status_code != 200:
        raise ValueError("Export request failed")

    configuration = EXPORT_FORMATS[export_format]

    expected_filename = evaluation_export_filename(
        application_id=application_id,
        artifact_id=artifact_id,
        version=version,
        export_format=export_format,
    )

    headers = {
        str(key).lower(): str(value)
        for key, value in response.headers.items()
    }

    mime = headers.get(
        "content-type", ""
    ).split(";")[0].strip().lower()

    if mime != configuration["mime"]:

        raise ValueError(
            "Unexpected document content type"
        )

    if (
        headers.get("x-evaluation-version")
        != str(version)
    ):

        raise ValueError(
            "Downloaded evaluation version mismatch"
        )

    expected_disposition = (
        f'attachment; filename="{expected_filename}"'
    )

    if (
        headers.get("content-disposition")
        != expected_disposition
    ):

        raise ValueError(
            "Unexpected evaluation filename"
        )

    content = response.content

    if (
        not isinstance(content, bytes)
        or not content.startswith(
            configuration["signature"]
        )
    ):

        raise ValueError(
            "Invalid evaluation document content"
        )

    return {
        "content": content,
        "filename": expected_filename,
        "mime": configuration["mime"],
        "application_id": application_id,
        "artifact_id": artifact_id,
        "version": version,
        "format": export_format,
    }


def clear_evaluation_exports(
    application_id: int,
) -> None:

    st.session_state.pop(
        f"evaluation_exports_{application_id}",
        None,
    )


def render_evaluation_exports(
    *,
    api_request,
    display_api_error,
    application_id: int,
    artifact_id: int,
    current_version: int,
) -> None:
    """
    Prepare and download the currently displayed
    AI-assisted academic evaluation.

    FastAPI performs authorization, reconstruction
    and version validation.

    No AI model calls or database writes.
    """

    st.divider()

    st.markdown("### Export Reviewed Evaluation")

    st.caption(
        f"Application #{application_id} | "
        f"Artifact #{artifact_id} | "
        f"Review version: {current_version}"
    )

    st.info(
        "Exported reports are confidential advisory "
        "assessments, not official committee decisions."
    )

    state_key = (
        f"evaluation_exports_{application_id}"
    )

    identity = (
        application_id,
        artifact_id,
        current_version,
    )

    state = st.session_state.get(state_key)

    # Never reuse prepared files from another
    # artifact or evaluation version.

    if (
        not isinstance(state, dict)
        or state.get("identity") != identity
    ):

        state = {
            "identity": identity,
            "documents": {},
            "conflict": False,
        }

        st.session_state[state_key] = state

    if state.get("conflict"):

        st.warning(
            "The evaluation version has changed. "
            "Use Load Evaluation before exporting again."
        )

        return

    columns = st.columns(2)

    requested_format = None

    for column, export_format in zip(
        columns,
        ("docx", "pdf"),
    ):

        configuration = EXPORT_FORMATS[
            export_format
        ]

        with column:

            if st.button(
                f"Prepare {configuration['label']}",
                key=(
                    f"prepare_export_"
                    f"{application_id}_{artifact_id}_"
                    f"{current_version}_{export_format}"
                ),
            ):

                requested_format = export_format

    if requested_format is not None:

        # Remove previously prepared files before
        # requesting another export.
        state["documents"] = {}
        st.session_state[state_key] = state

        endpoint = (
            f"/ai/committee/applications/"
            f"{application_id}/evaluation-drafts/"
            f"{artifact_id}/export/{requested_format}"
            f"?expected_version={current_version}"
        )

        try:

            with st.spinner(
                "Preparing evaluation report..."
            ):

                response = api_request(
                    "GET",
                    endpoint,
                    timeout=60,
                )

            if response.status_code == 409:

                state["documents"] = {}
                state["conflict"] = True

                st.session_state[state_key] = state

                st.warning(
                    "The evaluation version or audit "
                    "history has changed. Reload the "
                    "evaluation before exporting."
                )

                display_api_error(response)

                return

            if response.status_code != 200:

                display_api_error(response)

                return

            document = validate_export_response(
                response,
                application_id=application_id,
                artifact_id=artifact_id,
                version=current_version,
                export_format=requested_format,
            )

            state["documents"][
                requested_format
            ] = document

            st.session_state[state_key] = state

        except (
            requests.RequestException,
            ValueError,
            TypeError,
            KeyError,
        ):

            state["documents"] = {}

            st.session_state[state_key] = state

            st.error(
                "The evaluation document could not "
                "be prepared or verified. Please "
                "reload the evaluation and try again."
            )

            return

    for export_format in ("docx", "pdf"):

        document = state["documents"].get(
            export_format
        )

        if document is None:
            continue

        label = EXPORT_FORMATS[
            export_format
        ]["label"]

        st.success(
            f"{label} version {current_version} "
            "prepared successfully."
        )

        st.download_button(
            label=f"Download {label}",
            data=document["content"],
            file_name=document["filename"],
            mime=document["mime"],
            key=(
                f"download_export_"
                f"{application_id}_{artifact_id}_"
                f"{current_version}_{export_format}"
            ),
        )

        st.caption(document["filename"])

    st.caption(
        "Documents represent the evaluation version "
        "validated when they were prepared. Reload "
        "the evaluation to obtain newer corrections."
    )
