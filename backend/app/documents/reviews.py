"""A review is one human's finding on one submitted credential-document pair."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.permissions import require_roles
from app.core.database import get_db
from app.documents.evidence import Kind
from app.documents.verification import EvidenceDecision
from app.documents.verification_access import verification_target
from app.users.models import User


router = APIRouter(prefix="/reviews", tags=["Evidence verification"])
ITEM = "/{assignment_id}/{application_id}/{kind}/{credential_id}/{document_id}"
ROLES = frozenset({"CHAIR", "MEMBER", "SECRETARY"})
Id = Annotated[int, Path(gt=0, le=2147483647)]


def target(assignment_id: Id, application_id: Id, kind: Kind, credential_id: Id,
           document_id: Id, db: Session = Depends(get_db),
           reviewer: User = Depends(require_roles("REVIEWER"))):
    scope = dict(assignment_id=assignment_id, application_id=application_id, kind=kind,
                 credential_id=credential_id, document_id=document_id, reviewer_id=reviewer.id)
    item = verification_target(db, **scope, allowed_roles=ROLES)
    if item is None:
        raise HTTPException(404, "Submitted evidence unavailable")
    return scope, item


_HISTORY = text("""
    SELECT version, status, rejection_reason, recorded_at, role_in_committee, reviewer_id
    FROM evidence_reviews
    WHERE assignment_id=:assignment_id AND application_id=:application_id AND kind=:kind
      AND credential_id=:credential_id AND document_id=:document_id AND reviewer_id=:reviewer_id
    ORDER BY version DESC
""")


@router.get(ITEM)
def my_reviews(response: Response, resolved=Depends(target), db: Session = Depends(get_db)):
    scope, item = resolved
    response.headers["Cache-Control"] = "no-store"
    history = [dict(row) for row in db.execute(_HISTORY, scope).mappings()]
    return {"credential": item["credential"], "document": item["document"],
            "captured_at": item["captured_at"], "history": history,
            "version": history[0]["version"] if history else 0,
            "status": history[0]["status"] if history else "PENDING"}


@router.get(ITEM + "/file")
def submitted_file(resolved=Depends(target)):
    _, item = resolved
    return Response(content=item["content"], media_type="application/octet-stream", headers={
        "Content-Disposition": "attachment", "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@router.post(ITEM, status_code=201)
def record_review(decision: EvidenceDecision, response: Response,
                  expected_version: Annotated[int, Query(ge=0, le=2147483646)],
                  resolved=Depends(target), db: Session = Depends(get_db)):
    scope, item = resolved
    membership = item["membership"]
    try:
        # A concurrent request using the same previous version loses the unique
        # insert. No previous row is updated, even when correcting a finding.
        latest = db.execute(_HISTORY, scope).mappings().first()
        if expected_version != (latest["version"] if latest else 0):
            raise HTTPException(409, "Review changed. Reload your history.")
        values = dict(scope, membership_id=membership["membership_id"],
                      role=membership["role_in_committee"], version=expected_version + 1,
                      status=decision.status, reason=decision.rejection_reason)
        saved = db.execute(text("""
            INSERT INTO evidence_reviews
                (application_id, assignment_id, reviewer_id, membership_id, role_in_committee,
                 kind, credential_id, document_id, version, status, rejection_reason)
            VALUES (:application_id, :assignment_id, :reviewer_id, :membership_id, :role,
                    :kind, :credential_id, :document_id, :version, :status, :reason)
            ON CONFLICT ON CONSTRAINT uq_evidence_review_version DO NOTHING
            RETURNING version, status, rejection_reason, recorded_at, role_in_committee, reviewer_id
        """), values).mappings().one_or_none()
        if saved is None:
            raise HTTPException(409, "Review changed. Reload your history.")
        db.commit()
    except Exception:
        db.rollback()
        raise
    response.headers["Cache-Control"] = "no-store"
    return dict(saved)
