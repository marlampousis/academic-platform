"""Guided attachment of the fixed S08 synthetic PDF kit to a candidate draft."""
import hashlib
import json
from pathlib import Path
import re

HASHES = json.loads(Path(__file__).with_name("s08_hashes.json").read_text())


def read(api, path):
    response = api("GET", path)
    if response.status_code != 200:
        raise ValueError(f"Cannot read {path} (HTTP {response.status_code}).")
    return response.json()


def inspect_draft(api, aid):
    env = read(api, "/_identity")
    if env.get("database") != "academic_platform_s08" or env.get("email_enabled") is not False:
        raise ValueError("Check S08 isolation and email settings.")
    user = read(api, "/users/me")
    match = re.fullmatch(r"thesis\.(c\d{2})@example\.org", user["email"])
    if not match or user["role"]["code"] != "CANDIDATE":
        raise ValueError("Use a synthetic candidate account.")
    code = match[1].upper()
    draft = next((a for a in read(api, "/applications/me")
                  if a["id"] == aid and a["status"] == "DRAFT"), None)
    if not draft:
        raise ValueError("Select your own open draft.")
    pid = draft["position_id"]
    rules = {r["document_type_id"]: r["is_required"]
             for r in read(api, f"/positions/{pid}/required-documents")}
    docs = {d["id"]: d for d in read(api, "/documents/me") if d["user_id"] == user["id"]}
    attached = {a["document_id"] for a in read(api, f"/applications/{aid}/documents")}
    if not attached.issubset(docs):
        raise ValueError("Unknown draft attachment. Check the draft before continuing.")
    rows = {}
    for t in read(api, "/document-types/"):
        tid = t["id"]
        if tid not in rules or not t["is_active"]:
            continue
        name = f"{code}_{t['code']}.pdf"
        ids = [i for i,d in docs.items() if d["document_type_id"] == tid]
        existing = [i for i in ids if docs[i]["file_name"] == name]
        if attached.intersection(ids):
            state = "Attached"
        elif name not in HASHES:
            state = "No kit file"
        elif len(existing) > 1:
            state = "Check duplicates"
        else:
            state = "Attach existing" if existing else "Upload"
        rows[name] = (state, tid, existing, rules[tid], attached.intersection(ids))
    return rows


def save(api, aid, name, data=None):
    rows = inspect_draft(api, aid)
    if name not in rows or name not in HASHES:
        raise ValueError("Unexpected file for this candidate or position.")
    state, tid, existing, _, _ = rows[name]
    if state == "Upload" and data and hashlib.sha256(data).hexdigest() == HASHES[name]:
        response = api("POST", "/documents/upload", data={"document_type_id": str(tid)},
                       files={"file": (name, data, "application/pdf")})
    elif state == "Attach existing" and data is None:
        response = api("POST", f"/applications/{aid}/documents", json={"document_id": existing[0]})
    else:
        raise ValueError("Check the original kit file and refresh the draft.")
    if response.status_code != 201:
        raise ValueError(f"HTTP {response.status_code}. Refresh the draft before retrying.")


def render(st, api, aid):
    import requests
    if not st.checkbox("S08 draft evidence", key=f"kit_{aid}"):
        return
    try:
        rows = inspect_draft(api, aid)
        st.caption("Upload one original kit PDF, then attach it. Attachment alone does not verify a credential.")
        st.table([{"File": n if n in HASHES else n.split("_", 1)[1][:-4],
                   "Required": "Yes" if req else "No", "Status": state}
                  for n,(state, _, _, req, _) in rows.items()])
        render_links(st, api, aid)
        options = [n for n,r in rows.items() if r[0] in ("Upload", "Attach existing")]
        if not options:
            return
        name = st.selectbox("Evidence file", options, key=f"select_{aid}")
        key = f"{aid}_{name}"
        if rows[name][0] == "Upload":
            file = st.file_uploader(name, type=["pdf"], key="file_"+key)
            if file and st.button("Upload PDF", key="upload_"+key):
                if file.name != name:
                    raise ValueError("Choose the exact file shown above.")
                save(api, aid, name, file.getvalue())
                st.rerun()
        elif st.button(f"Attach {name} to draft {aid}", key="attach_"+key):
            save(api, aid, name)
            st.rerun()
    except (ValueError, requests.RequestException) as exc:
        st.error(str(exc) if isinstance(exc, ValueError) else "Connection failed. Reload to check saved data.")


# Each PDF summarizes a collection. The CV stays an application attachment.
COLLECTIONS = (
    ("degrees", "degree", "PHD_DEGREE", "title"),
    ("publications", "publication", "PUBLICATION_LIST", "title"),
    ("teaching_experience", "teaching_experience", "TEACHING_CERTIFICATE", "course_title"),
    ("research_projects", "research_project", "RESEARCH_STATEMENT", "title"),
)


def link_preview(api, aid):
    from s08_demo import cohort

    rows = inspect_draft(api, aid)
    user = read(api, "/users/me")
    person = next((p for p in cohort() if p["email"] == user["email"]), None)
    if not person or "records" not in person:
        raise ValueError("No matching synthetic profile.")
    code = user["email"].split(".")[1].split("@")[0].upper()
    plan = []
    for group, kind, suffix, title in COLLECTIONS:
        expected = person["records"][group]
        if not expected:
            continue
        name = f"{code}_{suffix}.pdf"
        if name not in rows or rows[name][0] != "Attached" or len(rows[name][2]) != 1:
            raise ValueError(f"Attach the original {name} before linking the full kit.")
        doc = rows[name][2][0]
        if doc not in rows[name][4]:
            raise ValueError(f"Check the attached document for {name}.")
        actual = read(api, "/" + group.replace("_", "-") + "/me")
        for record in expected:
            matches = [r for r in actual if all(r.get(k) == v for k,v in record.items())]
            if len(matches) != 1:
                raise ValueError(f"Check changed, missing or duplicate records for {record[title]}.")
            cid = matches[0]["id"]
            path = f"/documents/evidence/{kind}/{cid}"
            linked = read(api, path)
            plan.append((name, record[title], cid, doc, path, doc in linked))
    return plan


def save_links(api, aid, preview):
    if preview != link_preview(api, aid):
        raise ValueError("The plan changed. Reload and review it again.")
    for _, _, _, doc, path, linked in preview:
        if not linked and api("PUT", f"{path}/{doc}").status_code != 204:
            raise ValueError("Linking stopped. Refresh to see which links were saved.")


def render_links(st, api, aid):
    if not st.checkbox("Preview credential links", key=f"links_{aid}"):
        return
    plan = link_preview(api, aid)
    if not plan:
        st.info("No synthetic credentials to link.")
        return
    st.caption("These links change your live profile. The CV stays attached to the draft. "
               "Each link saves separately and still needs human review.")
    st.table([{"File": n, "Record": title, "Record ID": cid, "Document ID": doc,
               "Status": "Linked" if done else "To link"}
              for n, title, cid, doc, _, done in plan])
    missing = sum(not row[-1] for row in plan)
    if not missing:
        st.success(f"All {len(plan)} planned credential links confirmed.")
    elif st.button(f"Save {missing} missing links", key=f"save_{aid}_{hashlib.sha256(repr(plan).encode()).hexdigest()}"):
        save_links(api, aid, plan)
        st.rerun()
