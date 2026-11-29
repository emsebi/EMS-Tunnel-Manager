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
        webapp.DATA = Path(self.tmp.name)
        webapp.PASSWORD_FILE = webapp.DATA / "admin-password.hash"
        (webapp.DATA / "public.key").write_text("TEST_PUBLIC_KEY")

    def tearDown(self):
        webapp.DATA = self.old_data
        webapp.PASSWORD_FILE = self.old_password_file
        self.tmp.cleanup()

    def test_terminal_reset_persists_new_password(self):
        with patch("getpass.getpass", side_effect=["long-new-password-123", "long-new-password-123"]):
            webapp.reset_password_cli()
        self.assertTrue(webapp.password_matches("long-new-password-123"))
        self.assertFalse(webapp.password_matches(webapp.DEFAULT_PASSWORD))
        # After second reset old credentials no longer work
        with patch("getpass.getpass", side_effect=["changed-admin-password-456", "changed-admin-password-456"]):
            webapp.reset_password_cli()
        self.assertFalse(webapp.password_matches("long-new-password-123"))
        self.assertTrue(webapp.password_matches("changed-admin-password-456"))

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
