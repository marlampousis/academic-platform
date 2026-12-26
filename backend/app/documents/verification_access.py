"""Assignment-level precondition for future evidence decisions.

Call inside the decision transaction with the authenticated user ID and a
server-side role policy. Also check the specific submitted evidence version
before writing. This function never grants access to the live profile.
"""
from sqlalchemy import text
from sqlalchemy.orm import Session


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
