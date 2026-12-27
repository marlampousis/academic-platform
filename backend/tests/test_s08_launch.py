"""Offline demo isolation and HTTP contract tests."""
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from s08_launch import BASE, DEMO, HEAD, IDENTITY, check_client, demo_url, verify, verify_login
from s08_demo import accounts


class TestDemoLaunch(unittest.TestCase):
    def test_only_local_test_url_can_supply_connection_settings(self):
        url = MagicMock(host="127.0.0.1", database="academic_platform_test",
                        username="tester", query={}, port=5432)
        url.get_backend_name.return_value = "postgresql"
        demo_url(url)
        url.set.assert_called_once_with(database=DEMO)
        for host, database in (("127.0.0.1", "academic_platform"), ("remote", "academic_platform_test")):
            url.host, url.database = host, database
            with self.assertRaises(SystemExit):
                demo_url(url)

    def test_wrong_database_revision_or_role_fails_closed(self):
        roles = [(p["email"], p["role"]) for p in accounts()]
        for name, revision, users in (("academic_platform", HEAD, roles),
                                      (DEMO, "old", roles), (DEMO, HEAD, roles[:-1]),
                                      (DEMO, HEAD, roles)):
            db = MagicMock()
            db.exec_driver_sql.side_effect = [
                None, SimpleNamespace(scalar_one=lambda: name),
                SimpleNamespace(all=lambda: [(revision,)]), SimpleNamespace(all=lambda: users)
            ]
            if name == DEMO and revision == HEAD and users == roles:
                verify(db)
            else:
                with self.assertRaises(SystemExit):
                    verify(db)
            self.assertEqual(db.exec_driver_sql.call_args_list[0].args[0], "SET TRANSACTION READ ONLY")

    def test_identity_required_before_login(self):
        client = MagicMock()
        client.get.return_value.status_code = 200
        client.get.return_value.json.return_value = dict(IDENTITY, email_enabled=True)
        with self.assertRaises(SystemExit):
            check_client(client)
        client.post.assert_not_called()
        client.get.return_value.json.return_value = IDENTITY
        check_client(client)

    def test_token_and_profile_must_match(self):
        client = MagicMock()
        person = accounts()[24]
        client.post.return_value.status_code = 200
        client.post.return_value.json.return_value = {"access_token": "fake"}
        client.get.return_value.status_code = 200
        profile = {"email": person["email"], "role": {"code": "REVIEWER"}}
        client.get.return_value.json.return_value = profile
        verify_login(client, person, "dummy")
        self.assertEqual(client.post.call_args.args[0], BASE + "/auth/login")
        self.assertEqual(client.get.call_args.args[0], BASE + "/users/me")
        self.assertFalse(client.post.call_args.kwargs["allow_redirects"])
        self.assertEqual(client.get.call_args.kwargs["headers"]["Authorization"], "Bearer fake")
        profile["role"]["code"] = "SUPER_ADMIN"
        with self.assertRaises(SystemExit):
            verify_login(client, person, "dummy")
