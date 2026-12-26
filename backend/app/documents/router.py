import os
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.users.models import User
from app.users.router import get_current_user
from app.profiles.service import get_profile_by_user_id

from app.documents.reviews import router as reviews_router
from app.documents.evidence import router as evidence_router
from app.documents.file_limits import EvidenceTooLarge, UPLOAD_DIR, read_limited
from app.documents.models import DOCX_MIME
from app.documents.schemas import DocumentRead, DocumentTextRead
from app.documents.service import (
    create_document,
    get_documents_by_user_id,
    get_document_by_id,
    update_document_extracted_text,
)
from app.documents.utils.text_extraction import extract_text_from_document

from app.document_types.models import DocumentType

router = APIRouter(
    prefix="/documents",
    tags=["Documents"]
)


router.include_router(evidence_router)
router.include_router(reviews_router)


ALLOWED_FILE_TYPES = {
    "application/pdf": ".pdf",
    DOCX_MIME: ".docx"
}


@router.post(
    "/upload",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED
)
def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    document_type_id: Annotated[int | None, Form(gt=0, le=2147483647)] = None,
):
    if file.content_type not in ALLOWED_FILE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF and DOCX files are allowed"
        )

    name = (file.filename or "").strip()
    if not name or len(name) > 255 or "\x00" in name:
        raise HTTPException(422, "Invalid file name")

    # Older clients omit the form field when uploading a CV.
    selector = (DocumentType.code == "CV" if document_type_id is None
                else DocumentType.id == document_type_id)
    kind = db.query(DocumentType).filter(selector, DocumentType.is_active.is_(True)).first()
    if kind is None:
        if document_type_id is None:
            raise HTTPException(503, "No active CV document type is configured")
        raise HTTPException(422, "Unknown or inactive document type")

    profile = get_profile_by_user_id(db, current_user.id)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    path = Path(UPLOAD_DIR) / f"{uuid4()}{ALLOWED_FILE_TYPES[file.content_type]}"
    created = False
    try:
        with path.open("xb") as buffer:
            created = True
            try:
                buffer.write(read_limited(file.file))
            except EvidenceTooLarge as exc:
                raise HTTPException(413, "File exceeds 20 MiB") from exc
            if not buffer.tell():
                raise HTTPException(422, "Empty file")

        return create_document(
            db=db,
            user_id=current_user.id,
            profile_id=profile.id if profile else None,
            file_name=name,
            file_path=str(path),
            file_type=file.content_type,
            document_type_id=kind.id,
        )
    except Exception:
        try:
            db.rollback()
        finally:
            if created:
                path.unlink(missing_ok=True)
        raise


@router.get("/me", response_model=list[DocumentRead])
def read_my_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    return get_documents_by_user_id(db, current_user.id)

@router.post(
    "/{document_id}/extract-text",
    response_model=DocumentTextRead
)
def extract_document_text(
    document_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    document = get_document_by_id(db, document_id)

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )

    if document.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not allowed to access this document"
        )

    try:
        extracted_text = extract_text_from_document(
            document.file_path,
            document.file_type
        )

    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Text extraction failed"
        )

    return update_document_extracted_text(
        db,
        document,
        extracted_text
    )
