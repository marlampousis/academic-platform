"""Read the roster and review versions in one PostgreSQL statement."""
from sqlalchemy import text

from app.ai.services.assessment_evidence import assessment_evidence
from app.ai.services.committee_matching_access_service import CommitteeMatchingAccessDenied
from app.ai.services.submitted_candidate import SubmittedEvidenceUnavailable
from app.applications.models import SubmissionSnapshot


def load_assessment_evidence(db, *, access, allowed):
    snapshot = db.get(SubmissionSnapshot, access.application_id)
    if snapshot is None:
        raise SubmittedEvidenceUnavailable()
    rows = db.execute(text("""
        SELECT m.id AS membership_id, m.user_id, m.role_in_committee,
               e.id AS review_id, e.kind, e.credential_id, e.document_id, e.version, e.status
        FROM committee_applications ca
        JOIN applications a ON a.id=ca.application_id
        JOIN evaluation_committees c ON c.id=ca.committee_id AND c.position_id=a.position_id
        JOIN committee_members m ON m.committee_id=c.id AND m.is_active
        JOIN users u ON u.id=m.user_id AND u.is_active AND u.id<>a.user_id
        JOIN roles r ON r.id=u.role_id AND r.code='REVIEWER'
        LEFT JOIN evidence_reviews e ON e.membership_id=m.id AND e.reviewer_id=m.user_id
            AND e.assignment_id=ca.id AND e.application_id=a.id
        WHERE ca.id=:assignment AND a.id=:app AND c.id=:committee
          AND ca.status='IN_EVALUATION' AND c.status='ACTIVE' AND a.status='ELIGIBLE'
          AND m.role_in_committee IN ('CHAIR','MEMBER','SECRETARY')
          AND NOT EXISTS (SELECT 1 FROM evaluation_results er
                          WHERE er.committee_application_id=ca.id AND er.decision<>'PENDING')
    """), dict(assignment=access.assignment_id, app=access.application_id,
               committee=access.committee_id)).mappings().all()
    if not any(row["user_id"] == access.reviewer_id and row["role_in_committee"] in
               ("CHAIR", "MEMBER") for row in rows):
        raise CommitteeMatchingAccessDenied()
    return assessment_evidence(snapshot.evidence, allowed, rows)
