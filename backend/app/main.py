from fastapi import FastAPI
from sqlalchemy import text

from app.core.database import engine
from app.users.router import router as users_router
from app.auth.router import router as auth_router

from app.institutions.router import router as institutions_router
from app.departments.router import router as departments_router
from app.profiles.router import router as profiles_router
from app.degrees.router import router as degrees_router
from app.publications.router import router as publications_router
from app.research_projects.router import router as research_projects_router
from app.teaching_experience.router import router as teaching_experience_router

from app.openalex.router import router as openalex_router
from app.metrics.router import router as metrics_router
from app.summaries.router import router as summaries_router

from app.orcid.router import router as orcid_router

from app.documents.router import router as documents_router
from app.cv_parser.router import router as cv_parser_router

from app.academic_positions.router import router as academic_positions_router
from app.academic_positions.requirement_router import router as requirement_router

from app.academic_ranks.router import router as academic_ranks_router
from app.employment_types.router import router as employment_types_router
from app.position_statuses.router import router as position_statuses_router
from app.document_types.router import router as document_types_router
from app.position_required_documents.router import router as position_required_documents_router
from app.applications.router import router as applications_router
from app.application_documents.router import router as application_documents_router
from app.roles.router import router as roles_router
from app.application_reviews.router import router as application_reviews_router
from app.application_status_history.router import router as application_status_history_router

from app.evaluation_committees.router import router as evaluation_committees_router
from app.committee_members.router import router as committee_members_router
from app.committee_applications.router import router as committee_applications_router
from app.evaluation_criteria.router import router as evaluation_criteria_router
from app.evaluation_scores.router import router as evaluation_scores_router
from app.evaluation_reports.router import router as evaluation_reports_router
from app.evaluation_results.router import router as evaluation_results_router

from app.notifications.router import router as notifications_router

from app.email.router import router as email_router

import app.core.model_registry

from app.ai.router import router as ai_router
from app.ai.matching_router import router as matching_router
from app.ai.matching_router import artifact_router

from app.ai.committee_matching_router import router as committee_matching_router

from app.ai.evaluation_draft_router import router as evaluation_draft_router

app = FastAPI(
    title="Academic Platform API",
    version="0.1.0"
)

app.include_router(users_router)
app.include_router(auth_router)

app.include_router(institutions_router)
app.include_router(departments_router)

app.include_router(profiles_router)
app.include_router(degrees_router)
app.include_router(publications_router)
app.include_router(research_projects_router)
app.include_router(teaching_experience_router)

app.include_router(openalex_router)
app.include_router(metrics_router)
app.include_router(summaries_router)

app.include_router(orcid_router)

app.include_router(documents_router)
app.include_router(cv_parser_router)

app.include_router(academic_positions_router)
app.include_router(requirement_router)

app.include_router(academic_ranks_router)
app.include_router(employment_types_router)
app.include_router(position_statuses_router)
app.include_router(document_types_router)

app.include_router(position_required_documents_router)
app.include_router(applications_router)
app.include_router(application_documents_router)
app.include_router(roles_router)
app.include_router(application_reviews_router)
app.include_router(application_status_history_router)

app.include_router(evaluation_committees_router)
app.include_router(committee_members_router)
app.include_router(committee_applications_router)
app.include_router(evaluation_criteria_router)
app.include_router(evaluation_scores_router)
app.include_router(evaluation_reports_router)
app.include_router(evaluation_results_router)

app.include_router(notifications_router)

app.include_router(email_router)

app.include_router(ai_router)
app.include_router(matching_router)
app.include_router(artifact_router)

app.include_router(committee_matching_router)

app.include_router(evaluation_draft_router)

@app.get("/")
def root():
    return {"message": "Academic Platform API is running"}


@app.get("/db-test")
def db_test():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        value = result.scalar()

    return {
        "database_connected": True,
        "result": value
    }