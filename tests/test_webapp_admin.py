import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import webapp


class AdminRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_data = webapp.DATA
        self.old_password_file = webapp.PASSWORD_FILE
        self.old_bootstrap_file = webapp.BOOTSTRAP_FILE
        webapp.DATA = Path(self.tmp.name)
        webapp.PASSWORD_FILE = webapp.DATA / "admin-password.hash"
        webapp.BOOTSTRAP_FILE = webapp.DATA / "setup-code"
        (webapp.DATA / "public.key").write_text("TEST_PUBLIC_KEY")

    def tearDown(self):
        webapp.DATA = self.old_data
        webapp.PASSWORD_FILE = self.old_password_file
        webapp.BOOTSTRAP_FILE = self.old_bootstrap_file
        self.tmp.cleanup()

    def test_terminal_reset_persists_new_password(self):
        with patch("builtins.input", return_value="operator"), patch("getpass.getpass", side_effect=["long-new-password-123", "long-new-password-123"]):
            webapp.reset_password_cli()
        self.assertEqual(webapp.admin_username(), "operator")
        self.assertTrue(webapp.password_matches("long-new-password-123"))
        self.assertFalse(webapp.password_matches("EMSebi-Setup-2026"))
        # After second reset old credentials no longer work
        with patch("builtins.input", return_value=""), patch("getpass.getpass", side_effect=["changed-admin-password-456", "changed-admin-password-456"]):
            webapp.reset_password_cli()
        self.assertFalse(webapp.password_matches("long-new-password-123"))
        self.assertTrue(webapp.password_matches("changed-admin-password-456"))
        self.assertEqual(webapp.admin_username(), "operator")

    def test_first_run_setup_code_and_login(self):
        webapp.bootstrap_setup_code()
        code = webapp.BOOTSTRAP_FILE.read_text().strip()
        self.assertGreater(len(code), 16)
        client = webapp.app.test_client()
        page = client.get("/admin")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"First-time admin setup", page.data)
        bad = client.post("/admin/setup", data={
            "csrf": webapp.CSRF, "code": "wrong",
            "new": "my-secure-password-123", "confirm": "my-secure-password-123"})
        self.assertEqual(bad.status_code, 403)
        good = client.post("/admin/setup", data={
            "csrf": webapp.CSRF, "code": code,
            "new": "my-secure-password-123", "confirm": "my-secure-password-123"})
        self.assertEqual(good.status_code, 303)
        self.assertFalse(webapp.BOOTSTRAP_FILE.exists())
        self.assertTrue(webapp.password_matches("my-secure-password-123"))
        webapp.bootstrap_setup_code()
        self.assertFalse(webapp.BOOTSTRAP_FILE.exists())

    def test_legacy_admin_hash_keeps_default_username(self):
        from werkzeug.security import generate_password_hash
        webapp.PASSWORD_FILE.write_text(generate_password_hash("legacy-test-password"))
        self.assertEqual(webapp.admin_username(), "admin")
        self.assertTrue(webapp.password_matches("legacy-test-password"))

    def test_custom_admin_username_auth(self):
        webapp.save_admin_password("custom-test-password", "operator")
        with webapp.app.test_request_context(headers={"Authorization": "Basic b3BlcmF0b3I6Y3VzdG9tLXRlc3QtcGFzc3dvcmQ="}):
            self.assertTrue(webapp.admin_ok())
        with webapp.app.test_request_context(headers={"Authorization": "Basic YWRtaW46Y3VzdG9tLXRlc3QtcGFzc3dvcmQ="}):
            self.assertFalse(webapp.admin_ok())

    def test_update_check_requires_auth(self):
        client = webapp.app.test_client()
        response = client.post("/admin/check-update")
        self.assertEqual(response.status_code, 401)

    def test_update_check_no_install(self):
        webapp.save_admin_password("strong-password-1234")
        import base64
        token = base64.b64encode(b"admin:strong-password-1234").decode()
        with patch.object(webapp, "check_release", return_value=("v0.2.1", "https://github.com/emsebi/EMS-Tunnel-Manager/releases/tag/v0.2.1")):
            response = webapp.app.test_client().post("/admin/check-update",
                data={"csrf": webapp.CSRF},
                headers={"Authorization":"Basic "+token})
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Installation is not automatic yet", response.data)

if __name__ == "__main__":
    unittest.main()
