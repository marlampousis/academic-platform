import unittest

from pydantic import ValidationError

from app.degrees.schemas import DegreeCreate
from app.publications.schemas import PublicationCreate, PublicationUpdate
from app.teaching_experience.schemas import TeachingExperienceCreate, TeachingExperienceUpdate


class TestCredentialInputs(unittest.TestCase):
    degree = dict(degree_type="PhD", title="Economics", institution_name="University")

    def test_degree_end_cannot_precede_start(self):
        with self.assertRaises(ValidationError):
            DegreeCreate(**self.degree, start_year=2025, end_year=2021)

    def test_degree_allows_missing_end_and_same_year(self):
        self.assertIsNone(DegreeCreate(**self.degree, start_year=2025).end_year)
        DegreeCreate(**self.degree, start_year=2023, end_year=2023)

    def test_required_degree_fields(self):
        for key in self.degree:
            with self.subTest(field=key), self.assertRaises(ValidationError):
                DegreeCreate(**{**self.degree, key: "  "})

    def test_publication_title(self):
        self.assertEqual(PublicationCreate(title="  Article ").title, "Article")
        with self.assertRaises(ValidationError):
            PublicationCreate(title="   ")

    def test_partial_updates_preserve_omitted_titles(self):
        for schema in (PublicationUpdate, TeachingExperienceUpdate):
            self.assertEqual(schema().model_dump(exclude_unset=True), {})

    def test_updates_cannot_clear_required_titles(self):
        for schema, key in [(PublicationUpdate, "title"), (TeachingExperienceUpdate, "course_title")]:
            for value in (None, "  "):
                with self.subTest(field=key, value=value), self.assertRaises(ValidationError):
                    schema(**{key: value})

    def test_academic_year_normalization(self):
        for value in ("2024/2025", "2024-2025", " 2024 – 2025 "):
            data = TeachingExperienceCreate(course_title="Economics", academic_year=value)
            self.assertEqual(data.academic_year, "2024-2025")

    def test_invalid_years_on_create_and_update(self):
        for value in ("2024-2022", "2024-2024", "2024-2026", "invalid"):
            for schema in (TeachingExperienceCreate, TeachingExperienceUpdate):
                with self.subTest(value=value, schema=schema), self.assertRaises(ValidationError):
                    schema(course_title="Statistics", academic_year=value)

    def test_academic_year_can_be_cleared(self):
        self.assertEqual(TeachingExperienceUpdate(academic_year=None).model_dump(
            exclude_unset=True), {"academic_year": None})
