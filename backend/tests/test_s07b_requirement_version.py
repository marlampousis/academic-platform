import json
import unittest
from dataclasses import dataclass, replace
from unicodedata import normalize

from app.ai.services.requirement_version import prepare_requirement_version


@dataclass(frozen=True)
class Source:
    position_id: int = 1
    title: str = "Οικονομικά"
    field_of_study: str = "Finance"
    description: str = "Απαιτείται διδακτορικό. Teaching preferred."


class TestRequirementVersion(unittest.TestCase):
    def setUp(self):
        self.source = Source()
        self.items = [
            dict(requirement_id="REQ-001", category="DEGREE", priority="REQUIRED",
                 description="Διδακτορικό", source_excerpt="Απαιτείται διδακτορικό"),
            dict(requirement_id="REQ-002", category="TEACHING", priority="DESIRABLE",
                 description="Teaching", source_excerpt="Teaching preferred"),
        ]
        self.draft = dict(position_id=1, position_title=self.source.title,
                          requirements=self.items)

    def prepare(self, **changes):
        return prepare_requirement_version(
            source=self.source, current=replace(self.source, **changes),
            draft=self.draft,
        )

    def test_detached_json_preserves_order_priorities_and_source(self):
        payload = self.prepare()
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["source"]["description"], self.source.description)
        self.assertEqual(json.loads(json.dumps(payload))["position_requirements"], self.draft)
        self.items[0]["priority"] = "DESIRABLE"
        self.assertEqual(payload["position_requirements"]["requirements"][0]["priority"],
                         "REQUIRED")

    def test_changed_advert_even_if_all_quotes_still_match(self):
        for key in ("title", "description", "field_of_study"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "changed"):
                self.prepare(**{key: getattr(self.source, key) + " revised"})

    def test_wrong_position_or_title(self):
        for key, value in (("position_id", 2), ("position_id", True),
                           ("position_title", "Other")):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.draft[key] = value
                self.prepare()
            self.draft[key] = 1 if key == "position_id" else self.source.title

    def test_empty_set(self):
        self.items.clear()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_blank_fields(self):
        for key in ("description", "source_excerpt", "requirement_id"):
            old = self.items[0][key]
            self.items[0][key] = " "
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.prepare()
            self.items[0][key] = old

    def test_duplicate_id(self):
        self.items[1]["requirement_id"] = "req-001"
        with self.assertRaisesRegex(ValueError, "Duplicate requirement ID"):
            self.prepare()

    def test_duplicate_criterion_with_conflicting_priority(self):
        self.items[1]["description"] = normalize("NFD", " διδακτορικό ")
        with self.assertRaisesRegex(ValueError, "Duplicate criterion"):
            self.prepare()

    def test_duplicate_excerpt(self):
        self.items[1]["source_excerpt"] = self.items[0]["source_excerpt"]
        with self.assertRaisesRegex(ValueError, "Duplicate quotation"):
            self.prepare()

    def test_invented_excerpt(self):
        self.items[1]["source_excerpt"] = "Teaching required"
        with self.assertRaisesRegex(ValueError, "Quotation missing"):
            self.prepare()

    def test_reject_approval_metadata_in_draft(self):
        self.draft["approved_by"] = 42
        with self.assertRaises(ValueError):
            self.prepare()

    def test_invalid_priority_and_category(self):
        for key in ("priority", "category"):
            old = self.items[0][key]
            self.items[0][key] = "UNKNOWN"
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.prepare()
            self.items[0][key] = old
