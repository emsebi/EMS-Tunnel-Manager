import base64
import sqlite3
import tempfile
import unittest
from pathlib import Path

import webapp
import ingress_routes
import proxy_profiles


class IngressRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.old_data, self.old_password = webapp.DATA, webapp.PASSWORD_FILE
        webapp.DATA = self.data
        webapp.PASSWORD_FILE = self.data / "admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client = webapp.app.test_client()
        self.auth = {"Authorization": "Basic "+base64.b64encode(b"admin:testpass").decode()}
        self.outbound = proxy_profiles.save(self.data, {
            "name": "Germany", "protocol": "vless", "engine": "xray",
            "address": "de.example.net", "port": "443", "transport": "tcp",
            "security": "reality", "sni": "front.example.net", "raw": "",
            "remark": "", "ingress_label": "MikroTik VETH", "output_label": "DE"
        })
        self.values = dict(name="Input-1", marker_type="snat_ip",
                           marker_value="172.32.1.10", profile_id=str(self.outbound),
                           enabled="1", note="First group")

    def tearDown(self):
        webapp.DATA = self.old_data
        webapp.PASSWORD_FILE = self.old_password
        self.temp.cleanup()

    def test_multiple_inputs_one_outbound(self):
        rid1 = ingress_routes.add(self.data, self.values)
        second = dict(self.values, name="Input-2", marker_value="172.32.1.20")
        rid2 = ingress_routes.add(self.data, second)
        self.assertNotEqual(rid1, rid2)
        items = ingress_routes.listing(self.data)
        self.assertEqual(len(items), 2)
        self.assertEqual({x["output_name"] for x in items}, {"Germany"})
        self.assertEqual({x["profile_id"] for x in items}, {self.outbound})
        with self.assertRaises(sqlite3.IntegrityError):
            ingress_routes.add(self.data, self.values)

    def test_validated_markers_and_output_reassignment(self):
        rid = ingress_routes.add(self.data, self.values)
        updated = dict(self.values, marker_type="dscp", marker_value="12",
                       enabled="0", profile_id="")
        ingress_routes.update(self.data, rid, updated)
        record = ingress_routes.detail(self.data, rid)
        self.assertEqual(record["marker_value"], "12")
        self.assertEqual(record["marker_type"], "dscp")
        self.assertEqual(record["enabled"], 0)
        self.assertIsNone(record["profile_id"])
        with self.assertRaises(ValueError):
            ingress_routes.add(self.data, dict(self.values, marker_type="dscp",
                                                marker_value="64"))
        with self.assertRaises((ValueError, LookupError)):
            ingress_routes.add(self.data, dict(self.values, profile_id="999999"))

    def test_deleting_outbound_leaves_unassigned_route(self):
        rid = ingress_routes.add(self.data, self.values)
        proxy_profiles.delete(self.data, self.outbound)
        record = ingress_routes.detail(self.data, rid)
        self.assertIsNone(record["profile_id"])
        self.assertIsNone(ingress_routes.listing(self.data)[0]["output_name"])

    def test_http_crud_and_auth(self):
        self.assertEqual(self.client.get("/admin/inputs").status_code, 401)
        self.assertEqual(self.client.get("/admin/inputs", headers=self.auth).status_code, 200)
        data = dict(self.values, csrf=webapp.CSRF)
        self.assertEqual(self.client.post("/admin/inputs", data=data,
                             headers=self.auth).status_code, 303)
        rid = ingress_routes.listing(self.data)[0]["id"]
        self.assertEqual(self.client.get(f"/admin/inputs/{rid}/edit",
                             headers=self.auth).status_code, 200)
        data["marker_value"] = "172.32.1.21"
        self.assertEqual(self.client.post(f"/admin/inputs/{rid}/edit",
                             data=data, headers=self.auth).status_code, 303)
        self.assertEqual(ingress_routes.detail(self.data,rid)["marker_value"],"172.32.1.21")
        self.assertIn("اجرای موتور", self.client.get("/admin/inputs",
                       headers=self.auth).get_data(as_text=True))
        self.assertEqual(self.client.post(f"/admin/inputs/{rid}/delete",
                    data={"csrf":webapp.CSRF}, headers=self.auth).status_code, 303)
        self.assertEqual(ingress_routes.listing(self.data), [])

    def test_csrf_required(self):
        self.assertEqual(self.client.post("/admin/inputs", data=self.values,
                            headers=self.auth).status_code, 403)

if __name__ == "__main__":
    unittest.main()
