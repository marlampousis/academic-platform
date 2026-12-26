import unittest

from app.documents.submitted_evidence import select_link


class TestSubmittedEvidence(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "schema_version": 1, "application_id": 7,
            "documents": [{"id": 40}, {"id": 15}],
            "degrees": [{"id": 9, "document_ids": [15]}],
        }

    def select(self, **overrides):
        params = dict(application_id=7, kind="degree", credential_id=9, document_id=15)
        return select_link(self.payload, **{**params, **overrides})

    def test_supported_collections_and_file_order(self):
        for kind, collection in (("degree", "degrees"), ("publication", "publications"),
                                 ("research_project", "research_projects"),
                                 ("teaching_experience", "teaching_experience")):
            self.payload[collection] = self.payload["degrees"]
            self.assertEqual(self.select(kind=kind)[2], 2)

    def test_wrong_scope_or_unlinked_document(self):
        for change in (dict(application_id=8), dict(kind="publication"), dict(kind="unknown"),
                       dict(document_id=40), dict(credential_id=8), dict(document_id=True)):
            self.assertIsNone(self.select(**change))

    def test_missing_or_ambiguous_document(self):
        self.payload["documents"].append({"id": 15})
        self.assertIsNone(self.select())
        self.payload["documents"] = []
        self.assertIsNone(self.select())

    def test_unsupported_version_or_duplicate_credential(self):
        self.payload["schema_version"] = 2
        self.assertIsNone(self.select())
        self.payload["schema_version"] = 1
        self.payload["degrees"] *= 2
        self.assertIsNone(self.select())
