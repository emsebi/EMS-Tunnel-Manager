import base64
import tempfile
import unittest
from pathlib import Path
import webapp
import proxy_profiles as profiles


class ProxyProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_data, self.old_password = webapp.DATA, webapp.PASSWORD_FILE
        webapp.DATA = Path(self.temp.name)
        webapp.PASSWORD_FILE = webapp.DATA / "admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client = webapp.app.test_client()
        self.auth = {"Authorization": "Basic "+base64.b64encode(b"admin:testpass").decode()}

    def tearDown(self):
        webapp.DATA,self_password = self.old_data,self.old_password
        webapp.PASSWORD_FILE=self_password
        self.temp.cleanup()

    def test_persistent_crud_and_redacted_listing(self):
        entry = dict(name="test-DE",protocol="vless",engine="xray",address="de.example.net",
            port=443,transport="grpc",security="reality",sni="target.example.net",
            raw="vless://secret-id@de.example.net:443?security=reality",
            remark="Germany",ingress_label="MikroTik VETH",output_label="Tunnel-01")
        pk = profiles.save(webapp.DATA,entry)
        self.assertEqual(len(profiles.listing(webapp.DATA)),1)
        self.assertNotIn("raw",profiles.listing(webapp.DATA)[0])
        entry["name"]="updated-DE"
        profiles.update(webapp.DATA,pk,entry)
        self.assertEqual(profiles.detail(webapp.DATA,pk)["name"],"updated-DE")
        self.assertEqual(profiles.delete(webapp.DATA,pk),1)
        self.assertEqual(len(profiles.listing(webapp.DATA)),0)

    def test_admin_ui_create_and_edit(self):
        self.assertEqual(self.client.get("/admin/profiles").status_code,401)
        self.assertEqual(self.client.get("/admin/profiles",headers=self.auth).status_code,200)
        values={"csrf":webapp.CSRF,"name":"DE","protocol":"vless","engine":"xray",
            "security":"reality","transport":"tcp","address":"de.example.net","port":"443",
            "sni":"example.com","remark":"","raw":"","ingress_label":"MikroTik VETH",
            "output_label":"Tunnel-01"}
        response=self.client.post("/admin/profiles",headers=self.auth,data=values)
        self.assertEqual(response.status_code,303)
        item=profiles.listing(webapp.DATA)[0]
        self.assertEqual(self.client.get(f"/admin/profiles/{item['id']}/edit",
                        headers=self.auth).status_code,200)
        values["name"]="DE-New"
        self.assertEqual(self.client.post(f"/admin/profiles/{item['id']}/edit",
            headers=self.auth,data=values).status_code,303)
        self.assertEqual(profiles.listing(webapp.DATA)[0]["name"],"DE-New")
        self.assertEqual(self.client.post(f"/admin/profiles/{item['id']}/delete",
            headers=self.auth,data={"csrf":webapp.CSRF}).status_code,303)

    def test_vless_link_parsing(self):
        info=profiles.parse_share("vless://secret@de.example.net:443?security=reality&type=grpc&sni=front.net#DE01")
        self.assertEqual(info["security"],"reality")
        self.assertEqual(info["address"],"de.example.net")
        self.assertEqual(info["transport"],"grpc")

    def test_no_fake_link_health(self):
        profiles.save(webapp.DATA, dict(name="DE",protocol="vless",engine="xray",
            address="example.net",port=443,transport="tcp",security="reality",
            sni="example.net",raw="",remark="",
            ingress_label="MikroTik VETH",output_label="Tunnel-01"))
        self.assertIn("تست نشده",self.client.get("/admin/profiles",headers=self.auth).get_data(as_text=True))


if __name__=="__main__":
    unittest.main()
