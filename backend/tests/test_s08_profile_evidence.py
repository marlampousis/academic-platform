import unittest

from app.ai.services.profile_evidence import clean_text, check_profile
from s08_review_demo import suggestions


class TestProfileEvidence(unittest.TestCase):
    def test_title_and_project_do_not_establish_interest(self):
        for label in ("Publication", "Project", "Specialization", "Degree"):
            self.assertIsNone(check_profile(suggestions(), label + ": Coastal data quality").research_areas)

    def test_mixed_list(self):
        cv = suggestions()
        cv.research_areas = "Data quality; Biology"
        result = check_profile(cv, "Research interests: Data quality\nPublication: Biology")
        self.assertEqual(result.research_areas, "Data quality")
        self.assertIn("research_areas", [i.field_path for i in result.issues])

    def test_greek_heading(self):
        cv = suggestions()
        cv.research_areas = "Ανάλυση δεδομένων"
        result = check_profile(cv, "ΕΡΕΥΝΗΤΙΚΆ ΕΝΔΙΑΦΈΡΟΝΤΑ\nΑνάλυση δεδομένων")
        self.assertEqual(result.research_areas, cv.research_areas)

    def test_not_substring(self):
        self.assertIsNone(check_profile(suggestions(), "Research areas: Coastal data quality assurance").research_areas)

    def test_footer_only(self):
        self.assertIsNone(check_profile(suggestions(), "CV").biography)

    def test_greek_footer(self):
        self.assertEqual(clean_text("Διδάσκω.\nΦανταστικό βιογραφικό αποκλειστικά για δοκιμές λογισμικού.\nΣελίδα 1 από 2"), "Διδάσκω.")

    def test_real_biography_preserved(self):
        cv = suggestions()
        cv.biography = "I study synthetic data.\n" + cv.biography
        original = cv.model_dump()
        result = check_profile(cv, "Research areas: Coastal data quality")
        self.assertEqual(result.biography, "I study synthetic data.")
        self.assertEqual(result.degrees, cv.degrees)
        self.assertEqual(cv.model_dump(), original)

    def test_header_and_page(self):
        self.assertEqual(clean_text("S08 / R01_EN • SYNTHETIC CV\nResearch\nPage 2 of 3"), "Research")
