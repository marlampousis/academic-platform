import unittest

from pydantic import ValidationError

from app.academic_positions.schemas import AcademicPositionCreate, AcademicPositionUpdate


class TestPositionInputs(unittest.TestCase):
    fields = dict(institution_id=1, department_id=1, title="Economics",
                  academic_rank_id=1, field_of_study="Economics", description="Research",
                  employment_type_id=1, position_status_id=1, application_deadline="2026-03-01")

    def test_create_defaults_to_one(self):
        self.assertEqual(AcademicPositionCreate(**self.fields).positions_available, 1)

    def test_invalid_capacity_on_both_paths(self):
        for value in (0, -1, None, True, 1.5):
            for schema, data in [(AcademicPositionCreate, self.fields), (AcademicPositionUpdate, {})]:
                with self.subTest(value=value, schema=schema), self.assertRaises(ValidationError):
                    schema(**data, positions_available=value)

    def test_same_day_is_allowed(self):
        AcademicPositionCreate(**self.fields, application_start_date="2026-03-01")

    def test_reversed_window(self):
        for schema in (AcademicPositionCreate, AcademicPositionUpdate):
            with self.subTest(schema=schema), self.assertRaises(ValidationError):
                schema(**self.fields, application_start_date="2026-03-02")

    def test_partial_update_preserves_omitted_values(self):
        data = AcademicPositionUpdate(application_start_date=None)
        self.assertEqual(data.model_dump(exclude_unset=True), {"application_start_date": None})

    def test_deadline_cannot_be_cleared(self):
        with self.assertRaises(ValidationError):
            AcademicPositionUpdate(application_deadline=None)
