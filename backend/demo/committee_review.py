
import requests
import streamlit as st

from academic_matching import display_matching_report


def committee_ai_review_page(
    *,
    api_request,
    display_api_error,
    application_id: int,
    assignment_status: str,
):
    """
    Display saved AI matching reports for an authorized
    committee reviewer.

    Read-only. No Gemini calls or database writes.
    """

    st.subheader("AI Academic Matching Review")

    st.info(
        "AI findings are advisory only. "
        "The evaluation committee remains responsible "
        "for all human judgments and final decisions."
    )

    # Keep report state tied to the selected application.
    if (
        st.session_state.get("committee_ai_application_id")
        != application_id
    ):
        for key in (
            "committee_ai_report",
            "committee_ai_requirements",
            "committee_ai_evidence",
            "committee_ai_artifact_id",
        ):
            st.session_state.pop(key, None)

        st.session_state["committee_ai_application_id"] = (
            application_id
        )

    base_url = (
        f"/ai/committee/applications/{application_id}"
        "/matching-reports"
    )

    # 1. Load available reports.
    try:
        response = api_request(
            "GET",
            base_url,
        )
    except requests.RequestException:
        st.error("Could not connect to the matching API.")
        return

    if response.status_code != 200:
        display_api_error(response)
        return

    saved_reports = response.json()

    if not saved_reports:
        for key in (
            "committee_ai_report",
            "committee_ai_requirements",
            "committee_ai_evidence",
            "committee_ai_artifact_id",
        ):
            st.session_state.pop(key, None)

        st.info(
            "No saved academic matching reports are "
            "available for this application."
        )
        return

    # 2. Select a saved assessment.
    options = {
        item["artifact_id"]: (
            f"Artifact #{item['artifact_id']} "
            f"| {item.get('status', 'Unknown')}"
        )
        for item in saved_reports
    }

    artifact_id = st.selectbox(
        "Select AI matching report",
        options=list(options),
        format_func=lambda value: options[value],
        key=f"committee_ai_select_{application_id}",
    )

    # Never display a previously loaded artifact after
    # a different artifact is selected.
    if (
        st.session_state.get("committee_ai_artifact_id")
        != artifact_id
    ):
        st.session_state.pop("committee_ai_report", None)
        st.session_state.pop("committee_ai_requirements", None)
        st.session_state.pop("committee_ai_evidence", None)
        st.session_state.pop("committee_ai_artifact_id", None)

    if st.button(
        "Open AI Assessment",
        key=f"committee_ai_open_{application_id}",
    ):
        try:
            detail_response = api_request(
                "GET",
                f"{base_url}/{artifact_id}",
            )

            if detail_response.status_code != 200:
                # Clear previously loaded AI assessment data.
                for key in (
                    "committee_ai_report",
                    "committee_ai_requirements",
                    "committee_ai_evidence",
                    "committee_ai_artifact_id",
                ):
                    st.session_state.pop(key, None)

                display_api_error(detail_response)
                return

            payload = detail_response.json()

            report = payload.get("matching_draft")
            requirements = payload.get(
                "position_requirements"
            )

            if not isinstance(report, dict):
                st.error("Invalid saved matching report.")
                return

            if (
                payload.get("artifact_id") != artifact_id
                or report.get("application_id")
                != application_id
            ):
                st.error(
                    "Report identity mismatch. "
                    "The assessment was not displayed."
                )
                return

            # 3. Retrieve current academic evidence.
            evidence_response = api_request(
                "GET",
                f"{base_url}/{artifact_id}/evidence",
            )

            evidence = None

            if evidence_response.status_code == 200:
                candidate_evidence = (
                    evidence_response.json()
                )

                if (
                    candidate_evidence.get("artifact_id")
                    == artifact_id
                    and candidate_evidence.get(
                        "application_id"
                    )
                    == application_id
                    and candidate_evidence.get(
                        "profile_id"
                    )
                    == report.get("profile_id")
                ):
                    evidence = candidate_evidence
                else:
                    st.warning(
                        "Evidence identity mismatch. "
                        "Evidence was not displayed."
                    )
            else:
                st.warning(
                    "The AI report was loaded, but "
                    "current academic evidence is unavailable."
                )

            st.session_state["committee_ai_report"] = report
            st.session_state[
                "committee_ai_requirements"
            ] = requirements
            st.session_state["committee_ai_evidence"] = evidence
            st.session_state[
                "committee_ai_artifact_id"
            ] = artifact_id

            st.success(
                f"Loaded AI assessment #{artifact_id}."
            )

        except (
            requests.RequestException,
            ValueError,
            TypeError,
            KeyError,
        ):
            st.error("Could not load the AI assessment.")
            return

    # 4. Render the saved assessment.
    report = st.session_state.get("committee_ai_report")

    if report:
        display_matching_report(
            report,
            requirements=st.session_state.get(
                "committee_ai_requirements"
            ),
            evidence_details=st.session_state.get(
                "committee_ai_evidence"
            ),
        )

        st.caption(
            "The AI assessment is historical. "
            "Academic evidence reflects current database "
            "records and may have changed since generation."
        )

        loaded_artifact_id = st.session_state.get(
            "committee_ai_artifact_id"
        )

        if loaded_artifact_id is not None:
            render_committee_feedback(
                api_request=api_request,
                display_api_error=display_api_error,
                base_url=base_url,
                artifact_id=loaded_artifact_id,
                report=report,
                requirements=st.session_state.get(
                    "committee_ai_requirements"
                ),
                assignment_status=assignment_status,
            )

            render_committee_review_history(
                api_request=api_request,
                display_api_error=display_api_error,
                base_url=base_url,
                artifact_id=loaded_artifact_id,
            )


def render_committee_feedback(
    *,
    api_request,
    display_api_error,
    base_url,
    artifact_id,
    report,
    requirements,
    assignment_status,
):
    st.divider()
    st.subheader("Human Reviewer Feedback")

    # Completed assignments remain read-only.
    if assignment_status != "IN_EVALUATION":
        st.info(
            "This assignment is read-only. "
            "Historical feedback can still be viewed."
        )
        return

    official_ids = [
        item["requirement_id"]
        for item in (requirements or {}).get(
            "requirements", []
        )
    ]

    finding_ids = [
        item["requirement_id"]
        for item in report.get("matches", [])
    ]

    valid_ids = [
        rid
        for rid in dict.fromkeys(official_ids)
        if (
            official_ids.count(rid) == 1
            and finding_ids.count(rid) == 1
        )
    ]

    # IMPORTANT:
    # Place the scope selector OUTSIDE the form.
    # This allows Streamlit to rerun immediately.
    scope = st.radio(
        "Review scope",
        ["Full report", "Specific requirement"],
        key=f"review_scope_{artifact_id}",
    )

    requirement_id = None

    if scope == "Specific requirement":
        if valid_ids:
            requirement_id = st.selectbox(
                "Academic requirement",
                options=valid_ids,
                key=f"review_requirement_{artifact_id}",
            )
        else:
            st.warning(
                "No valid requirement identifiers "
                "are available for feedback."
            )

    # Only the actual feedback fields are inside
    # the form.
    with st.form(
        f"committee_feedback_{artifact_id}"
    ):
        action = st.selectbox(
            "Reviewer assessment",
            [
                "AGREE",
                "DISAGREE",
                "REQUEST_CLARIFICATION",
            ],
            format_func=lambda value: {
                "AGREE": "Agree",
                "DISAGREE": "Disagree",
                "REQUEST_CLARIFICATION":
                    "Request clarification",
            }[value],
        )

        comment = st.text_area(
            "Reviewer justification",
            max_chars=4000,
        )

        confirmed = st.checkbox(
            "I confirm this is my independent "
            "human assessment."
        )

        submitted = st.form_submit_button(
            "Save Human Review",
            type="primary",
        )

    if not submitted:
        return

    if not confirmed:
        st.warning("Please confirm your review.")
        return

    if (
        scope == "Specific requirement"
        and requirement_id is None
    ):
        st.error("Select a valid requirement.")
        return

    if (
        action in {
            "DISAGREE",
            "REQUEST_CLARIFICATION",
        }
        and not comment.strip()
    ):
        st.error(
            "A justification is required for "
            "disagreement or clarification."
        )
        return

    payload = {
        "action": action,
        "comment": comment.strip() or None,
        "requirement_id": requirement_id,
    }

    try:
        response = api_request(
            "POST",
            f"{base_url}/{artifact_id}/reviews",
            json=payload,
        )
    except requests.RequestException:
        st.error("Cannot submit the human review.")
        return

    if response.status_code == 201:
        st.session_state[
            "committee_review_save_message"
        ] = "Human review saved successfully."
        st.rerun()
    else:
        display_api_error(response)



def render_committee_review_history(
    *,
    api_request,
    display_api_error,
    base_url,
    artifact_id,
):
    st.divider()
    st.subheader("Human Review History")

    message = st.session_state.pop(
        "committee_review_save_message", None
    )

    if message:
        st.success(message)

    try:
        response = api_request(
            "GET",
            f"{base_url}/{artifact_id}/reviews",
        )
    except requests.RequestException:
        st.error("Cannot load review history.")
        return

    if response.status_code != 200:
        display_api_error(response)
        return

    history = response.json()

    if not history:
        st.info(
            "No human reviews have been recorded "
            "for this AI assessment."
        )
        return

    for event in history:
        with st.expander(
            f"Review #{event['event_id']} | "
            f"{event['action']} | "
            f"{event['review_scope']}"
        ):
            st.write(
                "**Reviewer ID:**",
                event["reviewer_id"],
            )
            st.write(
                "**Requirement:**",
                event.get("requirement_id")
                or "Full report",
            )
            st.write(
                "**Comment:**",
                event.get("comment") or "-",
            )
            st.caption(
                f"Recorded: {event['created_at']}"
            )
