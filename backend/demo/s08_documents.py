"""S08 admin-only client for existing position attachment endpoints."""
import json
from pathlib import Path

BRIEFS = json.loads((Path(__file__).resolve().parents[1] / "s08_positions.json")
                    .read_text(encoding="utf-8"))
RULES = {"CV": True, "PHD_DEGREE": True, "PUBLICATION_LIST": True,
         "TEACHING_CERTIFICATE": False, "RESEARCH_STATEMENT": False, "OTHER": False}


def fetch(api, path):
    response = api("GET", path)
    if response.status_code != 200:
        raise ValueError(f"Cannot read {path} (HTTP {response.status_code}).")
    return response.json()


def preview(api):
    identity = fetch(api, "/_identity")
    if identity.get("database") != "academic_platform_s08" or identity.get("email_enabled") is not False:
        raise ValueError("Check the isolated demo connection and email settings.")
    user = fetch(api, "/users/me")
    if user["role"]["code"] != "SUPER_ADMIN" or user["email"] != "thesis.admin@example.org":
        raise ValueError("Sign in as the synthetic administrator.")
    positions = fetch(api, "/positions/")
    opened = {r["id"] for r in fetch(api, "/position-statuses/") if r["code"] == "OPEN"}
    types = {r["code"]: r for r in fetch(api, "/document-types/") if r["is_active"]}
    missing = RULES.keys() - types.keys()
    if missing:
        raise ValueError("Missing active types: " + ", ".join(sorted(missing)))
    rows = []
    for brief in BRIEFS:
        field = brief["title"]
        matches = [p for p in positions if p["field_of_study"] == field]
        if len(matches) != 1:
            raise ValueError(f"{field} needs exactly one matching position. Found {len(matches)}.")
        position = matches[0]
        if (position["created_by"] != user["id"] or position["position_status_id"] not in opened
                or position["positions_available"] != 1
                or position["title"] != f"Assistant Professor in {field}"
                or position["description"].split() != brief["description"].split()):
            raise ValueError(f"Review the owner, status, vacancy count, title and brief for {field}.")
        pid = position["id"]
        existing = fetch(api, f"/positions/{pid}/required-documents")
        configured = {r["document_type_id"]: r["is_required"] for r in existing}
        if len(configured) != len(existing) or configured.keys() - {types[c]["id"] for c in RULES}:
            raise ValueError(f"Position {pid} has unexpected rules. Review them before continuing.")
        for code, required in RULES.items():
            tid = types[code]["id"]
            if tid in configured and configured[tid] != required:
                raise ValueError(f"Position {pid} has a different rule for {code}. No overwrite.")
            rows.append((pid, field, tid, code, required, tid in configured))
    return rows


def apply_missing(api, reviewed):
    if preview(api) != reviewed:
        raise ValueError("The plan changed. Review the current rules again.")
    for pid, _, tid, code, required, saved in reviewed:
        if saved:
            continue
        response = api("POST", f"/positions/{pid}/required-documents",
                       json={"document_type_id": tid, "is_required": required})
        if response.status_code != 201:
            raise ValueError(f"Stopped at {pid} / {code} (HTTP {response.status_code}).")
    if not all(row[-1] for row in preview(api)):
        raise ValueError("Some rules are still missing.")


def render_documents(st, api, request_error):
    st.subheader("Application document rules")
    st.caption("Required uploads block submission when missing. Uploads alone do not verify a qualification.")
    if not st.checkbox("Preview the three S08 positions", key="s08_preview"):
        return
    try:
        rows = preview(api)
        st.table([{"Position": f"{pid} · {field}", "Document": code,
                   "Rule": "Required" if req else "Optional",
                   "Status": "Saved" if saved else "To add"}
                  for pid, field, _, code, req, saved in rows])
        count = sum(not r[-1] for r in rows)
        if not count:
            st.success("All 18 document rules verified across three positions.")
            return
        st.caption("Each rule saves separately. If interrupted, refresh to check what remains.")
        key = "_".join(f"{r[0]}-{r[2]}" for r in rows if not r[-1])
        if st.button(f"Save {count} missing rules", key="s08_save_" + key, type="primary"):
            apply_missing(api, rows)
            st.rerun()
    except (ValueError, KeyError, request_error) as exc:
        st.error(f"{exc} Refresh the preview before retrying.")
