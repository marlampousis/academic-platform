from sqlalchemy import Column, Integer, String, ForeignKey, CheckConstraint, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import relationship

from app.core.database import Base


class Degree(Base):
    __tablename__ = "degrees"

    id = Column(Integer, primary_key=True, index=True)

    profile_id = Column(
        Integer,
        ForeignKey("academic_profiles.id"),
        nullable=False
    )

    degree_type = Column(String(100), nullable=False)
    title = Column(String(255), nullable=False)
    field_of_study = Column(String(255), nullable=True)
    institution_name = Column(String(255), nullable=False)
    country = Column(String(100), nullable=True)
    start_year = Column(Integer, nullable=True)
    end_year = Column(Integer, nullable=True)

    # Self-declared status is separate from institutional verification.
    degree_status = Column(String(30), nullable=False, server_default="UNKNOWN")
    thesis_title = Column(String(500))
    thesis_abstract = Column(Text)
    thesis_keywords = Column(ARRAY(Text))

    __table_args__ = (
        CheckConstraint("degree_status IN ('UNKNOWN', 'IN_PROGRESS', 'COMPLETED')", name="ck_degrees_status"),
        CheckConstraint("thesis_title IS NULL OR length(btrim(thesis_title)) > 0", name="ck_degrees_thesis_title"),
        CheckConstraint("thesis_abstract IS NULL OR length(btrim(thesis_abstract)) BETWEEN 1 AND 20000", name="ck_degrees_thesis_abstract"),
        CheckConstraint("thesis_keywords IS NULL OR (array_ndims(thesis_keywords) = 1 AND cardinality(thesis_keywords) BETWEEN 1 AND 30 AND array_position(thesis_keywords, NULL) IS NULL)", name="ck_degrees_thesis_keywords"),
    )

    profile = relationship("AcademicProfile")
