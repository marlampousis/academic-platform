"""Read-only S08 reviewer access to the assigned submission, independent of AI."""
from s08_admin_review import packet
from s08_submission_check import HASHES

ACCESS = """
SELECT a.id, a.position_id, a.profile_id, a.user_id, a.status, a.submitted_at,
       u.email, m.role_in_committee, ca.status AS assignment_status,
       p.description, admin.id AS admin_id
FROM public.committee_applications ca
JOIN public.evaluation_committees c ON c.id=ca.committee_id
JOIN public.committee_members m ON m.committee_id=c.id AND m.user_id=:uid
JOIN public.users r ON r.id=m.user_id AND r.is_active
JOIN public.roles role_row ON role_row.id=r.role_id AND role_row.code='REVIEWER'
JOIN public.applications a ON a.id=ca.application_id AND a.position_id=c.position_id
JOIN public.academic_positions p ON p.id=a.position_id
JOIN public.users u ON u.id=a.user_id
JOIN public.users admin ON admin.email='thesis.admin@example.org'
WHERE ca.id=:sid AND c.id=:cid AND m.is_active AND r.id<>a.user_id
  AND m.role_in_committee IN ('CHAIR','MEMBER','SECRETARY')
  AND c.status='ACTIVE' AND ca.status='IN_EVALUATION'
  AND a.status='ELIGIBLE' AND a.submitted_at IS NOT NULL
"""


def reviewer_packet(row, snapshot, events, hashes=HASHES):
    from types import SimpleNamespace
    result = packet(SimpleNamespace(**row, **snapshot), events, hashes)
    result.pop("history")
    if not result["documents"] or any(
        not record["document_ids"] for group in result["records"].values() for record in group
    ):
        raise ValueError("Missing linked evidence")
    result.update(description=row["description"], role=row["role_in_committee"])
    return result


def install(app, engine):
    from fastapi import Depends, HTTPException, Response
    from sqlalchemy import text
    from app.auth.permissions import require_roles
    from s08_launch import verify

    @app.get("/reviewer/committees/{cid}/assignments/{sid}/s08-evidence")
    def evidence(cid: int, sid: int, response: Response,
                 user=Depends(require_roles("REVIEWER"))):
        response.headers["Cache-Control"] = "no-store"
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
            try:
                verify(conn)
            except SystemExit as exc:
                raise HTTPException(409, "Check the S08 database") from exc
            params = dict(cid=cid, sid=sid, uid=user.id)
            row = conn.execute(text(ACCESS), params).mappings().one_or_none()
            if row is None:
                raise HTTPException(404, "Assignment unavailable")
            params["aid"] = row["id"]
            snapshot = conn.execute(text("""
                SELECT evidence, file_contents FROM public.submission_snapshots
                WHERE application_id=:aid
            """), params).mappings().one_or_none()
            if snapshot is None:
                raise HTTPException(409, "Missing submission snapshot")
            events = conn.execute(text("""
                SELECT previous_status, new_status, changed_by
                FROM public.application_status_history WHERE application_id=:aid ORDER BY id
            """), params).mappings().all()
            try:
                result = reviewer_packet(row, snapshot, events)
            except (TypeError, KeyError, ValueError) as exc:
                raise HTTPException(409, "Check submission files, links and history") from exc
            if result["role"] in ("CHAIR", "MEMBER"):
                result["draft_ids"] = conn.execute(text("""
                    SELECT f.id FROM public.ai_artifacts f JOIN public.ai_runs run ON run.id=f.run_id
                    WHERE f.application_id=:aid AND f.committee_assignment_id=:sid
                      AND f.artifact_type='EVALUATION_DRAFT' AND run.status='SUCCEEDED'
                      AND run.task_type='EVALUATION_DRAFT' AND run.user_id=f.owner_user_id
                    ORDER BY f.id DESC
                """), params).scalars().all()
            return result
