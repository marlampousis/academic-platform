from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.profiles.models import AcademicProfile
from app.publications.models import Publication
from app.publications.schemas import normalize_doi, validate_position


def create_publication(db: Session, profile_id: int, publication_data):
    check_profile_doi(db, profile_id, publication_data.doi)
    publication = Publication(
        profile_id=profile_id,
        **publication_data.model_dump()
    )

    db.add(publication)
    db.commit()
    db.refresh(publication)

    return publication


def get_publications_by_profile_id(
    db: Session,
    profile_id: int,
    skip: int = 0,
    limit: int = 20
):
    return (
        db.query(Publication)
        .filter(Publication.profile_id == profile_id)
        .order_by(Publication.publication_year.desc().nullslast())
        .offset(skip)
        .limit(limit)
        .all()
    )


def get_publication_by_id(db: Session, publication_id: int):
    return (
        db.query(Publication)
        .filter(Publication.id == publication_id)
        .first()
    )

def get_publication_by_doi(db: Session, profile_id: int, doi: str, *, exclude_id=None):
    target = normalize_doi(doi)
    if target is None:
        return None
    query = select(Publication.id, Publication.doi).where(
        Publication.profile_id == profile_id, Publication.doi.is_not(None)
    )
    if exclude_id is not None:
        query = query.where(Publication.id != exclude_id)
    for record_id, stored in db.execute(query):
        try:
            existing = normalize_doi(stored)
        except ValueError:
            # Previously accepted free-text values require separate cleanup.
            continue
        if existing == target:
            return db.get(Publication, record_id)
    return None


def check_profile_doi(db, profile_id, doi, *, exclude_id=None):
    if not doi:
        return
    # Serialize writers for the same profile, allowing co-authors to share a DOI.
    db.execute(select(AcademicProfile.id).where(
        AcademicProfile.id == profile_id
    ).with_for_update()).scalar_one()
    if get_publication_by_doi(db, profile_id, doi, exclude_id=exclude_id):
        raise HTTPException(status_code=400, detail="Publication with this DOI already exists")


def update_publication(db: Session, publication: Publication, publication_data):
    update_data = publication_data.model_dump(exclude_unset=True)

    if "doi" in update_data:
        check_profile_doi(db, publication.profile_id, update_data["doi"], exclude_id=publication.id)

    if {"authors", "author_position"} & update_data.keys():
        db.refresh(publication, with_for_update={"of": Publication})
        authors = update_data.get("authors", publication.authors)
        position = update_data.get("author_position", publication.author_position)
        if (authors != publication.authors and publication.author_position is not None
                and "author_position" not in update_data):
            raise HTTPException(422, "Confirm or clear author_position when changing the author list")
        try:
            validate_position(authors, position)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    for field, value in update_data.items():
        setattr(publication, field, value)

    db.commit()
    db.refresh(publication)

    return publication


def delete_publication(db: Session, publication: Publication):
    db.delete(publication)
    db.commit()
