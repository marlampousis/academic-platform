"""Committee-only evidence context. No identity, reason or file bytes in output."""
from sqlalchemy import text

from app.ai.services.evidence_summary import summarize_link
from app.documents.verification_access import verification_target


def link_summary(db, *, reviewer_id, assignment_id, application_id, kind, credential_id, document_id):
    target = verification_target(
        db, reviewer_id=reviewer_id, assignment_id=assignment_id, application_id=application_id,
        kind=kind, credential_id=credential_id, document_id=document_id,
        allowed_roles=frozenset({"CHAIR", "MEMBER", "SECRETARY"}),
    )
    if target is None:
        return None
    statuses = db.execute(text("""
        SELECT latest.status
        FROM committee_members m
        JOIN users u ON u.id=m.user_id AND u.is_active
        JOIN roles r ON r.id=u.role_id AND r.code='REVIEWER'
        JOIN committee_applications ca ON ca.committee_id=m.committee_id
        JOIN applications a ON a.id=ca.application_id AND a.user_id<>u.id
        LEFT JOIN LATERAL (
            SELECT e.status FROM evidence_reviews e
            WHERE e.assignment_id=ca.id AND e.application_id=a.id
              AND e.kind=:kind AND e.credential_id=:credential AND e.document_id=:document
              AND e.reviewer_id=m.user_id AND e.membership_id=m.id
            ORDER BY e.version DESC LIMIT 1
        ) latest ON TRUE
        WHERE ca.id=:assignment AND a.id=:app AND m.is_active
          AND m.role_in_committee IN ('CHAIR','MEMBER','SECRETARY')
    """), dict(assignment=assignment_id, app=application_id, kind=kind,
               credential=credential_id, document=document_id)).scalars().all()
    return dict(kind=kind, credential_id=credential_id, document_id=document_id,
                status=summarize_link(document_id, statuses))
