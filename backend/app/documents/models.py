from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import relationship

from app.core.database import Base


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class DocumentMime(TypeDecorator):
    """Keep the public DOCX MIME value compatible with the legacy VARCHAR(50)."""

    impl = String(50)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return "docx" if value == DOCX_MIME else value

    def process_result_value(self, value, dialect):
        return DOCX_MIME if value == "docx" else value


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    profile_id = Column(Integer, ForeignKey("academic_profiles.id"), nullable=True)

    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(DocumentMime(), nullable=False)

    document_type_id = Column(Integer, ForeignKey("document_types.id"), nullable=False,)
    upload_status = Column(String(50), nullable=False, default="UPLOADED")

    extracted_text = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User")
    profile = relationship("AcademicProfile")
    document_type = relationship("DocumentType")
