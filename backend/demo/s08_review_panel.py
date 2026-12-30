"""S08 admin view of frozen evidence."""
from base64 import b64decode
import streamlit as st


def show_evidence(api, application, position):
    aid = application["id"]
    st.subheader("Submitted evidence")
    st.write(position["description"])
    result = api("GET", f"/admin/applications/{aid}/s08-evidence")
    if result.status_code != 200:
        st.error(f"Evidence unavailable ({result.status_code}). Check the S08 API and history before deciding.")
        return False
    data = result.json()
    if (data["application_id"], data["position_id"], data["status"]) != (
            aid, position["id"], application["status"]):
        st.error("Application changed. Reload before reviewing.")
        return False
    display_snapshot(data)
    st.subheader("Status history")
    for event in data["history"]:
        st.write(f"{event['previous_status']} → {event['new_status']} · "
                 f"User {event['changed_by']} · {event['created_at']}")
        if event["comment"]:
            st.text(event["comment"])
    if application["status"] != "UNDER_REVIEW":
        return True
    st.subheader("Eligibility checks")
    st.caption("Local checklist only. Record findings and any unmet requirements in the review comment.")
    checks = [st.checkbox(label, key=f"inspect_{aid}_{i}") for i, label in enumerate([
        "Compared the CV and supporting PDFs with the submitted records",
        "Checked PhD completion and field against the position",
        "Checked distinct relevant publications",
        "Checked distinct academic years of teaching",
        "Reviewed research experience as desirable only",
    ])]
    return all(checks)


def display_snapshot(data):
    aid = data["application_id"]
    st.caption("Saved at submission. Open the PDFs and compare each claim with its source. "
               "A matching file alone does not establish eligibility.")
    for doc in data["documents"]:
        st.download_button(f"Document {doc['id']} · {doc['name']}", b64decode(doc["content"]),
                           file_name=doc["name"], mime="application/pdf",
                           key=f"proof_{aid}_{doc['id']}")
    for key, label in [("degrees", "Degrees"), ("publications", "Publications"),
                       ("teaching_experience", "Teaching"), ("research_projects", "Projects")]:
        st.markdown(f"**{label}**")
        records = data["records"][key]
        if records:
            st.dataframe(records, hide_index=True, width="stretch")
        else:
            st.write("No submitted records.")


def reviewer_evidence(api, committee_id, assignment):
    sid = assignment["id"]
    result = api("GET", f"/reviewer/committees/{committee_id}/assignments/{sid}/s08-evidence")
    if result.status_code != 200:
        st.error(f"Evidence unavailable ({result.status_code}). Check membership and the submitted kit.")
        return None
    data = result.json()
    if data["application_id"] != assignment["application_id"]:
        st.error("Assignment changed. Reload the committee.")
        return None
    with st.expander(f"Submitted evidence · Application {data['application_id']}", expanded=True):
        st.write(data["description"])
        display_snapshot(data)
        st.caption("Review the original evidence before consulting advisory AI findings.")
    return data
