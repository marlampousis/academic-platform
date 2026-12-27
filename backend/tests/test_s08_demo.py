"""Offline checks for the local demo loader. No database or credentials needed."""
from collections import Counter
import unittest
from unittest.mock import MagicMock

from s08_demo import ADMIN, DEMO, EXPECTED, HEAD, REFERENCE, TEST, accounts, validate_empty


class TestDemo(unittest.TestCase):
    def test_population(self):
        people = accounts()
        self.assertEqual(len({p["email"] for p in people}), 29)
        self.assertEqual(Counter(p["role"] for p in people),
                         {"SUPER_ADMIN": 1, "REVIEWER": 4, "CANDIDATE": 24})
        self.assertEqual(people[-1]["email"], ADMIN)
        counts = Counter(users=len(people))
        for person in people:
            if person["role"] != "CANDIDATE":
                self.assertNotIn("profile", person)
                continue
            counts["academic_profiles"] += 1
            for kind, rows in person["records"].items():
                counts[kind] += len(rows)
                for row in rows:
                    if kind == "degrees":
                        self.assertEqual(row["degree_status"], "COMPLETED")
                    if kind == "publications":
                        self.assertEqual(row["publication_status"], "PUBLISHED")
        self.assertEqual(dict(counts), EXPECTED)

    def test_distinct_years_and_sparse_records(self):
        for start in (0, 8, 16):
            rows = accounts()[start+4]["records"]["teaching_experience"]
            self.assertEqual(len(rows), 2)
            self.assertEqual(len({r["academic_year"] for r in rows}), 1)
            self.assertFalse(any(accounts()[start+7]["records"].values()))

    def fake(self, name=TEST, head=HEAD, occupied=False):
        db = MagicMock()
        db.dialect.identifier_preparer.quote_identifier.side_effect = lambda name: name

        def sql(query):
            self.assertTrue(query.startswith("SELECT"))
            result = MagicMock()
            if "current_database" in query:
                result.scalar_one.return_value = name
            elif "version_num" in query:
                result.all.return_value = [(head,)]
            elif "pg_tables" in query:
                return [(n,) for n in list(EXPECTED) + list(REFERENCE) + ["roles"]]
            elif "SELECT code" in query:
                return [(n,) for n in ("CANDIDATE", "REVIEWER", "SUPER_ADMIN", "INSTITUTION_ADMIN")]
            else:
                result.scalar_one.return_value = occupied and query.endswith("public.users)")
            return result
        db.exec_driver_sql.side_effect = sql
        return db

    def test_empty_template_and_demo(self):
        for name in (DEMO, TEST):
            validate_empty(self.fake(name), name)

    def test_refuse_development_even_if_expected(self):
        with self.assertRaises(SystemExit):
            validate_empty(self.fake("academic_platform"), "academic_platform")

    def test_refuse_wrong_connection_or_revision(self):
        for db in (self.fake(DEMO), self.fake(head="old")):
            with self.assertRaises(SystemExit):
                validate_empty(db, TEST)

    def test_refuse_existing_accounts(self):
        with self.assertRaises(SystemExit):
            validate_empty(self.fake(occupied=True), TEST)
