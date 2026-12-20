
from app.ai.models import AIRun, AIArtifact

from app.ai.schemas.matching import (
    PositionRequirements,
    AcademicMatchingDraft,
)

from app.ai.schemas.evaluation_draft import (
    AcademicEvaluationDraft,
)

from app.ai.schemas.evaluation_draft_review import (
    EvaluationCriterionEditRequest,
)

from contextlib import contextmanager
from datetime import date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, insert, delete

from app.core.database import Base
import app.core.model_registry

from db_setup import (
    TestSessionLocal,
    verify_test_database,
)

def create_ai_artifacts(
    db,
    *,
    candidate_id,
    reviewer_id,
    application_id,
    position_id,
    profile_id,
    committee_id,
    assignment_id,
    criterion_id,
):
    """Create deterministic synthetic AI artifacts."""

    requirements = PositionRequirements.model_validate({
        "position_id": position_id,
        "position_title": "Synthetic Research Position",
        "requirements": [
            {
                "requirement_id": "REQ-1",
                "category": "RESEARCH",
                "priority": "REQUIRED",
                "description": "Research experience",
                "source_excerpt": "Research experience",
            }
        ],
    })

    matching = AcademicMatchingDraft.model_validate({
        "application_id": application_id,
        "position_id": position_id,
        "profile_id": profile_id,
        "matches": [
            {
                "requirement_id": "REQ-1",
                "finding": "INSUFFICIENT_EVIDENCE",
                "explanation": (
                    "Independent research evidence "
                    "is not available."
                ),
                "evidence": [],
                "uncertainty": (
                    "Research experience is unverified."
                ),
            }
        ],
        "summary": "Human verification is required.",
        "requires_human_review": True,
    })

    matching_run = AIRun(
        user_id=candidate_id,
        task_type="ACADEMIC_MATCHING",
        provider="synthetic",
        model_name="s06-concurrency-fixture",
        status="SUCCEEDED",
        latency_ms=0,
    )

    db.add(matching_run)
    db.flush()

    matching_artifact = AIArtifact(
        run_id=matching_run.id,
        owner_user_id=candidate_id,
        application_id=application_id,
        artifact_type="ACADEMIC_MATCHING",
        status="REVIEW_REQUIRED",
        version=1,
        payload_json={
            "position_requirements": (
                requirements.model_dump(mode="json")
            ),
            "matching_draft": (
                matching.model_dump(mode="json")
            ),
        },
    )

    db.add(matching_artifact)
    db.flush()

    draft = AcademicEvaluationDraft.model_validate({
        "application_id": application_id,
        "committee_id": committee_id,
        "committee_assignment_id": assignment_id,
        "criterion_drafts": [
            {
                "criterion_id": criterion_id,
                "criterion_code": "RESEARCH",
                "criterion_name": "Research Experience",
                "assessment": (
                    "Independent research evidence "
                    "is not available."
                ),
                "strengths": [],
                "weaknesses": [],
                "missing_information": [
                    "Research documentation."
                ],
                "evidence_references": [],
                "uncertainty": (
                    "Research experience is unverified."
                ),
            }
        ],
        "overall_summary": (
            "Human academic review is required."
        ),
        "requires_human_review": True,
    })

    evaluation_run = AIRun(
        user_id=reviewer_id,
        task_type="EVALUATION_DRAFT",
        provider="synthetic",
        model_name="s06-concurrency-fixture",
        status="SUCCEEDED",
        latency_ms=0,
    )

    db.add(evaluation_run)
    db.flush()

    evaluation_artifact = AIArtifact(
        run_id=evaluation_run.id,
        owner_user_id=reviewer_id,
        application_id=application_id,
        committee_assignment_id=assignment_id,
        artifact_type="EVALUATION_DRAFT",
        status="REVIEW_REQUIRED",
        version=1,
        payload_json={
            "schema_version": 1,
            "source_type": "AI_ACADEMIC_MATCHING",
            "source_matching_artifact_id": (
                matching_artifact.id
            ),
            "requires_human_review": True,
            "evaluation_draft": (
                draft.model_dump(mode="json")
            ),
        },
    )

    db.add(evaluation_artifact)
    db.flush()

    return {
        "matching_run_id": matching_run.id,
        "matching_artifact_id": matching_artifact.id,
        "evaluation_run_id": evaluation_run.id,
        "evaluation_artifact_id": evaluation_artifact.id,
    }


def make_edit_request(
    *,
    criterion_id,
    label,
    expected_version=1,
):
    return EvaluationCriterionEditRequest(
        criterion_id=criterion_id,
        expected_version=expected_version,
        assessment=(
            f"Review {label}: Research experience "
            "requires independent verification."
        ),
        strengths=[],
        weaknesses=[],
        missing_information=[
            "Independent research documentation."
        ],
        uncertainty=(
            "Research experience remains unverified."
        ),
        reason=f"S06 concurrency test {label}.",
    )

@contextmanager
def evaluation_concurrency_fixture(*, pending_decisions=False):
    """
    Create committed synthetic academic records.

    Both concurrent sessions must be able to see
    these records. Remove only fixture-owned records
    after the test finishes.
    """

    verify_test_database()

    suffix = uuid4().hex[:12]
    created = []
    artifact_ids = []

    def table(table_name):
        return Base.metadata.tables[table_name]

    def add(db, table_name, **values):
        target = table(table_name)

        record_id = db.execute(
            insert(target)
            .values(**values)
            .returning(target.c.id)
        ).scalar_one()

        created.append((table_name, record_id))

        return record_id

    def reference(
        db,
        table_name,
        column,
        value,
        **defaults,
    ):
        target = table(table_name)

        existing = db.execute(
            select(target.c.id).where(
                target.c[column] == value
            )
        ).scalar_one_or_none()

        if existing is not None:
            return existing

        return add(
            db,
            table_name,
            **{column: value},
            **defaults,
        )

    try:
        with TestSessionLocal() as db:

            # 1. Reference data.

            candidate_role = reference(
                db, "roles", "code", "CANDIDATE",
                name="Candidate",
            )

            reviewer_role = reference(
                db, "roles", "code", "REVIEWER",
                name="Reviewer",
            )

            admin_role = reference(
                db, "roles", "code", "SUPER_ADMIN",
                name="Super Admin",
            )

            employment_id = reference(
                db, "employment_types",
                "code", "FULL_TIME",
                name="Full Time",
            )

            position_status_id = reference(
                db, "position_statuses",
                "code", "OPEN",
                name="Open",
            )

            ranks = table("academic_ranks")

            rank_id = db.execute(
                select(ranks.c.id)
                .order_by(ranks.c.id)
                .limit(1)
            ).scalar_one_or_none()

            if rank_id is None:
                rank_id = add(
                    db,
                    "academic_ranks",
                    name="Synthetic Professor",
                    level=1,
                )

            # 2. Synthetic users.

            candidate_id = add(
                db, "users",
                first_name="S06",
                last_name="Candidate",
                email=f"s06-candidate-{suffix}@example.test",
                hashed_password="synthetic-test-only",
                role_id=candidate_role,
            )

            reviewer_id = add(
                db, "users",
                first_name="S06",
                last_name="Reviewer",
                email=f"s06-reviewer-{suffix}@example.test",
                hashed_password="synthetic-test-only",
                role_id=reviewer_role,
            )

            admin_id = add(
                db, "users",
                first_name="S06",
                last_name="Admin",
                email=f"s06-admin-{suffix}@example.test",
                hashed_password="synthetic-test-only",
                role_id=admin_role,
            )

            # 3. Academic records.

            institution_id = add(
                db, "institutions",
                name_el=f"S06 University {suffix}",
                institution_type="UNIVERSITY",
                country="Greece",
                is_active=True,
            )

            department_id = add(
                db, "departments",
                institution_id=institution_id,
                name_el=f"S06 Department {suffix}",
                department_type="ACADEMIC",
                is_active=True,
            )

            profile_id = add(
                db, "academic_profiles",
                user_id=candidate_id,
                specialization="Data Science",
            )

            position_id = add(
                db, "academic_positions",
                institution_id=institution_id,
                department_id=department_id,
                created_by=admin_id,
                title="Synthetic Research Position",
                academic_rank_id=rank_id,
                field_of_study="Data Science",
                description="Required: Research experience",
                employment_type_id=employment_id,
                application_start_date=(
                    date.today() - timedelta(days=1)
                ),
                application_deadline=(
                    date.today() + timedelta(days=30)
                ),
                positions_available=1,
                position_status_id=position_status_id,
            )

            application_id = add(
                db, "applications",
                position_id=position_id,
                user_id=candidate_id,
                profile_id=profile_id,
                status="ELIGIBLE",
                submitted_at=datetime.utcnow(),
            )

            # 4. Active evaluation committee.

            committee_id = add(
                db, "evaluation_committees",
                position_id=position_id,
                name=f"S06 Committee {suffix}",
                status="ACTIVE",
                created_by=admin_id,
            )

            add(
                db, "committee_members",
                committee_id=committee_id,
                user_id=reviewer_id,
                role_in_committee="CHAIR",
                is_active=True,
            )

            assignment_id = add(
                db, "committee_applications",
                committee_id=committee_id,
                application_id=application_id,
                assigned_by=admin_id,
                status="IN_EVALUATION",
            )

            # 5. Criterion and reviewer score.

            criterion_id = add(
                db, "evaluation_criteria",
                committee_id=committee_id,
                code="RESEARCH",
                name="Research Experience",
                weight=100,
                max_score=10,
                display_order=1,
                is_active=True,
                created_by=admin_id,
            )

            add(
                db, "evaluation_scores",
                committee_application_id=assignment_id,
                criterion_id=criterion_id,
                reviewer_id=reviewer_id,
                score=8,
                comment="Synthetic test score.",
            )

            # 6. Draft official report.

            report_id = add(
                db, "evaluation_reports",
                committee_application_id=assignment_id,
                reviewer_id=reviewer_id,
                weighted_score=80,
                final_comment="Synthetic test report.",
                status="DRAFT",
            )

            # 7. Matching and evaluation artifacts.

            ai_ids = create_ai_artifacts(
                db,
                candidate_id=candidate_id,
                reviewer_id=reviewer_id,
                application_id=application_id,
                position_id=position_id,
                profile_id=profile_id,
                committee_id=committee_id,
                assignment_id=assignment_id,
                criterion_id=criterion_id,
            )

            created.extend([
                ("ai_runs", ai_ids["matching_run_id"]),
                ("ai_artifacts",
                 ai_ids["matching_artifact_id"]),
                ("ai_runs", ai_ids["evaluation_run_id"]),
                ("ai_artifacts",
                 ai_ids["evaluation_artifact_id"]),
            ])

            artifact_ids.extend([
                ai_ids["matching_artifact_id"],
                ai_ids["evaluation_artifact_id"],
            ])

            fixture = {
                "candidate_id": candidate_id,
                "reviewer_id": reviewer_id,
                "application_id": application_id,
                "committee_id": committee_id,
                "assignment_id": assignment_id,
                "criterion_id": criterion_id,
                "report_id": report_id,
                **ai_ids,
            }

            if pending_decisions:
                other = add(
                    db, "users", first_name="S07", last_name="Candidate",
                    email=f"s07-{suffix}@example.test",
                    hashed_password="synthetic-test-only", role_id=candidate_role,
                )
                profile = add(db, "academic_profiles", user_id=other)
                application = add(
                    db, "applications", user_id=other, profile_id=profile,
                    position_id=position_id, status="ELIGIBLE",
                    submitted_at=datetime.utcnow(),
                )
                second = add(
                    db, "committee_applications", committee_id=committee_id,
                    application_id=application, assigned_by=admin_id,
                    status="IN_EVALUATION",
                )
                for rank, aid in enumerate((assignment_id, second), 1):
                    add(db, "evaluation_results", committee_application_id=aid,
                        final_score=90 - rank, rank_position=rank, decision="PENDING")
                fixture.update(second_id=second, admin_id=admin_id, other_id=other)

            # Real commit: independent sessions
            # can now access the same fixture.

            db.commit()

        yield fixture

    finally:
        # Delete fixture-specific audit records first.

        with TestSessionLocal() as db:

            for name in ("ai_review_events", "ai_evidence"):
                target = table(name)

                if artifact_ids:
                    db.execute(
                        delete(target).where(
                            target.c.artifact_id.in_(
                                artifact_ids
                            )
                        )
                    )

            # Remove fixture records in reverse
            # foreign-key dependency order.

            for name, record_id in reversed(created):
                target = table(name)

                db.execute(
                    delete(target).where(
                        target.c.id == record_id
                    )
                )

            db.commit()