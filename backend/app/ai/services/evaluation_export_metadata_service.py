
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.applications.models import Application
from app.academic_positions.models import AcademicPosition
from app.institutions.models import Institution
from app.departments.models import Department
from app.evaluation_committees.models import EvaluationCommittee
from app.users.models import User

from app.ai.services.committee_matching_access_service import (
    CommitteeMatchingAccess,
)

from app.ai.services.evaluation_draft_retrieval_service import (
    EvaluationDraftInvalid,
)


@dataclass(frozen=True)
class EvaluationExportMetadata:

    candidate_user_id: int
    candidate_full_name: str

    position_id: int
    position_title: str
    field_of_study: str

    institution_id: int
    institution_name: str

    department_id: int
    department_name: str

    committee_id: int
    committee_name: str

    reviewer_id: int
    reviewer_full_name: str


def full_name(user: User) -> str:

    name = " ".join(
        part.strip()
        for part in (
            user.first_name or "",
            user.last_name or "",
        )
        if part.strip()
    )

    if not name:

        raise EvaluationDraftInvalid(
            "Academic export user name is missing"
        )

    return name


def required_text(value, label):

    if not isinstance(value, str) or not value.strip():

        raise EvaluationDraftInvalid(
            f"Missing export metadata: {label}"
        )

    return value.strip()


def load_evaluation_export_metadata(
    db: Session,
    *,
    access: CommitteeMatchingAccess,
) -> EvaluationExportMetadata:
    """
    Retrieve descriptive academic metadata after
    committee authorization.

    All identifiers originate from trusted backend
    authorization and database records.

    No AI calls or database writes.
    """

    application = db.get(
        Application,
        access.application_id,
    )

    if (
        application is None
        or application.user_id
        != access.candidate_user_id
    ):

        raise EvaluationDraftInvalid(
            "Export application identity mismatch"
        )

    committee = db.get(
        EvaluationCommittee,
        access.committee_id,
    )

    if (
        committee is None
        or committee.position_id
        != application.position_id
    ):

        raise EvaluationDraftInvalid(
            "Export committee identity mismatch"
        )

    candidate = db.get(
        User,
        access.candidate_user_id,
    )

    reviewer = db.get(
        User,
        access.reviewer_id,
    )

    if candidate is None or reviewer is None:

        raise EvaluationDraftInvalid(
            "Export user information is unavailable"
        )

    position = db.get(
        AcademicPosition,
        application.position_id,
    )

    if position is None:

        raise EvaluationDraftInvalid(
            "Academic position is unavailable"
        )

    institution = db.get(
        Institution,
        position.institution_id,
    )

    department = db.get(
        Department,
        position.department_id,
    )

    if (
        institution is None
        or department is None
    ):

        raise EvaluationDraftInvalid(
            "Academic institution or department "
            "is unavailable"
        )

    if (
        department.institution_id
        != institution.id
    ):

        raise EvaluationDraftInvalid(
            "Department and institution mismatch"
        )

    institution_name = required_text(
        institution.name_el,
        "institution name",
    )

    department_name = required_text(
        department.name_el,
        "department name",
    )

    return EvaluationExportMetadata(
        candidate_user_id=candidate.id,

        candidate_full_name=full_name(
            candidate
        ),

        position_id=position.id,

        position_title=required_text(
            position.title,
            "position title",
        ),

        field_of_study=required_text(
            position.field_of_study,
            "field of study",
        ),

        institution_id=institution.id,

        institution_name=institution_name,

        department_id=department.id,

        department_name=department_name,

        committee_id=committee.id,

        committee_name=required_text(
            committee.name,
            "committee name",
        ),

        reviewer_id=reviewer.id,

        reviewer_full_name=full_name(
            reviewer
        ),
    )
