"""Assignment-level precondition for future evidence decisions.

Call inside the decision transaction with the authenticated user ID and a
server-side role policy. Also check the specific submitted evidence version
before writing. This function never grants access to the live profile.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.documents.submitted_evidence import select_link


def eligible_membership(db: Session, *, reviewer_id: int, assignment_id: int,
                        application_id: int, allowed_roles: frozenset[str]):
    """Return membership and authority for audit, or None. Caller owns commit."""
    if not allowed_roles:
        return None
    row = db.execute(text("""
        SELECT m.id AS membership_id, m.role_in_committee, m.committee_id
        FROM committee_applications AS ca
        JOIN applications AS a ON a.id = ca.application_id
        JOIN evaluation_committees AS c ON c.id = ca.committee_id
            AND c.position_id = a.position_id
        JOIN committee_members AS m ON m.committee_id = c.id
        JOIN users AS u ON u.id = m.user_id
        JOIN roles AS r ON r.id = u.role_id
        WHERE ca.id = :assignment AND a.id = :application
          AND ca.status = 'IN_EVALUATION' AND c.status = 'ACTIVE'
          AND a.status = 'ELIGIBLE' AND a.submitted_at IS NOT NULL
          AND u.id = :reviewer AND u.id <> a.user_id
          AND u.is_active AND m.is_active AND r.code = 'REVIEWER'
          AND NOT EXISTS (
              SELECT 1 FROM evaluation_results AS er
              WHERE er.committee_application_id = ca.id AND er.decision <> 'PENDING'
          )
        FOR SHARE OF ca, a, c, m, u, r
    """), dict(assignment=assignment_id, application=application_id,
               reviewer=reviewer_id)).mappings().one_or_none()
    if row is None or row["role_in_committee"] not in allowed_roles:
        return None
    return dict(row)


def verification_target(db: Session, *, reviewer_id: int, assignment_id: int,
                        application_id: int, allowed_roles: frozenset[str],
                        kind: str, credential_id: int, document_id: int):
    """Internal read only. The caller supplies authenticated identity and server policy."""
    membership = eligible_membership(
        db, reviewer_id=reviewer_id, assignment_id=assignment_id,
        application_id=application_id, allowed_roles=allowed_roles,
    )
    if membership is None:
        return None

    # Recheck finality after acquiring the assignment lock. The initial query
    # may have waited for a concurrent decision to commit.
    row = db.execute(text("""
        SELECT s.evidence, s.captured_at
        FROM submission_snapshots s
        JOIN applications a ON a.id = s.application_id
        WHERE s.application_id = :app
          AND s.evidence->'profile'->'id' = to_jsonb(a.profile_id)
          AND s.evidence->'position_id' = to_jsonb(a.position_id)
          AND NOT EXISTS (
              SELECT 1 FROM evaluation_results
              WHERE committee_application_id = :assignment AND decision <> 'PENDING'
          )
    """), {"app": application_id, "assignment": assignment_id}).one_or_none()
    if row is None:
        return None
    link = select_link(row.evidence, application_id=application_id, kind=kind,
                       credential_id=credential_id, document_id=document_id)
    if link is None:
        return None
    credential, document, index = link
    content = db.execute(text("""
        SELECT file_contents[CAST(:idx AS integer)]
        FROM submission_snapshots WHERE application_id = :app
    """), {"idx": index, "app": application_id}).scalar_one_or_none()
    if not content or len(content) != document.get("size_bytes"):
        return None
    return {
        "assignment_id": assignment_id, "application_id": application_id,
        "reviewer_id": reviewer_id, "membership": membership,
        "captured_at": row.captured_at, "kind": kind,
        "credential": credential, "document": document, "content": bytes(content),
    }
