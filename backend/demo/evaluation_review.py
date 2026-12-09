
import requests
import streamlit as st


def evaluation_base_url(application_id: int) -> str:
    if application_id <= 0:
        raise ValueError("Invalid application ID")

    return (
        f"/ai/committee/applications/{application_id}"
        "/evaluation-drafts"
    )


def validate_evaluation_responses(
    *,
    application_id: int,
    artifact_id: int,
    original: dict,
    reviewed: dict,
    history: dict,
) -> None:
    """
    Reject mismatched or inconsistent API responses.

    Never display data for another application or artifact.
    """

    if artifact_id <= 0:
        raise ValueError("Invalid artifact ID")

    for name, payload in (
        ("original", original),
        ("reviewed", reviewed),
        ("history", history),
    ):
        if not isinstance(payload, dict):
            raise ValueError(f"Invalid {name} response")

        if payload.get("artifact_id") != artifact_id:
            raise ValueError(
                f"{name} artifact identity mismatch"
            )

    if (
        original.get("application_id") != application_id
        or reviewed.get("application_id") != application_id
    ):
        raise ValueError("Application identity mismatch")

    for payload in (original, reviewed):
        draft = payload.get("evaluation_draft")

        if not isinstance(draft, dict):
            raise ValueError("Evaluation draft is missing")

        if draft.get("application_id") != application_id:
            raise ValueError(
                "Evaluation draft application mismatch"
            )

        if not isinstance(
            draft.get("criterion_drafts"), list
        ):
            raise ValueError(
                "Evaluation criteria are missing"
            )

    if (
        original.get("run_id") != reviewed.get("run_id")
        or original.get("source_matching_artifact_id")
        != reviewed.get("source_matching_artifact_id")
    ):
        raise ValueError("Evaluation provenance mismatch")

    original_ids = [
        item.get("criterion_id")
        for item in original["evaluation_draft"][
            "criterion_drafts"
        ]
    ]
    reviewed_ids = [
        item.get("criterion_id")
        for item in reviewed["evaluation_draft"][
            "criterion_drafts"
        ]
    ]

    if (
        not original_ids
        or len(original_ids) != len(set(original_ids))
        or original_ids != reviewed_ids
    ):
        raise ValueError("Evaluation criterion mismatch")

    version = reviewed.get("current_version")
    edits = reviewed.get("total_edits")

    if (
        type(version) is not int
        or type(edits) is not int
        or version < 1
        or edits < 0
        or version != edits + 1
    ):
        raise ValueError("Invalid evaluation revision")

    if (
        history.get("current_version") != version
        or history.get("total_edits") != edits
        or not isinstance(history.get("events"), list)
        or len(history["events"]) != edits
    ):
        raise ValueError("Evaluation history mismatch")


def _show_section(section: dict) -> None:
    st.markdown("**Assessment**")
    st.write(section.get("assessment") or "Not available")

    for field, heading in (
        ("strengths", "Strengths"),
        ("weaknesses", "Weaknesses"),
        ("missing_information", "Missing information"),
    ):
        st.markdown(f"**{heading}**")
        values = section.get(field) or []

        if values:
            for value in values:
                st.write(f"• {value}")
        else:
            st.caption("None recorded")

    st.markdown("**Uncertainty**")
    st.write(section.get("uncertainty") or "Not specified")

    with st.expander("Academic evidence references"):
        references = section.get("evidence_references") or []

        if references:
            st.dataframe(
                references,
                hide_index=True,
                width="stretch",
            )
        else:
            st.info("No evidence references recorded.")

        st.caption(
            "These are source record references, "
            "not independent verification of credentials."
        )


def committee_evaluation_review_page(
    *,
    api_request,
    display_api_error,
    application_id: int,
    assignment_status: str,
) -> None:
    """
    Read-only evaluation comparison.

    Uses the existing authenticated FastAPI client.
    Does not generate evaluations or write to the database.
    """

    st.subheader("AI Academic Evaluation")

    st.info(
        "AI assessments are advisory. Human reviewers "
        "remain responsible for evaluation decisions."
    )

    st.caption(
        f"Application #{application_id} | "
        f"Assignment: {assignment_status}"
    )

    artifact_id = int(
        st.number_input(
            "Evaluation artifact ID",
            min_value=1,
            value=1,
            step=1,
            key=f"evaluation_artifact_input_{application_id}",
        )
    )

    state_key = f"evaluation_view_{application_id}"
    existing = st.session_state.get(state_key)

    # Never show an artifact for a different selection.
    if existing and existing.get("artifact_id") != artifact_id:
        st.session_state.pop(state_key, None)

    if st.button(
        "Load Evaluation",
        key=f"load_evaluation_{application_id}",
    ):
        st.session_state.pop(state_key, None)

        base = evaluation_base_url(application_id)
        detail = f"{base}/{artifact_id}"

        responses = {}

        try:
            for name, endpoint in (
                ("original", detail),
                ("reviewed", f"{detail}/reviewed"),
                ("history", f"{detail}/history"),
            ):
                response = api_request(
                    "GET",
                    endpoint,
                    timeout=20,
                )

                if response.status_code != 200:
                    display_api_error(response)
                    return

                responses[name] = response.json()

            validate_evaluation_responses(
                application_id=application_id,
                artifact_id=artifact_id,
                **responses,
            )

        except (
            requests.RequestException,
            ValueError,
            TypeError,
            KeyError,
        ):
            st.error(
                "Could not load a consistent evaluation. "
                "Check your artifact ID and API connection."
            )
            return

        st.session_state[state_key] = {
            "artifact_id": artifact_id,
            **responses,
        }

        st.success("Evaluation loaded successfully.")

    saved = st.session_state.get(state_key)

    if not saved:
        return

    original = saved["original"]
    reviewed = saved["reviewed"]
    history = saved["history"]

    st.caption(
        f"Artifact #{artifact_id} | "
        f"Status: {reviewed['status']} | "
        f"Review version: {reviewed['current_version']} | "
        f"Human edits: {reviewed['total_edits']}"
    )

    original_sections = original[
        "evaluation_draft"
    ]["criterion_drafts"]

    reviewed_sections = reviewed[
        "evaluation_draft"
    ]["criterion_drafts"]

    options = {
        section["criterion_id"]: section["criterion_name"]
        for section in original_sections
    }

    criterion_id = st.selectbox(
        "Evaluation criterion",
        options=list(options),
        format_func=lambda value: options[value],
        key=f"evaluation_criterion_{application_id}",
    )

    original_section = next(
        item for item in original_sections
        if item["criterion_id"] == criterion_id
    )

    reviewed_section = next(
        item for item in reviewed_sections
        if item["criterion_id"] == criterion_id
    )

    original_tab, reviewed_tab, history_tab = st.tabs([
        "Original AI assessment",
        "Human-reviewed assessment",
        "Audit history",
    ])

    with original_tab:
        _show_section(original_section)

    with reviewed_tab:
        _show_section(reviewed_section)

    with history_tab:
        relevant_events = [
            event
            for event in history["events"]
            if event.get("criterion_id") == criterion_id
        ]

        if not relevant_events:
            st.info(
                "No human corrections for this criterion."
            )

        for event in relevant_events:
            with st.expander(
                f"Edit #{event['event_id']} | "
                f"Version {event['previous_version']} "
                f"to {event['new_version']}"
            ):
                st.write("Reviewer:", event["reviewer_id"])
                st.write("Reason:", event["reason"])
                st.caption(event["created_at"])

                st.markdown("**Before**")
                st.json(event["before_json"])

                st.markdown("**After**")
                st.json(event["after_json"])

    st.caption(
        "The original AI-generated evaluation is preserved. "
        "Reviewed content is reconstructed from audited edits."
    )
