import unittest

from pydantic import ValidationError

from app.profiles.schemas import AcademicProfileCreate, AcademicProfileUpdate
from app.publications.schemas import PublicationCreate, PublicationUpdate


class TestIdentifiers(unittest.TestCase):
    def test_orcid_url_and_compact(self):
        for value in ("https://orcid.org/0000-0002-1825-0097", "0000000218250097"):
            self.assertEqual(AcademicProfileCreate(orcid_id=value).orcid_id, "0000-0002-1825-0097")

    def test_orcid_x(self):
        self.assertEqual(AcademicProfileUpdate(orcid_id="0000-0002-1694-233x").orcid_id,
                         "0000-0002-1694-233X")

    def test_invalid_orcid(self):
        for schema in (AcademicProfileUpdate, AcademicProfileCreate):
            for value in ("invalid", "0000-0002-1825-0098", "000-00002-1825-0097"):
                with self.subTest(value=value), self.assertRaises(ValidationError):
                    schema(orcid_id=value)

    def test_doi_variants(self):
        for value in (" https://doi.org/10.1234/ABC ", "doi: 10.1234/abc",
                      "10.1234/AbC", "http://dx.doi.org/10.1234/abc"):
            self.assertEqual(PublicationCreate(title="Work", doi=value).doi, "10.1234/abc")

    def test_nested_suffix(self):
        value = "https://doi.org/10.1234/a/b%23c?source=demo"
        self.assertEqual(PublicationUpdate(doi=value).doi, "10.1234/a/b#c")

    def test_invalid_doi(self):
        for value in ("invalid", "10.1234/", "10.1234/no space", "https://example.org/10.1234/test"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                PublicationUpdate(doi=value)

    def test_omission_and_clear_are_distinct(self):
        for schema, key in [(AcademicProfileUpdate, "orcid_id"), (PublicationUpdate, "doi")]:
            self.assertEqual(schema().model_dump(exclude_unset=True), {})
            self.assertEqual(schema(**{key: " "}).model_dump(exclude_unset=True), {key: None})
