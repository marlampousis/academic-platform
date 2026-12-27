"""Streamlit entry of an existing committee resolution by the recording admin."""


def render_committee_decision(st, api_request, display_api_error, committee_id, assignment_id):
    scope = f"resolution_{committee_id}_{assignment_id}"
    with st.form(scope):
        st.caption("Record the committee's decision as stated in its minutes.")
        outcome = st.selectbox(
            "Committee decision", ["SELECTED", "NOT_SELECTED", "RESERVE"],
            index=None, key=f"{scope}_outcome",
        )
        reference = st.text_input(
            "Committee decision reference (required)",
            max_chars=255, key=f"{scope}_reference",
            help="Enter the minutes or resolution number and item.",
        ).strip()
        comment = st.text_area(
            "Decision justification (optional)", max_chars=5000, key=f"{scope}_comment",
        ).strip()
        confirmed = st.checkbox(
            "I confirm that this entry matches the committee's decision.",
            key=f"{scope}_confirmed",
        )
        submitted = st.form_submit_button("Record final decision")

    if not submitted:
        return
    if not outcome:
        st.warning("Choose the outcome recorded by the committee.")
        return
    if not reference or len(reference) > 255 or "\x00" in reference:
        st.warning("Enter a valid committee reference of 1 to 255 characters.")
        return
    if not confirmed:
        st.warning("Confirm the entry against the committee's decision.")
        return

    response = api_request(
        "PUT",
        f"/evaluation-committees/{committee_id}/applications/{assignment_id}/result/decision",
        json={"decision": outcome, "decision_reference": reference, "final_comment": comment or None},
    )
    if response.status_code == 200:
        st.success("Committee decision recorded.")
        st.rerun()
    else:
        display_api_error(response)
