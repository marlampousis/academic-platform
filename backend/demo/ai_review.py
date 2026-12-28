import streamlit as st
import requests

COLLECTIONS = {
    "degrees": "Degrees",
    "publications": "Publications",
    "research_projects": "Research Projects",
    "teaching_experience": "Teaching Experience",
}

DECISIONS = [
    "NOT_REVIEWED",
    "ACCEPT",
    "EDIT",
    "REJECT",
]


def label(field):
    return {"doi": "DOI", "orcid_work_id": "ORCID work ID", "openalex_id": "OpenAlex ID",
            "website_url": "Website URL"}.get(field, field.replace("_", " ").capitalize())


def describe(values):
    return " · ".join(f"{label(k)}: {v if v is not None else 'Removed'}"
                      for k, v in values.items())


def correction(field, raw):
    value = raw.strip()
    if not value:
        return None
    if field in ("publication_year", "start_year", "end_year", "hours_per_week"):
        low, high = (0, 80) if field == "hours_per_week" else (1900, 2100)
        if not value.isdecimal() or len(value) > 4 or not low <= int(value) <= high:
            raise ValueError(f"{label(field)} must be a whole number from {low} to {high}.")
        return int(value)
    return value


def review_inputs(payload, loaded_id, version):
    saved_reviews = payload.get("_candidate_reviews", {})
    pending = []
    invalid = False
    for collection, heading in COLLECTIONS.items():
        for index, record in enumerate(payload.get(collection, [])):
            key = f"{collection}:{index}"
            prefix = f"{loaded_id}_{version}_{key}"
            saved = saved_reviews.get(key, {})
            current = saved.get("decision", "NOT_REVIEWED")
            with st.expander(f"{heading} #{index + 1}", expanded=current == "NOT_REVIEWED"):
                for source in record.get("evidence", []):
                    st.caption("CV excerpt")
                    st.text(source["excerpt"])
                fields = {k: v for k, v in record.items() if k != "evidence"}
                if collection == "degrees":
                    fields.setdefault("degree_status", "UNKNOWN")
                    st.caption("Degree status is self-declared. Check the excerpt before accepting.")
                st.caption("Original suggestion")
                st.text(describe({k: v for k, v in fields.items() if v is not None}))
                options = DECISIONS if current == "NOT_REVIEWED" else DECISIONS[1:]
                decision = st.selectbox("Review decision", options=options,
                                        index=options.index(current), key=f"decision_{prefix}")
                changes = {}
                if decision == "EDIT":
                    st.caption("Change only the fields that need correction. Clear an optional value to remove it.")
                    for field, original in fields.items():
                        initial = (saved.get("corrected_data") or {}).get(field, original)
                        if field == "degree_status":
                            options = ["UNKNOWN", "IN_PROGRESS", "COMPLETED"]
                            choice = st.selectbox("Degree status", options, index=options.index(initial),
                                                  key=f"edit_{prefix}_{field}")
                            if choice != original:
                                changes[field] = choice
                            continue
                        widget = st.text_area if field in ("description", "abstract") else st.text_input
                        raw = widget(label(field), value="" if initial is None else str(initial),
                                     key=f"edit_{prefix}_{field}",
                                     help="YYYY-MM-DD" if field.endswith("_date") else None)
                        if raw == ("" if original is None else str(original)):
                            continue
                        try:
                            value = correction(field, raw)
                            if value is None and (field in ("title", "degree_type", "course_title")
                                    or (collection == "degrees" and field == "institution_name")):
                                raise ValueError(f"{label(field)} is required.")
                        except ValueError as exc:
                            st.error(str(exc))
                            invalid = True
                            continue
                        if value != original:
                            changes[field] = value
                            st.text(f"{label(field)}: {original if original is not None else 'Missing'}"
                                    f" → {value if value is not None else 'Removed'}")
                    if not changes:
                        st.info("Change a field or choose ACCEPT to keep the original.")
                        invalid = True
                if decision == "NOT_REVIEWED":
                    continue
                comment = st.text_input("Review comment (optional)", max_chars=2000,
                                        key=f"comment_{prefix}").strip()
                if decision == current and changes == (saved.get("corrected_data") or {}) and not comment:
                    continue
                item = dict(collection=collection, record_index=index, decision=decision,
                            comment=comment or None)
                if decision == "EDIT":
                    item["corrected_data"] = changes
                pending.append(item)
    return pending, invalid


PROFILE_FIELDS = ("biography", "research_areas")


def profile_changes(payload, current, choices, edits):
    changes = {}
    for field in PROFILE_FIELDS:
        action = choices.get(field, "Keep current")
        if action in ("Keep current", "Reject suggestion"):
            continue
        if action not in ("Accept suggestion", "Edit"):
            raise ValueError("Invalid profile choice")
        value = (edits.get(field) if action == "Edit" else payload.get(field)) or ""
        if not value.strip():
            raise ValueError(f"{label(field)} cannot be blank. Choose Keep current to skip.")
        if value.strip() != current.get(field):
            changes[field] = value.strip()
    return changes


def profile_editor(api_request, display_api_error, artifact_id, payload):
    if not st.checkbox("Review my profile separately", key=f"profile_open_{artifact_id}"):
        return
    st.caption("Reject keeps the existing value. A publication title alone does not establish a "
               "research area. Remove test notices and footers from biographies.")
    try:
        response = api_request("GET", "/profiles/me")
        if response.status_code != 200:
            display_api_error(response)
            return
        current = response.json()
        prefix = f"profile_{current['id']}_{artifact_id}"
        if st.session_state.pop(f"{prefix}_saved", False):
            st.success("Profile saved separately. The original extraction is unchanged.")
        choices, edits = {}, {}
        for field in PROFILE_FIELDS:
            st.text(f"Current {label(field).lower()}: {current.get(field) or 'Blank'}")
            options = ["Keep current", "Edit"]
            if payload.get(field):
                options.extend(["Accept suggestion", "Reject suggestion"])
            choices[field] = st.selectbox(label(field), options, key=f"{prefix}_{field}")
            if choices[field] == "Edit":
                edits[field] = st.text_area(f"New {label(field).lower()}",
                    value=payload.get(field) or current.get(field) or "", key=f"{prefix}_{field}_value")
        try:
            changes = profile_changes(payload, current, choices, edits)
        except ValueError as exc:
            st.warning(str(exc))
            return
        if not changes:
            st.caption("No profile changes to save.")
            return
        st.markdown("**Proposed profile changes**")
        for field, value in changes.items():
            st.text(f"{label(field)}: {value}")
        import hashlib
        signature = hashlib.sha256(repr((current, changes, choices)).encode()).hexdigest()
        confirmed = st.checkbox("I confirm these changes to my live profile.",
                                key=f"{prefix}_confirm_{signature}")
        if st.button("Save profile changes", disabled=not confirmed,
                     key=f"{prefix}_save_{signature}") and confirmed:
            result = api_request("PUT", "/profiles/me", json=changes)
            if result.status_code != 200:
                display_api_error(result)
                return
            if any(result.json().get(k) != v for k, v in changes.items()):
                st.warning("Reload your profile to verify the saved values.")
                return
            st.session_state[f"{prefix}_saved"] = True
            st.rerun()
    except requests.RequestException:
        st.error("Could not verify the profile. Reload before trying again.")


def candidate_ai_review_page(api_request, display_api_error):
    st.subheader("AI CV Extraction Review")
    st.caption(
        "Review AI suggestions before they become official "
        "academic credentials."
    )

    # PDF/DOCX upload workflow
    st.markdown("### Upload an Academic CV")

    uploaded_cv = st.file_uploader(
        "Select a PDF or DOCX academic CV",
        type=["pdf", "docx"],
        key="ai_cv_document_upload",
        help="Maximum file size: 5 MB",
    )

    if st.button(
        "Extract Credentials from Document",
        type="primary",
        disabled=uploaded_cv is None,
        key="ai_upload_extract_button",
    ):
        if uploaded_cv is not None:
            if uploaded_cv.size > 5 * 1024 * 1024:
                st.error("The file exceeds the 5 MB limit.")
            else:
                try:
                    with st.spinner(
                        "Reading document and extracting credentials..."
                    ):
                        response = api_request(
                            "POST",
                            "/ai/extractions/upload",
                            files={
                                "file": (
                                    uploaded_cv.name,
                                    uploaded_cv.getvalue(),
                                    uploaded_cv.type
                                    or "application/octet-stream",
                                )
                            },
                            timeout=120,
                        )

                    if response.status_code == 201:
                        result = response.json()
                        new_id = result["artifact_id"]

                        st.session_state[
                            "ai_review_selected_id"
                        ] = new_id

                        st.session_state[
                            "ai_review_artifact_number_input"
                        ] = int(new_id)

                        loaded = api_request(
                            "GET",
                            f"/ai/extractions/{new_id}",
                        )

                        if loaded.status_code == 200:
                            st.session_state[
                                "ai_review_artifact"
                            ] = loaded.json()

                            st.session_state[
                                "ai_review_upload_message"
                            ] = (
                                f"Document uploaded successfully. "
                                f"Artifact #{new_id} is ready for review."
                            )

                            st.rerun()
                        else:
                            display_api_error(loaded)
                    else:
                        display_api_error(response)

                except requests.RequestException as exc:
                    st.error(
                        f"Document upload failed: {exc}"
                    )

    upload_message = st.session_state.pop(
        "ai_review_upload_message",
        None,
    )

    if upload_message:
        st.success(upload_message)

    # SECTION 1: Create a new AI extraction
    st.markdown("### Create a new AI extraction")

    with st.form("new_ai_extraction_form"):
        cv_text = st.text_area(
            "Paste your academic CV",
            height=220,
            placeholder=(
                "Include your academic degrees, "
                "publications, research projects "
                "and teaching experience..."
            ),
            max_chars=40000,
        )

        create_clicked = st.form_submit_button(
            "Extract credentials with AI",
            type="primary",
        )

    if create_clicked:
        if not cv_text.strip():
            st.warning("Please enter your CV text.")
        else:
            try:
                with st.spinner(
                    "Extracting academic credentials..."
                ):
                    response = api_request(
                        "POST",
                        "/ai/extractions",
                        json={"cv_text": cv_text},
                        timeout=120,
                    )

                if response.status_code == 201:
                    created = response.json()
                    new_id = created["artifact_id"]

                    st.session_state[
                        "ai_review_selected_id"
                    ] = new_id

                    st.session_state[
                        "ai_review_artifact_number_input"
                    ] = int(new_id)

                    loaded = api_request(
                        "GET",
                        f"/ai/extractions/{new_id}",
                    )

                    if loaded.status_code == 200:
                        st.session_state[
                            "ai_review_artifact"
                        ] = loaded.json()
                        st.rerun()
                    else:
                        display_api_error(loaded)
                else:
                    display_api_error(response)

            except requests.RequestException as exc:
                st.error(
                    f"Could not connect to the AI service: {exc}"
                )

    # SECTION 2: Load an existing extraction
    st.divider()

    st.markdown("### Load an existing extraction")

    # Initialize the artifact ID input once.
    if "ai_review_artifact_number_input" not in st.session_state:
        st.session_state[
            "ai_review_artifact_number_input"
        ] = int(
            st.session_state.get("ai_review_selected_id", 1)
        )

    artifact_id = st.number_input(
        "Extraction artifact ID",
        min_value=1,
        step=1,
        key="ai_review_artifact_number_input",
    )

    if st.button(
        "Load extraction",
        key="load_ai_extraction",
    ):
        response = api_request(
            "GET",
            f"/ai/extractions/{int(artifact_id)}",
        )

        if response.status_code == 200:
            st.session_state.ai_review_artifact = (
                response.json()
            )
        else:
            st.session_state.pop("ai_review_artifact", None)
            display_api_error(response)

    # SECTION 3: Display and review extracted credentials
    artifact = st.session_state.get("ai_review_artifact")

    if not artifact:
        st.info("Load an extraction to begin reviewing.")
        return

    loaded_id = artifact["artifact_id"]
    version = artifact["version"]
    status = artifact["status"]
    payload = artifact["extraction"]

    st.write(f"**Artifact:** {loaded_id}")
    st.write(f"**Status:** {status}")
    st.write(f"**Version:** {version}")

    message = st.session_state.pop(
        "ai_review_save_message", None
    )

    if message:
        st.success(message)


    st.divider()
    if payload.get("issues"):
        st.markdown("### Checks on the original extraction")
        st.caption("Check these against the CV. Field indexes start at zero. Saved changes appear below.")
        st.table([{"Field": issue["field_path"], "Issue": issue["issue_type"],
                   "Details": issue["explanation"]} for issue in payload["issues"]])

    st.markdown("### Saved review decisions")
    if status != "APPROVED":
        st.caption("Approval uses saved decisions only.")
    rows = []
    synthetic = False
    for collection, heading in COLLECTIONS.items():
        for index, record in enumerate(payload.get(collection, [])):
            review = payload.get("_candidate_reviews", {}).get(f"{collection}:{index}", {})
            decision = review.get("decision", "NOT_REVIEWED")
            synthetic |= any(e.get("source_id") in ("s08-c08-review-v1", "s08-c16-editor-v1")
                             for e in record.get("evidence", []))
            original = {k: v for k, v in record.items() if k != "evidence" and v is not None}
            result = {"ACCEPT": "Unchanged", "REJECT": "Excluded"}.get(decision, "Pending")
            if decision == "EDIT":
                result = describe(review["corrected_data"])
            rows.append({"Record": f"{heading} #{index + 1}", "Decision": decision,
                         "Original": describe(original),
                         "Review result": result})
    if synthetic:
        st.info("Synthetic review exercise with deliberate errors. No live AI call.")
    if rows:
        st.table(rows)
    st.markdown("#### Profile suggestions")
    st.caption("Review these separately. Approval does not update profile text. "
               "Correct your biography manually in your profile and check research areas against the CV.")
    for field in ("biography", "research_areas"):
        st.text(f"{field.replace('_', ' ').capitalize()}: {payload.get(field) or 'No suggestion'}")

    if status == "APPROVED":
        profile_editor(api_request, display_api_error, loaded_id, payload)

    dirty = False
    if status in ("REVIEW_REQUIRED", "IN_REVIEW"):
        st.markdown("### Review credentials")
        pending, invalid = review_inputs(payload, loaded_id, version)
        dirty = bool(pending) or invalid
        if st.button("Save review decisions", type="primary", disabled=invalid or not pending,
                     key=f"save_{loaded_id}_{version}"):
            save_reviews(api_request, display_api_error, loaded_id, version, pending)
            return

    st.markdown("### Final Approval")

    if status == "APPROVED":
        st.success(
            "This AI extraction has been approved "
            "and its accepted records have been saved."
        )

    elif status in ("REVIEW_REQUIRED", "IN_REVIEW"):
        reviews = payload.get("_candidate_reviews", {})

        all_records = [
            f"{collection}:{index}"
            for collection in COLLECTIONS
            for index, _ in enumerate(
                payload.get(collection, [])
            )
        ]

        missing_reviews = [
            key
            for key in all_records
            if reviews.get(key, {}).get("decision")
            not in ("ACCEPT", "EDIT", "REJECT")
        ]

        if dirty:
            st.warning("Save your changes before final approval.")
        elif not all_records:
            st.info("There are no credentials to approve.")
        elif missing_reviews:
            st.warning(
                f"{len(missing_reviews)} records still require "
                "a review decision before final approval."
            )
        else:
            confirm = st.checkbox(
                "I confirm that I have reviewed all "
                "extracted academic credentials.",
                key=f"approval_confirm_{loaded_id}_{version}",
            )

            if st.button(
                "Approve and Save Academic Records",
                type="primary",
                disabled=not confirm,
                key=f"approve_{loaded_id}_{version}",
            ):
                try:
                    response = api_request(
                        "POST",
                        f"/ai/extractions/{loaded_id}/approve",
                        json={
                            "expected_version": version,
                            "confirm": True,
                        },
                    )

                    if response.status_code == 200:
                        result = response.json()

                        st.session_state[
                            "approval_success"
                        ] = result

                        refreshed = api_request(
                            "GET",
                            f"/ai/extractions/{loaded_id}",
                        )

                        if refreshed.status_code == 200:
                            st.session_state[
                                "ai_review_artifact"
                            ] = refreshed.json()
                            st.rerun()
                        else:
                            display_api_error(refreshed)

                    else:
                        display_api_error(response)

                except requests.RequestException as exc:
                    st.error(f"Approval request failed: {exc}")

    approval_result = st.session_state.get(
        "approval_success"
    )

    if (
        approval_result
        and approval_result["artifact_id"] == loaded_id
    ):
        st.write("**Official records created:**")
        st.json(approval_result["created_records"])

    if status not in ("REVIEW_REQUIRED", "IN_REVIEW"):
        st.warning("This extraction is no longer editable.")
        return



def save_reviews(api_request, display_api_error, loaded_id, version, reviews):
    response = api_request(
        "PATCH",
        f"/ai/extractions/{loaded_id}/review",
        json={
            "expected_version": version,
            "reviews": reviews,
        },
    )

    if response.status_code == 200:
        refreshed = api_request(
            "GET",
            f"/ai/extractions/{loaded_id}",
        )

        if refreshed.status_code == 200:
            st.session_state["ai_review_artifact"] = refreshed.json()
            st.session_state["ai_review_save_message"] = (
                "Review decisions saved successfully."
            )
            st.rerun()
        else:
            display_api_error(refreshed)

    elif response.status_code == 409:
        st.warning(
            "The extraction has changed. "
            "Click Load extraction and try again."
        )
    else:
        st.error(
            f"Review save failed: HTTP {response.status_code}"
        )
        st.code(response.text, language="json")
