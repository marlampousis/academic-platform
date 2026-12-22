from sqlalchemy import Column, Integer, String, ForeignKey, Boolean, DateTime, func, true

from sqlalchemy.orm import relationship
from sqlalchemy.schema import FetchedValue

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    first_name = Column(String(100), nullable=False)

    last_name = Column(String(100), nullable=False)

    email = Column(String(255), unique=True, nullable=False)

    hashed_password = Column(String(255), nullable=False)

    role_id = Column(Integer, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False, index=True)

    is_active = Column(Boolean, nullable=False, server_default=true())
    # Historical accounts have unknown creation and modification dates.
    created_at = Column(DateTime(timezone=True), nullable=True, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=True, server_default=func.now(),
                        server_onupdate=FetchedValue())
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    role = relationship(
        "Role",
        back_populates="users",
    )
    application_status_changes = relationship(
        "ApplicationStatusHistory",
        back_populates="changed_by_user",
    )
    
    committee_memberships = relationship(
        "CommitteeMember",
        back_populates="user",
    )
    
    assigned_committee_applications = relationship(
        "CommitteeApplication",
        back_populates="assigner",
    )
    
    created_evaluation_criteria = relationship(
        "EvaluationCriterion",
        back_populates="creator",
    )
    
    evaluation_scores = relationship(
        "EvaluationScore",
        back_populates="reviewer",
    )
    
    evaluation_reports = relationship(
        "EvaluationReport",
        back_populates="reviewer",
    )
    
    evaluation_decisions = relationship(
        "EvaluationResult",
        back_populates="decision_maker",
    )
    
    notifications = relationship(
        "Notification",
        back_populates="user",
        cascade="all, delete-orphan",
    )