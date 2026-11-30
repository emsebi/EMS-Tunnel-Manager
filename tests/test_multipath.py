import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import base64

import multipath
import webapp


class MultiTunnelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.old_data = webapp.DATA
        self.old_pass = webapp.PASSWORD_FILE
        webapp.DATA = self.data
        webapp.PASSWORD_FILE = self.data / "admin-password.hash"
        (self.data / "public.key").write_text("TEST_PUBLIC_KEY")
        webapp.save_admin_password("testpass")
        self.header = {"Authorization": "Basic " + base64.b64encode(b"admin:testpass").decode()}
        self.pair = ["A"*43+"=", "B"*43+"="]

    def tearDown(self):
        webapp.DATA = self.old_data
        webapp.PASSWORD_FILE = self.old_pass
        self.temp.cleanup()

    def fake_keypair(self):
        return ("A"*43+"=", "B"*43+"=")

    def test_create_two_tunnels_and_remote_keys(self):
        with patch.object(multipath, "keypair", side_effect=self.fake_keypair):
            a = multipath.init_pair(self.data, name="Germany", host="198.51.100.10",
                    port=51820, local="10.222.1.1/30", remote="10.222.1.2")
            b = multipath.init_pair(self.data, name="Turkey", host="198.51.100.20",
                    port=51820, local="10.222.2.1/30", remote="10.222.2.2")
        self.assertEqual(a["interface"], "wg1")
        self.assertEqual(b["interface"], "wg2")
        self.assertNotEqual(a["listen_port"], b["listen_port"])
        self.assertEqual(len(multipath.profiles(self.data)), 2)
        self.assertIn("PrivateKey", multipath.export_remote(self.data, "wg1"))
        script = multipath.destination_script(self.data, "wg1")
        self.assertIn("wg-quick@wgems1", script)
        self.assertIn("chmod 600 /etc/wireguard/wgems1.conf", script)
        with self.assertRaises(ValueError):
            multipath.init_pair(self.data, name="Germany", host="198.51.100.30",
                  port=51820, local="10.222.3.1/30", remote="10.222.3.2")

    def test_admin_access_and_create_page(self):
        client = webapp.app.test_client()
        self.assertEqual(client.get("/admin/tunnels").status_code, 401)
        self.assertEqual(client.get("/admin/tunnels", headers=self.header).status_code, 200)
        with patch.object(multipath, "keypair", side_effect=self.fake_keypair):
            response = client.post("/admin/tunnels/add", headers=self.header,
                data={"csrf": webapp.CSRF, "name": "Germany", "host":"198.51.100.10",
                      "port":"51820","local":"10.222.1.1/30","remote":"10.222.1.2"})
        self.assertEqual(response.status_code, 303)
        response = client.get("/admin/tunnels/wg1/remote", headers=self.header)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"PrivateKey", response.data)
        resp = client.get("/admin/tunnels/wg1/setup-script", headers=self.header)
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"wg-quick@wgems1", resp.data)

    def test_no_execution_if_stopped(self):
        with patch.object(multipath, "keypair", side_effect=self.fake_keypair):
            multipath.init_pair(self.data, name="Germany", host="198.51.100.10",
                  port=51820, local="10.222.1.1/30", remote="10.222.1.2")
        with patch.object(multipath, "is_up", return_value=False):
            self.assertEqual(multipath.test(self.data,"wg1")["error"],
                             "Tunnel interface is not active")

if __name__ == "__main__":
    unittest.main()
