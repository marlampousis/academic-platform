"""Owner-only links for live profile records. No committee or AI decisions here."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from sqlalchemy import or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.degrees.models import Degree
from app.documents.models import CredentialDocument as Link, Document
from app.profiles.models import AcademicProfile
from app.publications.models import Publication
from app.research_projects.models import ResearchProject
from app.teaching_experience.models import TeachingExperience
from app.users.models import User
from app.users.router import get_current_user


router = APIRouter(prefix="/evidence")
Kind = Literal["degree", "publication", "research_project", "teaching_experience"]
Id = Annotated[int, Path(gt=0, le=2147483647)]
TARGETS = {
    "degree": (Degree, Link.degree_id),
    "publication": (Publication, Link.publication_id),
    "research_project": (ResearchProject, Link.research_project_id),
    "teaching_experience": (TeachingExperience, Link.teaching_experience_id),
}


def owned_target(kind: Kind, credential_id: Id, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    model, column = TARGETS[kind]
    row = (db.query(model.profile_id)
           .join(AcademicProfile, AcademicProfile.id == model.profile_id)
           .filter(model.id == credential_id, AcademicProfile.user_id == user.id)
           .with_for_update(read=True).first())
    if row is None:
        raise HTTPException(404, "Credential not found")
    return column, credential_id, user.id, row[0]


def owned_document(document_id: Id, target=Depends(owned_target), db: Session = Depends(get_db)):
    _, _, uid, profile = target
    # Uploads made before profile creation may have a NULL profile_id.
    row = (db.query(Document.id)
           .filter(Document.id == document_id, Document.user_id == uid,
                   or_(Document.profile_id.is_(None), Document.profile_id == profile))
           .with_for_update(read=True).first())
    if row is None:
        raise HTTPException(404, "Document not found")
    return target


@router.get("/{kind}/{credential_id}", response_model=list[int])
def list_links(target=Depends(owned_target), db: Session = Depends(get_db)):
    column, key, uid, profile = target
    rows = (db.query(Link.document_id).join(Document, Link.document_id == Document.id)
            .filter(column == key, Document.user_id == uid,
                    or_(Document.profile_id.is_(None), Document.profile_id == profile))
            .order_by(Link.document_id).all())
    return [row[0] for row in rows]


@router.put("/{kind}/{credential_id}/{document_id}", status_code=204)
def link(document_id: Id, target=Depends(owned_document), db: Session = Depends(get_db)):
    column, key, _, _ = target
    stmt = insert(Link.__table__).values({column.key: key, "document_id": document_id})
    db.execute(stmt.on_conflict_do_nothing(index_elements=[column.key, "document_id"]))
    db.commit()
    return Response(status_code=204)


@router.delete("/{kind}/{credential_id}/{document_id}", status_code=204)
def unlink(document_id: Id, target=Depends(owned_document), db: Session = Depends(get_db)):
    column, key, _, _ = target
    db.query(Link).filter(column == key, Link.document_id == document_id).delete(
        synchronize_session=False
    )
    db.commit()
    return Response(status_code=204)
