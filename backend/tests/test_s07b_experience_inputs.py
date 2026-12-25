import unittest

from pydantic import ValidationError

from app.research_projects.schemas import ResearchProjectCreate, ResearchProjectUpdate
from app.teaching_experience.schemas import TeachingExperienceCreate, TeachingExperienceUpdate


class TestExperienceInputs(unittest.TestCase):
    def test_project_title(self):
        for schema in (ResearchProjectCreate, ResearchProjectUpdate):
            self.assertEqual(schema(title="  Έρευνα ").title, "Έρευνα")
            for value in (None, " ", "x" * 501, "a\x00b"):
                with self.assertRaises(ValidationError):
                    schema(title=value)

    def test_funding_precision(self):
        for schema in (ResearchProjectCreate, ResearchProjectUpdate):
            schema(title="Test", funding_amount="9999999999999.99")
            for value in ("10000000000000", "1.001", "-0.01"):
                with self.assertRaises(ValidationError):
                    schema(title="Test", funding_amount=value)

    def test_project_optional_limits(self):
        for field, size in (("role", 100), ("status", 50), ("currency", 10), ("acronym", 100),
                            ("website_url", 255), ("project_identifier", 255),
                            ("funding_program", 255), ("funding_organization", 255)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                ResearchProjectUpdate(**{field: "a" * (size + 1)})

    def test_partial_clear_and_omission(self):
        self.assertEqual(ResearchProjectCreate(title="Work").currency, "EUR")
        self.assertEqual(ResearchProjectUpdate(project_identifier="  ").model_dump(exclude_unset=True),
                         {"project_identifier": None})
        self.assertEqual(TeachingExperienceUpdate(semester=" ").model_dump(exclude_unset=True),
                         {"semester": None})

    def test_teaching_limits(self):
        for field, size in (("course_title", 255), ("department_name", 255), ("institution_name", 255),
                            ("teaching_role", 100), ("course_level", 100), ("semester", 50)):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                TeachingExperienceUpdate(**{field: "a" * (size + 1)})

    def test_teaching_year_and_hours(self):
        for schema in (TeachingExperienceCreate, TeachingExperienceUpdate):
            for change in ({"academic_year": "0000-0001"}, {"hours_per_week": True},
                           {"hours_per_week": 81}, {"description": "x\x00y"}):
                with self.assertRaises(ValidationError):
                    schema(course_title="Test", **change)
            self.assertEqual(schema(course_title="Test", academic_year="2024/2025").academic_year,
                             "2024-2025")
