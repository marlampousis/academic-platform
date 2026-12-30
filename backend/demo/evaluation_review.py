
import requests
import streamlit as st

from demo.evaluation_edit_form import (
    build_evaluation_edit_payload,
)

from demo.evaluation_export import (
    render_evaluation_exports,
    clear_evaluation_exports,
)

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
    draft_ids: list[int] | None = None,
) -> None:
    """
    Read-only evaluation comparison.

    Uses the existing authenticated FastAPI client.
    Does not generate evaluations or write to the database.
    """

    st.subheader("AI Academic Evaluation")

    success_key = f"evaluation_edit_success_{application_id}"
    success_message = st.session_state.pop(success_key, None)

    if success_message:
        st.success(success_message)

    st.info(
        "AI assessments are advisory. Human reviewers "
        "remain responsible for evaluation decisions."
    )

    st.caption(
        f"Application #{application_id} | "
        f"Assignment: {assignment_status}"
    )

    if draft_ids is not None:
        if not draft_ids:
            st.session_state.pop(f"evaluation_view_{application_id}", None)
            clear_evaluation_exports(application_id)
            st.info("No saved evaluation draft for this assignment.")
            return
        artifact_id = st.selectbox("Saved evaluation draft", draft_ids,
                                   key=f"saved_evaluation_{application_id}")
    else:
        artifact_id = int(st.number_input(
            "Evaluation artifact ID", min_value=1, value=1, step=1,
            key=f"evaluation_artifact_input_{application_id}",
        ))

    state_key = f"evaluation_view_{application_id}"
    existing = st.session_state.get(state_key)

    # Never show an artifact for a different selection.
    if existing and existing.get("artifact_id") != artifact_id:
        st.session_state.pop(state_key, None)
        clear_evaluation_exports(application_id)

    if st.button(
        "Load Evaluation",
        key=f"load_evaluation_{application_id}",
    ):
        st.session_state.pop(state_key, None)
        clear_evaluation_exports(application_id)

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

    # This call must be aligned with "with history_tab".
    # It must NOT be inside any tab or event loop.
    _render_evaluation_edit_form(
        api_request=api_request,
        display_api_error=display_api_error,
        application_id=application_id,
        artifact_id=artifact_id,
        assignment_status=assignment_status,
        reviewed=reviewed,
        reviewed_section=reviewed_section,
        state_key=state_key,
    )

    render_evaluation_exports(
        api_request=api_request,
        display_api_error=display_api_error,
        application_id=application_id,
        artifact_id=artifact_id,
        current_version=reviewed["current_version"],
    )

    st.caption(
        "The original AI-generated evaluation is preserved. "
        "Reviewed content is reconstructed from audited edits."
    )



def _check_evaluation_edit_eligibility(
    *,
    api_request,
    committee_id: int,
    assignment_id: int,
    assignment_status: str,
) -> tuple[bool, str]:
    """
    Check the current reviewer's official report state.

    This is only a UI eligibility check.
    FastAPI remains the final authority for edits.
    """

    if assignment_status != "IN_EVALUATION":
        return False, "The assignment is not under evaluation."

    endpoint = (
        f"/evaluation-committees/{committee_id}"
        f"/applications/{assignment_id}/reports/me"
    )

    try:
        response = api_request(
            "GET",
            endpoint,
            timeout=20,
        )

        if response.status_code == 404:
            return True, ""

        if response.status_code != 200:
            return (
                False,
                "Could not verify official report status.",
            )

        report = response.json()
        status = report.get("status")

        if status == "SUBMITTED":
            return (
                False,
                "Your official evaluation report has "
                "already been submitted. Further AI "
                "draft corrections are locked.",
            )

        if status == "DRAFT":
            return True, ""

        return False, "Unknown official report status."

    except (requests.RequestException, ValueError, TypeError):
        return (
            False,
            "Could not verify editing eligibility.",
        )

def _render_evaluation_edit_form(
    *,
    api_request,
    display_api_error,
    application_id: int,
    artifact_id: int,
    assignment_status: str,
    reviewed: dict,
    reviewed_section: dict,
    state_key: str,
) -> None:
    """
    Allow an eligible reviewer to correct one criterion.

    Uses the existing FastAPI endpoint and reloads
    original/reviewed/history after a successful save.
    """

    draft = reviewed["evaluation_draft"]

    committee_id = int(draft["committee_id"])
    assignment_id = int(draft["committee_assignment_id"])
    criterion_id = int(reviewed_section["criterion_id"])
    current_version = int(reviewed["current_version"])

    st.divider()
    st.markdown("### Human Evaluation Correction")

    st.caption(
        f"Criterion #{criterion_id} | "
        f"Current review version: {current_version}"
    )

    editable, reason_locked = (
        _check_evaluation_edit_eligibility(
            api_request=api_request,
            committee_id=committee_id,
            assignment_id=assignment_id,
            assignment_status=assignment_status,
        )
    )

    if reviewed.get("status") not in {
        "REVIEW_REQUIRED",
        "IN_REVIEW",
    }:
        editable = False
        reason_locked = "This AI artifact is not editable."

    if not editable:
        st.info(reason_locked)
        return

    st.info(
        "AI assessments are advisory. Corrections "
        "are recorded with the reviewer's identity, "
        "reason and before/after content."
    )

    # Include the version and criterion in widget keys
    # to avoid carrying old edits into a new revision.
    form_key = (
        f"evaluation_edit_{application_id}_"
        f"{artifact_id}_{criterion_id}_{current_version}"
    )

    def as_lines(field: str) -> str:
        return "\n".join(
            reviewed_section.get(field) or []
        )

    with st.form(key=form_key):
        assessment = st.text_area(
            "Assessment",
            value=reviewed_section.get("assessment") or "",
            height=130,
        )

        strengths = st.text_area(
            "Strengths (one per line)",
            value=as_lines("strengths"),
            height=90,
        )

        weaknesses = st.text_area(
            "Weaknesses (one per line)",
            value=as_lines("weaknesses"),
            height=90,
        )

        missing_information = st.text_area(
            "Missing information (one per line)",
            value=as_lines("missing_information"),
            height=90,
        )

        uncertainty = st.text_area(
            "Uncertainty",
            value=reviewed_section.get("uncertainty") or "",
            height=90,
        )

        reason = st.text_area(
            "Reason for correction (required)",
            value="",
            height=90,
        )

        submitted = st.form_submit_button(
            "Save Human Correction",
            type="primary",
        )

    if not submitted:
        return

    try:
        payload = build_evaluation_edit_payload(
            criterion_id=criterion_id,
            expected_version=current_version,
            assessment=assessment,
            strengths=strengths,
            weaknesses=weaknesses,
            missing_information=missing_information,
            uncertainty=uncertainty,
            reason=reason,
        )

    except ValueError as exc:
        st.error(str(exc))
        return

    base = evaluation_base_url(application_id)
    detail = f"{base}/{artifact_id}"

    try:
        response = api_request(
            "POST",
            f"{detail}/edits",
            json=payload,
            timeout=30,
        )

        if response.status_code == 409:
            st.warning(
                "The correction was rejected because "
                "the report is locked or the review "
                "version has changed. Reload the evaluation."
            )
            display_api_error(response)
            return

        if response.status_code not in (200, 201):
            display_api_error(response)
            return

        # A successful edit is committed by FastAPI.
        # Fetch a fresh, internally consistent view.
        fresh = {}

        for name, endpoint in (
            ("original", detail),
            ("reviewed", f"{detail}/reviewed"),
            ("history", f"{detail}/history"),
        ):
            refreshed_response = api_request(
                "GET",
                endpoint,
                timeout=20,
            )

            if refreshed_response.status_code != 200:
                display_api_error(refreshed_response)
                st.session_state.pop(state_key, None)
                st.warning(
                    "The correction was saved, but "
                    "refreshing the evaluation failed. "
                    "Use Load Evaluation again."
                )
                return

            fresh[name] = refreshed_response.json()

        validate_evaluation_responses(
            application_id=application_id,
            artifact_id=artifact_id,
            **fresh,
        )

        st.session_state[state_key] = {
            "artifact_id": artifact_id,
            **fresh,
        }

        st.session_state[
            f"evaluation_edit_success_{application_id}"
        ] = "Human correction saved and audit history updated."

        st.rerun()

    except (
        requests.RequestException,
        ValueError,
        TypeError,
        KeyError,
    ):
        st.session_state.pop(state_key, None)
        st.error(
            "The request or subsequent refresh could "
            "not be verified. Reload the evaluation "
            "before attempting another correction."
        )
