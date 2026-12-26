import unittest

from app.ai.services.assessment_evidence import assessment_evidence


class TestAssessmentEvidence(unittest.TestCase):
    def setUp(self):
        self.payload = dict(documents=[{"id": 8}], degrees=[dict(id=4, document_ids=[8])],
                            publications=[], teaching_experience=[], research_projects=[])
        self.allowed = {("degrees", 4)}

    def row(self, member, version, status):
        return dict(membership_id=member, kind="degree", credential_id=4, document_id=8,
                    review_id=member*10+version, version=version, status=status,
                    rejection_reason="private")

    def test_latest_version_only(self):
        data = assessment_evidence(self.payload, self.allowed,
                                   [self.row(1, 2, "VERIFIED"), self.row(1, 1, "REJECTED")])
        self.assertEqual(data["summaries"][0]["status"], "VERIFIED")
        self.assertEqual(data["review_versions"], [{"review_id": 12, "version": 2}])
        self.assertNotIn("private", str(data))

    def test_conflict_and_prompt_fields(self):
        data = assessment_evidence(self.payload, self.allowed,
                                   [self.row(1, 1, "VERIFIED"), self.row(2, 1, "REJECTED")])
        self.assertEqual(data["summaries"], [dict(collection="degrees", record_id=4,
                                                  document_id=8, status="CONFLICTING")])

    def test_missing_proof(self):
        self.payload["degrees"][0]["document_ids"] = []
        data = assessment_evidence(self.payload, self.allowed, [])
        self.assertEqual(data["summaries"][0]["status"], "DECLARED")

    def test_unauthorized_record_or_file(self):
        with self.assertRaises(ValueError):
            assessment_evidence(self.payload, set(), [])
        self.payload["documents"] = []
        with self.assertRaises(ValueError):
            assessment_evidence(self.payload, self.allowed, [])
