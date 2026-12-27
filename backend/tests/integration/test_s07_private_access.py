"""S07.6: real JWT requests against isolated PostgreSQL test records."""
import unittest
from contextlib import ExitStack
from uuid import uuid4
from unittest.mock import patch

from sqlalchemy import text

from db_setup import isolated_api_client
from evaluation_concurrency_fixture import evaluation_concurrency_fixture
from app.core.security import create_access_token


class TestS07PrivateAccess(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        # Close the isolated session before removing the shared workflow fixture.
        fixture = stack.enter_context(evaluation_concurrency_fixture())
        self.client, self.db = stack.enter_context(isolated_api_client())
        self.fx = fixture
        self.application = fixture["application_id"]
        self.profile = self.scalar(
            "SELECT id FROM academic_profiles WHERE user_id=:uid",
            uid=fixture["candidate_id"],
        )
        self.other = self.new_user("CANDIDATE")
        self.scalar(
            "INSERT INTO academic_profiles (user_id) VALUES (:uid) RETURNING id",
            uid=self.other,
        )
        users = {
            "owner": fixture["candidate_id"],
            "assigned": fixture["reviewer_id"],
            "other": self.other,
            "unassigned": self.new_user("REVIEWER"),
            "admin": self.new_user("SUPER_ADMIN"),
        }
        self.users = users
        self.headers = {"guest": {}}
        for actor, uid in users.items():
            token = create_access_token(str(uid))
            self.headers[actor] = {"Authorization": f"Bearer {token}"}

    def scalar(self, sql, **params):
        return self.db.execute(text(sql), params).scalar_one()

    def new_user(self, role):
        return self.scalar(
            """INSERT INTO users (first_name, last_name, email, hashed_password, role_id)
               SELECT 'Test', 'Access', :email, 'disabled', id FROM roles
               WHERE code=:role RETURNING id""",
            email=f"s07-{uuid4().hex}@example.org", role=role,
        )

    def add_degree(self):
        return self.scalar(
            """INSERT INTO degrees (profile_id, degree_type, title, institution_name)
               VALUES (:p, 'PhD', 'Data Science', 'Example University') RETURNING id""",
            p=self.profile,
        )

    def test_direct_profile_and_credential_access(self):
        p = self.profile
        paths = {f"/profiles/{p}": (p, False)}
        for path, sql in [
            ("degrees", None),
            ("publications", "INSERT INTO publications (profile_id, title, citation_count) "
             "VALUES (:p, 'Example paper', 0) RETURNING id"),
            ("research-projects", "INSERT INTO research_projects (profile_id, title) "
             "VALUES (:p, 'Example project') RETURNING id"),
            ("teaching-experience", "INSERT INTO teaching_experience (profile_id, course_title) "
             "VALUES (:p, 'Statistics') RETURNING id"),
        ]:
            item = self.scalar(sql, p=p) if sql else self.add_degree()
            paths[f"/{path}/profile/{p}"] = (item, True)
            if sql:
                paths[f"/{path}/{item}"] = (item, False)

        for path, (expected, collection) in paths.items():
            for actor, headers in self.headers.items():
                with self.subTest(path=path, actor=actor):
                    response = self.client.get(path, headers=headers)
                    if actor == "guest":
                        self.assertIn(response.status_code, (401, 403))
                    elif actor in ("owner", "admin"):
                        self.assertEqual(response.status_code, 200, response.text)
                        body = response.json()
                        rows = body if collection else [body]
                        self.assertIn(expected, [row["id"] for row in rows])
                    else:
                        # Committee access to assigned evidence is a separate API.
                        self.assertEqual(response.status_code, 404, response.text)

    def test_other_candidate_cannot_delete_degree(self):
        degree = self.add_degree()
        sql = "SELECT to_jsonb(d) FROM degrees d WHERE id=:id"
        before = self.scalar(sql, id=degree)
        response = self.client.delete(f"/degrees/{degree}", headers=self.headers["other"])
        self.assertEqual(response.status_code, 403, response.text)
        self.assertEqual(self.scalar(sql, id=degree), before)

    def test_owner_only_application_and_document_routes(self):
        path = f"/applications/{self.application}"
        for url in (path, path + "/documents"):
            for actor, headers in self.headers.items():
                with self.subTest(url=url, actor=actor):
                    response = self.client.get(url, headers=headers)
                    if actor == "guest":
                        self.assertIn(response.status_code, (401, 403))
                    else:
                        expected = 200 if actor == "owner" else 403
                        self.assertEqual(response.status_code, expected, response.text)

    def test_denied_application_delete_preserves_row(self):
        sql = "SELECT to_jsonb(a) FROM applications a WHERE id=:id"
        before = self.scalar(sql, id=self.application)
        for actor in ("other", "assigned", "unassigned", "admin"):
            with self.subTest(actor=actor):
                response = self.client.delete(
                    f"/applications/{self.application}", headers=self.headers[actor]
                )
                self.assertEqual(response.status_code, 403, response.text)
                self.assertEqual(self.scalar(sql, id=self.application), before)

    def document_type(self):
        token = uuid4().hex
        payload = {"name": "S07 " + token, "code": "S07_" + token}
        url = "/document-types/"
        for actor, headers in self.headers.items():
            if actor == "admin":
                continue
            with self.subTest(actor=actor):
                reply = self.client.post(url, json=payload, headers=headers)
                self.assertIn(reply.status_code, (401, 403) if actor == "guest" else (403,))
                self.assertEqual(self.scalar(
                    "SELECT count(*) FROM document_types WHERE code=:code",
                    code=payload["code"]), 0)
        reply = self.client.post(url, json=payload, headers=self.headers["admin"])
        self.assertEqual(reply.status_code, 201, reply.text)
        return reply.json()["id"]

    def test_reference_writes_require_admin_and_preserve_rows(self):
        tid = self.document_type()
        url = f"/document-types/{tid}"
        sql = "SELECT to_jsonb(t) FROM document_types t WHERE id=:id"
        original = self.scalar(sql, id=tid)
        for actor, headers in self.headers.items():
            if actor == "admin":
                continue
            for method, data in [("PUT", {"description": "changed"}), ("DELETE", None)]:
                with self.subTest(actor=actor, method=method):
                    reply = self.client.request(method, url, json=data, headers=headers)
                    self.assertIn(reply.status_code, (401, 403) if actor == "guest" else (403,))
                    self.assertEqual(self.scalar(sql, id=tid), original)
        reply = self.client.put(url, json={"description": "approved"},
                                headers=self.headers["admin"])
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(self.scalar(sql, id=tid)["description"], "approved")

    def test_draft_attachment_ownership_and_denial_state(self):
        tid = self.document_type()
        position = self.scalar("""
            UPDATE applications SET status='DRAFT', submitted_at=NULL
            WHERE id=:id RETURNING position_id
        """, id=self.application)
        self.scalar("""
            INSERT INTO position_required_documents
                (position_id, document_type_id, is_required, created_at)
            VALUES (:p, :t, true, now()) RETURNING id
        """, p=position, t=tid)
        def document(uid):
            return self.scalar("""
                INSERT INTO documents (user_id, file_name, file_path, file_type,
                    document_type_id, upload_status, created_at)
                VALUES (:uid, 'synthetic.pdf', :path, 'application/pdf', :tid, 'UPLOADED', now())
                RETURNING id
            """, uid=uid, path=f"uploads/{uuid4().hex}.pdf", tid=tid)

        def state():
            return self.scalar("""
                SELECT jsonb_build_array(to_jsonb(a), (
                    SELECT jsonb_agg(to_jsonb(d) ORDER BY d.id)
                    FROM application_documents d WHERE d.application_id=a.id
                )) FROM applications a WHERE a.id=:aid
            """, aid=self.application)

        url = f"/applications/{self.application}/documents"
        owner = self.headers["owner"]
        payload = {"document_id": document(self.users["owner"])}
        original = state()
        other_doc = document(self.other)
        reply = self.client.post(url, json={"document_id": other_doc}, headers=owner)
        self.assertEqual(reply.status_code, 403, reply.text)
        self.assertEqual(state(), original)
        for actor, headers in self.headers.items():
            if actor == "owner":
                continue
            with self.subTest(actor=actor, method="POST"):
                reply = self.client.post(url, json=payload, headers=headers)
                self.assertIn(reply.status_code, (401, 403) if actor == "guest" else (403,))
                self.assertEqual(state(), original)
        reply = self.client.post(url, json=payload, headers=owner)
        self.assertEqual(reply.status_code, 201, reply.text)
        link = url + "/" + str(reply.json()["id"])
        attached = state()
        self.assertNotEqual(original, attached)
        for actor, headers in self.headers.items():
            if actor == "owner":
                continue
            with self.subTest(actor=actor, method="DELETE"):
                reply = self.client.delete(link, headers=headers)
                self.assertIn(reply.status_code, (401, 403) if actor == "guest" else (403,))
                self.assertEqual(state(), attached)
        self.assertEqual(self.client.delete(link, headers=owner).status_code, 204)
        self.assertEqual(state(), original)

    @patch("app.evaluation_results.router.send_email")
    def test_committee_reference_and_recording_authority(self, mail):
        cid, aid = self.fx["committee_id"], self.fx["assignment_id"]
        url = f"/evaluation-committees/{cid}/applications/{aid}/result/decision"
        rid = self.scalar("""
            INSERT INTO evaluation_results (committee_application_id, final_score,
                rank_position, decision, created_at, updated_at)
            VALUES (:aid, 80, 1, 'PENDING', now(), now()) RETURNING id
        """, aid=aid)
        sql = "SELECT to_jsonb(r) FROM evaluation_results r WHERE id=:rid"
        original = self.scalar(sql, rid=rid)
        data = {"decision": "SELECTED", "decision_reference": "  Minutes 7/2026  "}
        for actor, headers in self.headers.items():
            if actor == "admin":
                continue
            reply = self.client.put(url, json=data, headers=headers)
            self.assertIn(reply.status_code, (401, 403) if actor == "guest" else (403,))
            self.assertEqual(self.scalar(sql, rid=rid), original)
        admin = self.headers["admin"]
        for invalid in ({"decision": "SELECTED"}, dict(data, decision_reference="  "),
                        dict(data, deciding_committee_id=cid+1), dict(data, decided_by=1)):
            self.assertEqual(self.client.put(url, json=invalid, headers=admin).status_code, 422)
            self.assertEqual(self.scalar(sql, rid=rid), original)
        mail.assert_not_called()
        reply = self.client.put(url, json=data, headers=admin)
        self.assertEqual(reply.status_code, 200, reply.text)
        saved = self.scalar(sql, rid=rid)
        self.assertEqual(saved["decision_reference"], "Minutes 7/2026")
        self.assertEqual(saved["deciding_committee_id"], cid)
        self.assertEqual(saved["decided_by"], self.users["admin"])
        self.assertIsNotNone(saved["decided_at"])
        mail.assert_called_once()
