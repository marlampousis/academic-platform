from sqlalchemy import Column, Integer, String, Text, ForeignKey, Boolean, CheckConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship

from app.core.database import Base


class Publication(Base):
    __tablename__ = "publications"

    id = Column(Integer, primary_key=True, index=True)

    profile_id = Column(
        Integer,
        ForeignKey("academic_profiles.id"),
        nullable=False
    )

    title = Column(String(500), nullable=False)
    abstract = Column(Text, nullable=True)

    publication_type = Column(String(100), nullable=True)
    publication_year = Column(Integer, nullable=True)

    doi = Column(String(255), nullable=True)
    journal_name = Column(String(255), nullable=True)
    conference_name = Column(String(255), nullable=True)
    publisher = Column(String(255), nullable=True)

    citation_count = Column(Integer, nullable=True, default=0)

    openalex_id = Column(String(255), nullable=True)
    orcid_work_id = Column(String(255), nullable=True)

    publication_status = Column(String(30), nullable=False, server_default="UNKNOWN")
    authors = Column(ARRAY(Text))
    author_position = Column(Integer)
    is_corresponding_author = Column(Boolean)
    keywords = Column(ARRAY(Text))
    peer_reviewed = Column(Boolean)

    __table_args__ = (
        CheckConstraint("publication_status IN ('UNKNOWN', 'SUBMITTED', 'PREPRINT', 'ACCEPTED', 'PUBLISHED', 'RETRACTED')", name="ck_publications_status"),
        CheckConstraint("author_position IS NULL OR (authors IS NOT NULL AND author_position BETWEEN 1 AND cardinality(authors))", name="ck_publications_author_position"),
        CheckConstraint("authors IS NULL OR (array_ndims(authors) = 1 AND cardinality(authors) > 0 AND array_position(authors, NULL) IS NULL)", name="ck_publications_authors"),
        CheckConstraint("keywords IS NULL OR (array_ndims(keywords) = 1 AND cardinality(keywords) BETWEEN 1 AND 30 AND array_position(keywords, NULL) IS NULL)", name="ck_publications_keywords"),
    )

    profile = relationship("AcademicProfile")
