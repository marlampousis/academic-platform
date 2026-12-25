import unittest

from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.ai.services.application_matching_context_service import get_application_matching_context
from app.ai.services.experience_summary import summarize_experience


class TestExperienceContext(unittest.TestCase):
    def test_application_cutoff_and_source_ids(self):
        with evaluation_concurrency_fixture() as fx, isolated_api_client() as (_, db):
            aid = fx["application_id"]
            profile, submitted = db.execute(text("""
                SELECT profile_id, submitted_at FROM applications WHERE id=:aid
            """), {"aid": aid}).one()
            year = f"{submitted.year-2}-{submitted.year-1}"
            courses = db.execute(text("""
                INSERT INTO teaching_experience (profile_id, course_title, academic_year)
                VALUES (:pid, 'Risk', :year), (:pid, 'Markets', :year) RETURNING id
            """), {"pid": profile, "year": year}).scalars().all()
            projects = db.execute(text("""
                INSERT INTO research_projects (profile_id, title, start_date, end_date)
                VALUES (:pid, 'One', DATE '2020-01-01', DATE '2020-01-07'),
                       (:pid, 'Two', DATE '2020-01-05', DATE '2020-01-09') RETURNING id
            """), {"pid": profile}).scalars().all()
            ctx = get_application_matching_context(db, application_id=aid)
            self.assertEqual(ctx.submitted_on, submitted.date())
            data = summarize_experience(ctx.candidate, ctx.submitted_on)
            self.assertEqual(data["distinct_academic_years"], 1)
            self.assertCountEqual(data["teaching_ids_by_year"][year], courses)
            self.assertEqual(data["project_calendar_days"], 9)
            self.assertCountEqual(data["project_spans"][0]["record_ids"], projects)
