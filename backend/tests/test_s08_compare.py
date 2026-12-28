import unittest
from s08_cv_compare import compare


class TestComparison(unittest.TestCase):
    def setUp(self):
        self.ref = dict(specialization="Hydrology", degrees=[], publications=[],
                        teaching_experience=[], research_projects=[dict(title="River", funding_amount=47500)])
        self.actual = dict(self.ref, research_projects=[dict(title="River", funding_amount="47500.00",
                           evidence=[dict(source_id="R01_EN", excerpt="River")])])

    def score(self):
        return compare("R01_EN", "River project", self.ref, self.actual)

    def test_numeric_amount(self):
        self.assertEqual(self.score()["matched_fields"], 3)
        self.assertEqual(self.score()["paired_with_exact_excerpt"], 1)

    def test_duplicate_not_double_counted(self):
        self.actual["research_projects"] *= 2
        self.assertEqual(self.score()["paired"], 0)

    def test_wrong_source(self):
        self.actual["research_projects"][0]["evidence"][0]["source_id"] = "other"
        self.assertEqual(self.score()["paired_with_exact_excerpt"], 0)

    def test_missing_budget_and_inference(self):
        self.ref["research_projects"][0]["funding_amount"] = None
        self.actual["research_areas"] = "sensor calibration"
        self.assertEqual(len(self.score()["review"]), 2)

    def test_equal_counts_wrong_title(self):
        self.actual["research_projects"][0]["title"] = "Other"
        self.assertEqual(self.score()["paired"], 0)


class TestTeachingYears(unittest.TestCase):
    def summary(self, *values):
        from s08_cv_compare import teaching_summary
        return teaching_summary([{"academic_year": v} for v in values])

    def test_same_year(self):
        self.assertEqual(self.summary("2024-2025", "2024 / 2025", "2024–2025"),
                         dict(records=3, distinct_years=1, years=["2024-2025"], unresolved=0))

    def test_two_years(self):
        self.assertEqual(self.summary("2023-2024", "2024-2025")["distinct_years"], 2)

    def test_unresolved(self):
        result = self.summary(None, "2024", "2024-2026", "2024-25")
        self.assertEqual((result["distinct_years"], result["unresolved"]), (0, 4))


class TestPilotWarnings(unittest.TestCase):
    def setUp(self):
        self.ref = dict(specialization="Archives", degrees=[], publications=[],
                        teaching_experience=[], research_projects=[
                            dict(title="PortAtlas", funding_amount=None)])
        self.actual = dict(self.ref, research_projects=[
            dict(title="PortAtlas", funding_amount=None, funding_organization="Bay Research Fund",
                 evidence=[dict(source_id="R03_EL", excerpt="PortAtlas")])])

    def score(self):
        return compare("R03_EL", "PortAtlas / Bay Research Fund", self.ref, self.actual)

    def test_footer_warning_outside_score(self):
        for footer in ("Fictional academic record for software testing only.",
                       "Φανταστικό βιογραφικό αποκλειστικά για δοκιμές λογισμικού."):
            self.actual["biography"] = footer
            report = self.score()
            self.assertEqual(report["matched_fields"], 3)
            self.assertIn("disclaimer", report["review"][0])

    def test_unknown_budget_is_not_zero(self):
        self.assertEqual(self.score()["review"], [])
        self.actual["research_projects"][0].update(funding_amount="0", currency="EUR")
        report = self.score()
        self.assertEqual(report["matched_fields"], 2)
        self.assertEqual(len(report["review"]), 2)

    def test_missing_funder(self):
        self.actual["research_projects"][0]["funding_organization"] = None
        self.assertIn("Bay Research Fund", self.score()["review"][0])
