import unittest

from pydantic import ValidationError

from app.publications.schemas import PublicationCreate, PublicationUpdate


class TestPublicationInputs(unittest.TestCase):
    def inputs(self, changes):
        for model in (PublicationCreate, PublicationUpdate):
            yield model(**{"title": "Work", **changes})

    def test_text_limits_after_trimming(self):
        for field, size in (("title", 500), ("publication_type", 100), ("journal_name", 255),
                            ("conference_name", 255), ("publisher", 255), ("openalex_id", 255),
                            ("orcid_work_id", 255)):
            for row in self.inputs({field: " " + "λ" * size + " "}):
                self.assertEqual(getattr(row, field), "λ" * size)
            for schema in (PublicationCreate, PublicationUpdate):
                with self.subTest(field=field, schema=schema), self.assertRaises(ValidationError):
                    schema(**{"title": "Work", field: "x" * (size + 1)})

    def test_clear_and_omission(self):
        self.assertEqual(PublicationUpdate(publisher="   ").model_dump(exclude_unset=True),
                         {"publisher": None})
        self.assertEqual(PublicationUpdate().model_dump(exclude_unset=True), {})

    def test_citation_integer_bounds(self):
        for row in self.inputs({"citation_count": 2147483647}):
            self.assertEqual(row.citation_count, 2147483647)
        for value in (-1, 2147483648):
            for schema in (PublicationCreate, PublicationUpdate):
                with self.assertRaises(ValidationError):
                    schema(title="Work", citation_count=value)

    def test_zero_bytes_rejected(self):
        for key in ("title", "abstract", "conference_name", "publisher"):
            with self.assertRaises(ValidationError):
                PublicationUpdate(**{key: "x\x00y"})

    def test_doi_length_checked_after_lowercasing(self):
        # Capital dotted I expands when lowercased.
        with self.assertRaises(ValidationError):
            PublicationUpdate(doi="10.1234/" + "İ" * 124)
