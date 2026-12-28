import unittest

from app.ai.services.degree_status import check_degree_status
from s08_review_demo import suggestions


class TestDegreeStatus(unittest.TestCase):
    def checked(self, excerpt, status="COMPLETED"):
        cv = suggestions()
        degree = cv.degrees[0]
        degree.evidence[0].excerpt = excerpt
        degree.degree_status = status
        degree.end_year = 2028
        result = check_degree_status(cv)
        self.assertEqual(degree.end_year, 2028)
        return result.degrees[0]

    def test_explicit_award(self):
        for text in ("PhD awarded in 2024", "Πτυχίο / Ολοκληρώθηκε", "Απέκτησα διδακτορικό το 2024"):
            self.assertEqual(self.checked(text).degree_status, "COMPLETED")

    def test_candidacy(self):
        for text in ("PhD candidate", "Υποψήφιος διδάκτορας"):
            degree = self.checked(text, "IN_PROGRESS")
            self.assertEqual(degree.degree_status, "IN_PROGRESS")
            self.assertIsNone(degree.end_year)

    def test_conflicting_award(self):
        for text in ("PhD expected in 2028", "PhD not awarded", "PhD 2024", "Attended a talk on PhDs"):
            self.assertEqual(self.checked(text).degree_status, "UNKNOWN")

    def test_unknown_stays_unknown(self):
        result = check_degree_status(suggestions())
        self.assertEqual(result.degrees[0].degree_status, "UNKNOWN")
        self.assertEqual(result.issues[-1].field_path, "degrees[0].degree_status")

    def test_old_artifact(self):
        from s08_review_demo import check_decisions, LABEL
        data = suggestions().model_dump(mode="json")
        del data["degrees"][0]["degree_status"]
        data["_candidate_reviews"] = {
            "degrees:0": {"decision": "REJECT"},
            "publications:0": {"decision": "EDIT", "corrected_data": {"publication_year": 2024}},
            "teaching_experience:0": {"decision": "ACCEPT"},
        }
        check_decisions(data, LABEL)
        self.assertNotIn("degree_status", data["degrees"][0])
