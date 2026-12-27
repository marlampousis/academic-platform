from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy.orm import Session

from app.auth.permissions import require_roles
from app.committee_applications.service import (
    get_committee_application_by_id,
)
from app.core.database import get_db
from app.evaluation_committees.service import (
    get_evaluation_committee_by_id,
)
from app.evaluation_results.schemas import (
    EvaluationDecisionUpdate,
    EvaluationResultRead,
    RankingItemRead,
)
from app.evaluation_results.service import (
    generate_committee_ranking,
    get_committee_ranking,
    get_evaluation_result_by_assignment,
    set_final_decision,
)
from app.users.models import User

from app.applications.service import get_application_by_id
from app.notifications.service import (
    notify_evaluation_completed,
    notify_final_decision
)

from app.email.service import send_email
from app.email.templates import evaluation_completed_email
from app.email.templates import final_decision_email

router = APIRouter(
    prefix="/evaluation-committees",
    tags=["Evaluation Results"],
)

@router.post(
    "/{committee_id}/ranking/generate",
    response_model=list[RankingItemRead],
)
def generate_ranking(
    committee_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(
        require_roles(
            "SUPER_ADMIN"
        )
    ),
):
    committee = get_evaluation_committee_by_id(
        db,
        committee_id,
    )

    if not committee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation committee not found",
        )

    pending_emails = []
    try:
        ranked_results = generate_committee_ranking(
            db=db, committee_id=committee_id, commit=False,
        )
        if not ranked_results:
            raise HTTPException(
                status_code=400,
                detail="No applications with submitted evaluation reports are available",
            )

        response = []
        for assignment, result in ranked_results:
            notice = notify_evaluation_completed(
                db=db, user_id=current_admin.id,
                application_id=assignment.application_id,
                assignment_id=assignment.id, commit=False,
            )
            if notice is not None and current_admin.email:
                pending_emails.append((current_admin.email, assignment.application_id))
            response.append(RankingItemRead(
                committee_application_id=assignment.id,
                application_id=assignment.application_id,
                final_score=result.final_score,
                rank_position=result.rank_position,
                decision=result.decision,
            ))
        db.commit()
    except Exception:
        db.rollback()
        raise

    for recipient, application_id in pending_emails:
        subject, body = evaluation_completed_email(application_id)
        send_email(recipient=recipient, subject=subject, body=body)
    return response


@router.get(
    "/{committee_id}/ranking",
    response_model=list[RankingItemRead],
)

def read_ranking(
    committee_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(
        require_roles("SUPER_ADMIN")
    ),
):
    committee = get_evaluation_committee_by_id(
        db,
        committee_id,
    )

    if not committee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation committee not found",
        )

    ranked_results = get_committee_ranking(
        db=db,
        committee_id=committee_id,
    )

    return [
        RankingItemRead(
            committee_application_id=assignment.id,
            application_id=assignment.application_id,
            final_score=result.final_score,
            rank_position=result.rank_position,
            decision=result.decision,
        )
        for assignment, result in ranked_results
    ]

        
@router.get(
    "/{committee_id}/applications/"
    "{assignment_id}/result",
    response_model=EvaluationResultRead,
)
def read_application_result(
    committee_id: int,
    assignment_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(
        require_roles(
            "SUPER_ADMIN"
        )
    ),
):
    assignment = get_committee_application_by_id(
        db,
        assignment_id,
    )

    if (
        not assignment
        or assignment.committee_id != committee_id
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Committee application not found",
        )

    result = get_evaluation_result_by_assignment(
        db,
        assignment.id,
    )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation result not found",
        )

    return result

@router.put(
    "/{committee_id}/applications/"
    "{assignment_id}/result/decision",
    response_model=EvaluationResultRead,
)
def update_final_decision(
    committee_id: int,
    assignment_id: int,
    decision_data: EvaluationDecisionUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(
        require_roles(
            "SUPER_ADMIN"
        )
    ),
):
    assignment = get_committee_application_by_id(
        db,
        assignment_id,
    )

    if (
        not assignment
        or assignment.committee_id != committee_id
        or assignment.status == "CANCELLED"
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Committee application not found",
        )

    result = get_evaluation_result_by_assignment(
        db,
        assignment.id,
    )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "Generate the committee ranking "
                "before setting a final decision"
            ),
        )

    try:
        updated_result = set_final_decision(
            db=db,
            result=result,
            decision=decision_data.decision,
            final_comment=decision_data.final_comment,
            decided_by=current_admin.id,
            decision_reference=decision_data.decision_reference,
            commit=False,
        )
        application = get_application_by_id(db, assignment.application_id)
        if application is None:
            raise HTTPException(status_code=404, detail="Application not found")
        notify_final_decision(
            db=db,
            user_id=application.user_id,
            application_id=application.id,
            decision=updated_result.decision,
            commit=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    if application.user.email:
        subject, body = final_decision_email(application.id, updated_result.decision)
        send_email(recipient=application.user.email, subject=subject, body=body)

    return updated_result
