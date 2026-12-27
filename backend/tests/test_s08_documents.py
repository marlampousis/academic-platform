import unittest
from types import SimpleNamespace
from demo.s08_documents import BRIEFS, RULES, apply_missing, preview


class TestDocuments(unittest.TestCase):
    def setUp(self):
        self.positions = [
            dict(id=i, field_of_study=b["title"], title="Assistant Professor in " + b["title"],
                 created_by=4, positions_available=1, position_status_id=3, description=b["description"])
            for i, b in enumerate(BRIEFS, 4785)]
        self.data = {
            "/_identity": {"database": "academic_platform_s08", "email_enabled": False},
            "/users/me": {"email": "thesis.admin@example.org", "role": {"code": "SUPER_ADMIN"}, "id": 4},
            "/positions/": self.positions,
            "/position-statuses/": [{"id": 3, "code": "OPEN"}],
            "/document-types/": [dict(id=i, code=c, is_active=True) for i, c in enumerate(RULES, 20)],
        }
        self.calls = 0
        self.fail_at = None

    def api(self, method, path, **kwargs):
        if method == "GET":
            return SimpleNamespace(status_code=200, json=lambda: self.data.setdefault(path, []))
        self.assertEqual(method, "POST")
        self.calls += 1
        if self.calls == self.fail_at:
            return SimpleNamespace(status_code=409)
        self.data[path].append(kwargs["json"])
        return SimpleNamespace(status_code=201)

    def test_preview_write_and_repeat(self):
        rows = preview(self.api)
        self.assertEqual(self.calls, 0)
        self.assertEqual(len(rows), 18)
        self.assertEqual(sum(r[4] for r in rows), 9)
        apply_missing(self.api, rows)
        apply_missing(self.api, preview(self.api))
        self.assertEqual(self.calls, 18)
        self.assertTrue(all(r[-1] for r in preview(self.api)))

    def test_recover_partial_save(self):
        self.fail_at = 7
        with self.assertRaises(ValueError):
            apply_missing(self.api, preview(self.api))
        rows = preview(self.api)
        self.assertEqual(sum(r[-1] for r in rows), 6)
        apply_missing(self.api, rows)
        self.assertEqual(self.calls, 19)

    def test_wrong_environment_or_actor(self):
        for path, key, wrong in (("/_identity", "database", "academic_platform"),
                                 ("/_identity", "email_enabled", True),
                                 ("/users/me", "role", {"code": "REVIEWER"})):
            old = self.data[path][key]
            self.data[path][key] = wrong
            with self.assertRaises(ValueError):
                preview(self.api)
            self.data[path][key] = old

    def test_changed_rules_and_conflicts(self):
        rows = preview(self.api)
        current = self.data["/positions/4787/required-documents"]
        current.append(dict(document_type_id=20, is_required=True))
        with self.assertRaises(ValueError):
            apply_missing(self.api, rows)
        current[0]["is_required"] = False
        with self.assertRaises(ValueError):
            preview(self.api)
        self.assertEqual(self.calls, 0)

    def test_duplicate_position_or_wrong_brief(self):
        self.positions.append(self.positions[0])
        with self.assertRaises(ValueError):
            preview(self.api)
        self.positions.pop()
        self.positions[-1]["description"] = "different"
        with self.assertRaises(ValueError):
            preview(self.api)
