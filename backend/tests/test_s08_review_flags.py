import unittest

from app.ai.schemas.extraction import ExtractedResearchProject
from app.ai.services.review_flags import review_flags, doi_key
from s08_review_demo import suggestions


class TestReviewFlags(unittest.TestCase):
    def setUp(self):
        self.cv = suggestions()

    def paths(self):
        result = review_flags(self.cv)
        self.assertEqual(review_flags(result), result)
        return {issue.field_path for issue in result.issues}

    def test_missing_year(self):
        self.cv.publications[0].publication_year = None
        self.assertIn("publications[0].publication_year", self.paths())

    def test_budget(self):
        project = ExtractedResearchProject(title="Survey")
        self.cv.research_projects.append(project)
        self.assertIn("research_projects[0].funding_amount", self.paths())
        self.assertIsNone(project.funding_amount)
        project.funding_amount = 0
        self.assertNotIn("research_projects[0].funding_amount", self.paths())

    def test_doi_alias(self):
        self.assertEqual(doi_key(" DOI: 10.1/AB_C "), doi_key("https://doi.org/10.1/ab_c"))
        self.assertNotEqual(doi_key("10.1/ab_c"), doi_key("10.1/abxc"))

    def test_alternate_title(self):
        pub = self.cv.publications[0]
        self.cv.publications.append(pub.model_copy(update={"title": "Coastal Data Quality!"}))
        self.assertIn("publications[1]", self.paths())
        self.assertEqual(len(review_flags(self.cv).publications), 2)

    def test_distinct_years(self):
        course = self.cv.teaching_experience[0]
        self.cv.teaching_experience.append(course.model_copy(update={"academic_year": "2025-2026"}))
        self.assertFalse(self.paths())

    def test_repeated_degree(self):
        self.cv.degrees.append(self.cv.degrees[0])
        self.assertIn("degrees[1]", self.paths())
