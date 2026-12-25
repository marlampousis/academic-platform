import unittest
from datetime import date
from types import SimpleNamespace

from app.ai.services.experience_summary import summarize_experience


class TestExperienceSummary(unittest.TestCase):
    def summary(self, years=(), dates=(), cutoff=date(2025, 6, 30)):
        candidate = SimpleNamespace(
            teaching_experience=[SimpleNamespace(id=i, academic_year=y)
                                 for i, y in enumerate(years, 1)],
            research_projects=[SimpleNamespace(id=i, start_date=a, end_date=b)
                               for i, (a, b) in enumerate(dates, 1)],
        )
        return summarize_experience(candidate, cutoff)

    def test_multiple_courses_one_year(self):
        data = self.summary(["2023/2024", "2023 – 2024", "2024-2025"])
        self.assertEqual(data["distinct_academic_years"], 2)
        self.assertEqual(data["teaching_ids_by_year"]["2023-2024"], [1, 2])

    def test_invalid_missing_future_years(self):
        data = self.summary(["2022-2025", None, "2026-2027", "not recorded"])
        self.assertEqual(data["teaching_ids_for_review"], [1, 2, 3, 4])
        self.assertIsNone(data["distinct_academic_years"])

    def test_overlapping_nested_and_duplicate_projects(self):
        day = lambda n: date(2024, 1, n)
        data = self.summary(dates=[(day(4), day(8)), (day(1), day(5)),
                                   (day(2), day(3)), (day(1), day(5))])
        self.assertEqual(data["project_calendar_days"], 8)
        self.assertCountEqual(data["project_spans"][0]["record_ids"], [1, 2, 3, 4])

    def test_leap_day_gap_and_single_day(self):
        data = self.summary(dates=[(date(2024, 2, 28), date(2024, 3, 1)),
                                   (date(2024, 3, 4), date(2024, 3, 4))])
        self.assertEqual(data["project_calendar_days"], 4)
        self.assertEqual(len(data["project_spans"]), 2)

    def test_clip_future_end_and_ignore_future_start(self):
        today = date(2025, 6, 30)
        later = date(2025, 7, 31)
        data = self.summary(dates=[(today, later), (later, later)])
        self.assertEqual(data["project_calendar_days"], 1)
        self.assertEqual(data["project_ids_clipped_to_submission"], [1])
        self.assertEqual(data["project_ids_for_review"], [2])

    def test_incomplete_or_reversed_intervals(self):
        a, b = date(2024, 1, 1), date(2024, 1, 2)
        data = self.summary(dates=[(a, None), (None, b), (b, a)])
        self.assertIsNone(data["project_calendar_days"])
        self.assertEqual(data["project_ids_for_review"], [1, 2, 3])

    def test_missing_submission_date_never_uses_current_date(self):
        d = date(2020, 1, 1)
        data = self.summary(["2020-2021"], [(d, d)], None)
        self.assertIsNone(data["as_of"])
        self.assertIsNone(data["project_calendar_days"])
        self.assertIsNone(data["distinct_academic_years"])
