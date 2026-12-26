"""Stage immutable evidence inside the caller's submission transaction.

This internal helper does not validate the application deadline or commit.
The submission handler must validate, change status and commit in the same
transaction. Do not expose this as a separate save operation.
"""
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application_documents.models import ApplicationDocument
from app.applications.evidence_snapshot import collect_draft_evidence
from app.applications.models import Application, SubmissionSnapshot
from app.documents.models import Document
from app.documents.file_limits import MAX_SNAPSHOT_BYTES, read_limited


def stage_snapshot(db: Session, *, application_id: int, owner_id: int, upload_dir: Path):
    draft = db.execute(select(Application.id).where(
        Application.id == application_id, Application.user_id == owner_id,
        Application.status == "DRAFT", Application.submitted_at.is_(None)
    ).with_for_update()).scalar_one_or_none()
    if draft is None:
        raise ValueError("No accessible draft")

    # Lock attachment rows before reading metadata. The parent lock also
    # excludes new attachment FK checks until the transaction completes.
    files = db.execute(
        select(Document.id, Document.file_path)
        .select_from(ApplicationDocument)
        .join(Document, Document.id == ApplicationDocument.document_id)
        .where(ApplicationDocument.application_id == draft)
        .order_by(Document.id).with_for_update(read=True)
    ).all()
    evidence = collect_draft_evidence(db, application_id=draft, owner_id=owner_id)
    if [row.id for row in files] != [item["id"] for item in evidence["documents"]]:
        raise ValueError("Attachment set changed")

    contents = []
    remaining = MAX_SNAPSHOT_BYTES
    for row, item in zip(files, evidence["documents"]):
        path = Path(row.file_path)
        if path.is_symlink() or path.resolve().parent != upload_dir.resolve() or not path.is_file():
            raise ValueError("Attachment unavailable")
        with path.open("rb") as stream:
            data = read_limited(stream, remaining)
        remaining -= len(data)
        if not data:
            raise ValueError("Empty attachment")
        item["size_bytes"] = len(data)
        contents.append(data)

    record = SubmissionSnapshot(application_id=draft, evidence=evidence, file_contents=contents)
    db.add(record)
    db.flush()
    return record
