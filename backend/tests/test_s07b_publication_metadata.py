import unittest

from pydantic import ValidationError

from app.publications.schemas import PublicationCreate, PublicationUpdate


class TestPublicationMetadata(unittest.TestCase):
    def test_year_and_doi_do_not_prove_publication_or_review(self):
        row = PublicationCreate(title="Work", publication_year=2020, doi="10.1234/abc")
        self.assertEqual(row.publication_status, "UNKNOWN")
        self.assertIsNone(row.peer_reviewed)
        self.assertIsNone(row.is_corresponding_author)
        self.assertIsNone(row.authors)
        self.assertIsNone(row.author_position)

    def test_preserve_author_order_and_namesakes(self):
        row = PublicationCreate(title="Work", authors=[" Άννα ", "Alex", "Alex"], author_position=3)
        self.assertEqual(row.authors, ["Άννα", "Alex", "Alex"])
        self.assertEqual(row.author_position, 3)

    def test_invalid_positions(self):
        for pos in (0, -1, 2, True, 1.5):
            with self.assertRaises(ValidationError):
                PublicationCreate(title="Work", authors=["A"], author_position=pos)
        with self.assertRaises(ValidationError):
            PublicationCreate(title="Work", author_position=1)
        with self.assertRaises(ValidationError):
            PublicationUpdate(authors=[], author_position=1)

    def test_status_and_nullable_flags(self):
        for value in ("UNKNOWN", "PUBLISHED", "ACCEPTED", "SUBMITTED", "PREPRINT", "RETRACTED"):
            row = PublicationCreate(title="Work", publication_status=value)
            self.assertIsNone(row.peer_reviewed)
        for changes in ({"publication_status": None}, {"publication_status": "VERIFIED"},
                        {"peer_reviewed": "false"}, {"is_corresponding_author": 1}):
            with self.assertRaises(ValidationError):
                PublicationUpdate(**changes)

    def test_keyword_normalization_and_list_limits(self):
        row = PublicationUpdate(keywords=["Risk", "risk", " Αγορά "])
        self.assertEqual(row.keywords, ["Risk", "Αγορά"])
        for changes in ({"keywords": ["x"] * 31}, {"keywords": [" "]},
                        {"authors": ["A\x00B"]}, {"authors": [" "]}, {"authors": ["a" * 256]}):
            with self.assertRaises(ValidationError):
                PublicationUpdate(**changes)

    def test_clear_is_distinct_from_omission(self):
        row = PublicationUpdate(peer_reviewed=False, keywords=[], authors=None)
        self.assertEqual(row.model_dump(exclude_unset=True),
                         {"peer_reviewed": False, "keywords": None, "authors": None})
