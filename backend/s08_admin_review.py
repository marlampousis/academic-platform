"""Read the submitted S08 kit and audit trail without touching live profiles."""
from base64 import b64encode
from hashlib import sha256
import re

from s08_submission_check import HASHES, TYPES, check_snapshot


def packet(row, events, hashes=HASHES):
    match = re.fullmatch(r"thesis\.(c\d\d)@example\.org", row.email)
    if not match or not row.submitted_at or row.status == "DRAFT":
        raise ValueError("No submitted kit")
    candidate = match[1].upper()
    data = row.evidence
    if (data["schema_version"], data["application_id"], data["position_id"],
            data["profile"]["id"]) != (1, row.id, row.position_id, row.profile_id):
        raise ValueError("Snapshot mismatch")
    if candidate == "C01":
        try:
            check_snapshot(data, row.file_contents, row.id, row.position_id, row.profile_id, hashes)
        except SystemExit as exc:
            raise ValueError("C01 snapshot mismatch") from exc

    docs = {}
    for doc, raw in zip(data["documents"], row.file_contents, strict=True):
        name = doc["file_name"]
        code = doc["document_type_code"]
        if (name != f"{candidate}_{code}.pdf" or doc["id"] in docs
                or len(raw) != doc["size_bytes"] or sha256(raw).hexdigest() != hashes.get(name)):
            raise ValueError("Unexpected kit file")
        docs[doc["id"]] = dict(id=doc["id"], name=name, code=code,
                               content=b64encode(raw).decode("ascii"))
    for group, code in TYPES.items():
        for record in data[group]:
            if any(docs[key]["code"] != code for key in record["document_ids"]):
                raise ValueError("Invalid evidence link")
    path = [("DRAFT", "SUBMITTED", row.user_id)]
    if row.status != "SUBMITTED":
        path.append(("SUBMITTED", "UNDER_REVIEW", row.admin_id))
    if row.status in ("ELIGIBLE", "REJECTED"):
        path.append(("UNDER_REVIEW", row.status, row.admin_id))
    if path[-1][1] != row.status or path != [
            (e["previous_status"], e["new_status"], e["changed_by"]) for e in events]:
        raise ValueError("Unexpected review history")
    return dict(application_id=row.id, position_id=row.position_id, status=row.status,
                records={k: data[k] for k in TYPES}, documents=list(docs.values()), history=events)


def install(app, engine):
    from fastapi import Depends, HTTPException, Response
    from sqlalchemy import text
    from app.auth.permissions import require_roles
    from s08_launch import verify

    @app.get("/admin/applications/{application_id}/s08-evidence")
    def evidence(application_id: int, response: Response,
                 admin=Depends(require_roles("SUPER_ADMIN"))):
        if admin.email != "thesis.admin@example.org" or not admin.is_active:
            raise HTTPException(403, "S08 administrator required")
        response.headers["Cache-Control"] = "no-store"
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            try:
                verify(conn)
            except SystemExit as exc:
                raise HTTPException(409, "Check the S08 database") from exc
            params = {"aid": application_id, "admin": admin.id}
            row = conn.execute(text("""
                SELECT a.id, a.profile_id, a.position_id, a.user_id, a.status, a.submitted_at,
                       u.email, s.evidence, s.file_contents, :admin AS admin_id
                FROM public.applications a JOIN public.users u ON u.id=a.user_id
                JOIN public.submission_snapshots s ON s.application_id=a.id
                WHERE a.id=:aid AND a.submitted_at IS NOT NULL AND a.status <> 'DRAFT'
            """), params).one_or_none()
            if row is None:
                raise HTTPException(404, "No submitted evidence")
            events = conn.execute(text("""
                SELECT previous_status, new_status, changed_by, created_at, comment
                FROM public.application_status_history WHERE application_id=:aid ORDER BY id
            """), params).mappings().all()
            try:
                return packet(row, [dict(event) for event in events])
            except (KeyError, ValueError, TypeError) as exc:
                raise HTTPException(409, "Check the saved kit, record links and review history") from exc
