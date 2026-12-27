import hashlib
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from demo import s08_evidence as kit


class TestKit(unittest.TestCase):
    def setUp(self):
        self.data = {
            "/_identity": dict(database="academic_platform_s08", email_enabled=False),
            "/users/me": dict(role=dict(code="CANDIDATE"), email="thesis.c01@example.org", id=2),
            "/applications/me": [dict(id=4, status="DRAFT", position_id=8)],
            "/positions/8/required-documents": [dict(document_type_id=5, is_required=True)],
            "/document-types/": [dict(id=5, code="CV", is_active=True)],
            "/documents/me": [], "/applications/4/documents": []}
        self.posts = []

    def api(self, method, path, **kw):
        if method == "GET":
            return SimpleNamespace(status_code=200, json=lambda: self.data[path])
        self.posts.append((path, kw))
        return SimpleNamespace(status_code=201)

    def test_inventory(self):
        self.assertEqual(len(kit.HASHES), 96)
        self.assertNotIn("C04_PHD_DEGREE.pdf", kit.HASHES)

    def test_reject_wrong_candidate_or_content(self):
        for name in ("C02_CV.pdf", "C01_CV.pdf"):
            with self.assertRaises(ValueError):
                kit.save(self.api, 4, name, b"wrong")
        self.assertFalse(self.posts)

    def test_upload_and_attach_once(self):
        with patch.dict(kit.HASHES, {"C01_CV.pdf": hashlib.sha256(b"pdf").hexdigest()}):
            kit.save(self.api, 4, "C01_CV.pdf", b"pdf")
        self.assertEqual(self.posts[0][0], "/documents/upload")
        self.assertEqual(self.posts[0][1]["data"]["document_type_id"], "5")
        self.data["/documents/me"].append(dict(id=9,user_id=2,file_name="C01_CV.pdf",document_type_id=5))
        kit.save(self.api, 4, "C01_CV.pdf")
        self.assertEqual(self.posts[1], ("/applications/4/documents", {"json": {"document_id": 9}}))
        self.data["/applications/4/documents"].append(dict(document_id=9))
        with self.assertRaises(ValueError):
            kit.save(self.api, 4, "C01_CV.pdf")
        self.assertEqual(len(self.posts), 2)

    def test_isolation_and_draft(self):
        for path, key, value in [("/_identity","database","academic_platform"),
                                 ("/_identity","email_enabled",True),
                                 ("/applications/me","status","SUBMITTED")]:
            row = self.data[path] if path == "/_identity" else self.data[path][0]
            with patch.dict(row, {key:value}), self.assertRaises(ValueError):
                kit.inspect_draft(self.api, 4)

    def prepare_links(self):
        from s08_demo import cohort
        records = cohort()[0]["records"]
        for tid, (group, kind, suffix, _) in enumerate(kit.COLLECTIONS, 10):
            self.data["/document-types/"].append(dict(id=tid, code=suffix, is_active=True))
            self.data["/positions/8/required-documents"].append(dict(document_type_id=tid, is_required=True))
            self.data["/documents/me"].append(dict(id=tid,user_id=2,file_name=f"C01_{suffix}.pdf",document_type_id=tid))
            self.data["/applications/4/documents"].append(dict(document_id=tid))
            self.data["/"+group.replace("_","-")+"/me"] = [
                dict(r, id=i) for i,r in enumerate(records[group],1)]
            for i in range(1,len(records[group])+1):
                self.data[f"/documents/evidence/{kind}/{i}"] = []

    def test_links_and_retry(self):
        self.prepare_links()
        plan = kit.link_preview(self.api, 4)
        self.assertEqual(len(plan), 9)
        def api(method, path):
            if method == "PUT":
                url, doc = path.rsplit("/", 1)
                self.data[url].append(int(doc))
                self.posts.append(path)
                return SimpleNamespace(status_code=204)
            return self.api(method, path)
        kit.save_links(api, 4, plan)
        kit.save_links(api, 4, kit.link_preview(api, 4))
        self.assertEqual(len(self.posts), 9)
        self.assertIn("/documents/evidence/publication/4/11", self.posts)

    def test_changed_credential_blocks_save(self):
        self.prepare_links()
        plan = kit.link_preview(self.api, 4)
        self.data["/degrees/me"][0]["end_year"] = 2021
        with self.assertRaises(ValueError):
            kit.save_links(self.api, 4, plan)
        self.assertFalse(self.posts)

    def test_unattached_file_rejected(self):
        self.prepare_links()
        self.data["/applications/4/documents"].pop()
        with self.assertRaises(ValueError):
            kit.link_preview(self.api, 4)

    def test_stale_preview(self):
        self.prepare_links()
        plan = kit.link_preview(self.api, 4)
        self.data["/documents/evidence/degree/1"].append(10)
        with self.assertRaises(ValueError):
            kit.save_links(self.api, 4, plan)
        self.assertFalse(self.posts)
