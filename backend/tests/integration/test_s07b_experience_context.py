import unittest
from datetime import date
from unittest.mock import patch

from sqlalchemy import text

from app.core.security import create_access_token
from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.ai.services.application_matching_context_service import get_application_matching_context
from app.ai.services.experience_summary import summarize_experience


class TestExperienceContext(unittest.TestCase):
    def test_application_cutoff_and_source_ids(self):
        with evaluation_concurrency_fixture() as fx, isolated_api_client() as (client, db):
            aid = fx["application_id"]
            # The shared fixture starts with a legacy eligible application.
            # Prepare a fresh draft before adding the records to be frozen.
            profile = db.execute(text("""
                UPDATE applications SET status='DRAFT', submitted_at=NULL
                WHERE id=:aid RETURNING profile_id
            """), {"aid": aid}).scalar_one()
            current_year = date.today().year
            year = f"{current_year-2}-{current_year-1}"
            courses = db.execute(text("""
                INSERT INTO teaching_experience (profile_id, course_title, academic_year)
                VALUES (:pid, 'Risk', :year), (:pid, 'Markets', :year) RETURNING id
            """), {"pid": profile, "year": year}).scalars().all()
            projects = db.execute(text("""
                INSERT INTO research_projects (profile_id, title, start_date, end_date)
                VALUES (:pid, 'One', DATE '2020-01-01', DATE '2020-01-07'),
                       (:pid, 'Two', DATE '2020-01-05', DATE '2020-01-09') RETURNING id
            """), {"pid": profile}).scalars().all()
            token = create_access_token(str(fx["candidate_id"]))
            with patch("app.applications.router.send_email"):
                response = client.post(
                    f"/applications/{aid}/submit",
                    headers={"Authorization": "Bearer " + token},
                )
            self.assertEqual(response.status_code, 200, response.text)
            submitted = db.execute(text("""
                SELECT a.submitted_at FROM applications a
                JOIN submission_snapshots s ON s.application_id=a.id
                WHERE a.id=:aid AND a.status='SUBMITTED'
            """), {"aid": aid}).scalar_one()

            # Subsequent profile changes must not affect IDs or overlap totals.
            db.execute(text("""
                INSERT INTO teaching_experience (profile_id, course_title, academic_year)
                VALUES (:pid, 'Later course', :year)
            """), {"pid": profile, "year": year})
            db.execute(text("""
                UPDATE research_projects SET end_date=DATE '2020-01-31' WHERE id=:pid
            """), {"pid": projects[0]})
            db.expire_all()
            ctx = get_application_matching_context(db, application_id=aid)
            self.assertEqual(ctx.submitted_on, submitted.date())
            data = summarize_experience(ctx.candidate, ctx.submitted_on)
            self.assertEqual(data["distinct_academic_years"], 1)
            self.assertCountEqual(data["teaching_ids_by_year"][year], courses)
            self.assertEqual(data["project_calendar_days"], 9)
            self.assertCountEqual(data["project_spans"][0]["record_ids"], projects)
