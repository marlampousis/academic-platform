import unittest

from pydantic import ValidationError

from app.degrees.schemas import DegreeCreate, DegreeRead, DegreeUpdate


class TestDegreeMetadata(unittest.TestCase):
    base = dict(degree_type="MSc", title="Finance", institution_name="University")

    def test_end_year_does_not_imply_award(self):
        row = DegreeCreate(**self.base, end_year=2022)
        self.assertEqual(row.degree_status, "UNKNOWN")
        self.assertIsNone(row.thesis_title)
        self.assertIsNone(row.thesis_abstract)
        self.assertIsNone(row.thesis_keywords)

    def test_optional_evidence(self):
        for status in ("COMPLETED", "IN_PROGRESS", "UNKNOWN"):
            row = DegreeCreate(**self.base, degree_status=status)
            self.assertIsNone(row.end_year)
            self.assertEqual(DegreeRead(id=1, profile_id=1, **row.model_dump()).degree_status, status)

    def test_keywords_keep_order_and_first_spelling(self):
        patch = DegreeUpdate(thesis_keywords=[" AI ", "ai", "Έρευνα", "έρευνα"])
        self.assertEqual(patch.model_dump(exclude_unset=True), {"thesis_keywords": ["AI", "Έρευνα"]})

    def test_patch_distinguishes_explicit_clear_from_omission(self):
        patch = DegreeUpdate(thesis_title=None, thesis_keywords=[])
        self.assertEqual(patch.model_dump(exclude_unset=True),
                         {"thesis_title": None, "thesis_keywords": None})

    def test_invalid_status(self):
        for value in (None, "VERIFIED", "completed"):
            with self.assertRaises(ValidationError):
                DegreeUpdate(degree_status=value)
            with self.assertRaises(ValidationError):
                DegreeCreate(**self.base, degree_status=value)

    def test_metadata_limits(self):
        for change in ({"thesis_title": " "}, {"thesis_title": "a" * 501},
                       {"thesis_abstract": "x" * 20001}, {"thesis_keywords": [" "]},
                       {"thesis_keywords": ["x" * 101]}, {"thesis_keywords": ["a"] * 31}):
            with self.assertRaises(ValidationError):
                DegreeUpdate(**change)
