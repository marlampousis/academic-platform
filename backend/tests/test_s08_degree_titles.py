import unittest

from app.ai.services.degree_titles import restore_titles
from s08_review_demo import suggestions


class TestDegreeTitles(unittest.TestCase):
    def sample(self, line, field="Τραπεζική", kind="PhD"):
        cv = suggestions()
        degree = cv.degrees[0]
        degree.title = degree.degree_type = kind
        degree.field_of_study = field
        degree.evidence[0].excerpt = line
        return cv

    def test_greek_original_and_evidence_preserved(self):
        cv = self.sample("PhD • Τραπεζική\nExample University")
        revised = restore_titles(cv)
        self.assertEqual(revised.degrees[0].title, "PhD • Τραπεζική")
        self.assertEqual(cv.degrees[0].title, "PhD")
        self.assertEqual(revised.degrees[0].evidence, cv.degrees[0].evidence)
        self.assertEqual(revised.degrees[0].degree_status, "UNKNOWN")
        self.assertIn("PhD", revised.issues[0].explanation)
        self.assertEqual(restore_titles(revised), revised)

    def test_english(self):
        cv = self.sample("M.Sc. in Banking", "Banking", "MSc")
        self.assertEqual(restore_titles(cv).degrees[0].title, "M.Sc. in Banking")

    def test_wrong_kind_or_field(self):
        for line in ("MSc • Τραπεζική", "PhD • Φυσική", "Talk about PhD • Τραπεζική"):
            cv = self.sample(line)
            self.assertEqual(restore_titles(cv), cv)

    def test_ambiguous(self):
        cv = self.sample("PhD • Τραπεζική\nPhD – Τραπεζική")
        self.assertEqual(restore_titles(cv), cv)

    def test_missing_field(self):
        cv = self.sample("PhD in Biology", None)
        self.assertEqual(restore_titles(cv), cv)

    def test_existing_title(self):
        cv = self.sample("PhD • Τραπεζική")
        cv.degrees[0].title = "Doctoral studies"
        self.assertEqual(restore_titles(cv), cv)
