import base64
import tempfile
import unittest
from pathlib import Path
import webapp
import proxy_profiles
import ingress_routes
import wg_inbounds
from unittest.mock import patch


class TopologyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.data=Path(self.tmp.name)
        self.old_data,self.old_password=webapp.DATA,webapp.PASSWORD_FILE
        webapp.DATA=self.data
        webapp.PASSWORD_FILE=self.data/"admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client=webapp.app.test_client()
        self.auth={"Authorization":"Basic "+base64.b64encode(b"admin:testpass").decode()}
        self.p1=self.profile("Germany","de.example.net")
        self.p2=self.profile("UK","uk.example.net")
        self.i1=ingress_routes.add(self.data,{"name":"Router-A","marker_type":"dscp",
             "marker_value":"12","profile_id":str(self.p1),"enabled":"1","note":""})

    def tearDown(self):
        webapp.DATA=self.old_data
        webapp.PASSWORD_FILE=self.old_password
        self.tmp.cleanup()

    def profile(self,name,host):
        return proxy_profiles.save(self.data,dict(name=name,protocol="vless",
                  engine="xray",transport="tcp",security="tls",address=host,
                  port=443,sni=host,raw="",remark="",ingress_label="VETH",
                  output_label=name))

    def test_map_render_and_save_connection(self):
        self.assertEqual(self.client.get("/admin/topology").status_code,401)
        page=self.client.get("/admin/topology",headers=self.auth)
        self.assertEqual(page.status_code,200)
        html=page.data.decode("utf-8")
        self.assertIn("Germany",html)
        self.assertIn("UK",html)
        self.assertIn("Router-A",html)
        self.assertIn("data-node=\"input\"",html)
        self.assertIn("data-node=\"config\"",html)
        self.assertIn("dragstart",html)
        update=self.client.post("/admin/topology/link",headers=self.auth,data={
            "csrf":webapp.CSRF,"input_key":f"route:{self.i1}",
            "profile_id":str(self.p2)})
        self.assertEqual(update.status_code,303)
        self.assertEqual(ingress_routes.detail(self.data,self.i1)["profile_id"],self.p2)

    def test_rebinding_wireguard_keeps_existing_keys(self):
        with patch.object(wg_inbounds,"keys",side_effect=[
            ("A"*43+"=","B"*43+"="),("C"*43+"=","D"*43+"=")]):
            wid=wg_inbounds.create(self.data,{"name":"WG-Router",
                 "listen_port":51830,"endpoint_host":"10.1.1.5",
                 "server_address":"10.230.1.1/30","client_address":"10.230.1.2/30",
                 "outbound_profile_id":str(self.p1),"enabled":"1","note":""})
        before=wg_inbounds.detail(self.data,wid)
        self.assertEqual(self.client.post("/admin/topology/link",headers=self.auth,data={
            "csrf":webapp.CSRF,"input_key":f"wg:{wid}",
            "profile_id":str(self.p2)}).status_code,303)
        after=wg_inbounds.detail(self.data,wid)
        self.assertEqual(after["outbound_profile_id"],self.p2)
        self.assertEqual(after["client_private"],before["client_private"])
        self.assertEqual(after["server_private"],before["server_private"])

    def test_security_and_invalid_route(self):
        self.assertEqual(self.client.post("/admin/topology/link",headers=self.auth,data={
            "input_key":f"route:{self.i1}","profile_id":str(self.p2)}).status_code,403)
        self.assertEqual(self.client.post("/admin/topology/link",headers=self.auth,data={
            "csrf":webapp.CSRF,"input_key":"other:1","profile_id":str(self.p2)}).status_code,400)
        self.assertEqual(ingress_routes.detail(self.data,self.i1)["profile_id"],self.p1)


if __name__=="__main__":
    unittest.main()
