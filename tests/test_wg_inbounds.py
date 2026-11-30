import base64
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import webapp
import wg_inbounds
import proxy_profiles


class WireGuardInboundTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=Path(self.temp.name)
        self.old_data,self.old_pwd=webapp.DATA,webapp.PASSWORD_FILE
        webapp.DATA=self.base
        webapp.PASSWORD_FILE=self.base/"admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client=webapp.app.test_client()
        self.header={"Authorization":"Basic "+base64.b64encode(b"admin:testpass").decode()}
        self.output=proxy_profiles.save(self.base,{
           "name":"VLESS-Germany","protocol":"vless","engine":"xray",
           "address":"de.example.net","port":"443","transport":"grpc",
           "security":"reality","sni":"front.example.net","raw":"",
           "remark":"","ingress_label":"MikroTik VETH","output_label":"Germany"
        })
        self.values=dict(name="WG-MikroTik-1",listen_port="51830",
          endpoint_host="10.1.1.5",server_address="10.230.1.1/30",
          client_address="10.230.1.2/30",outbound_profile_id=str(self.output),
          enabled="1",note="MikroTik test")
        self.fake_keys=[("A"*43+"=","B"*43+"="),("C"*43+"=","D"*43+"=")]

    def tearDown(self):
        webapp.DATA,self_p=self.old_data,self.old_pwd
        webapp.PASSWORD_FILE=self_p
        self.temp.cleanup()

    def add(self, values=None):
        with patch.object(wg_inbounds,"keys",side_effect=self.fake_keys):
            return wg_inbounds.create(self.base,values or self.values)

    def test_inbound_and_routeros_export(self):
        id=self.add()
        record=wg_inbounds.detail(self.base,id)
        self.assertEqual(record["outbound_profile_id"],self.output)
        self.assertEqual(wg_inbounds.routing_preview(self.base,id)["outbound"],"VLESS-Germany")
        script=wg_inbounds.routeros_script(self.base,id)
        self.assertIn('endpoint-address=10.1.1.5',script)
        self.assertIn('endpoint-port=51830',script)
        self.assertIn('private-key="'+("C"*43+"=")+'"',script)
        self.assertIn('public-key="'+("B"*43+"=")+'"',script)
        self.assertNotIn('/ip/route/add',script)
        self.assertNotIn("server_private",repr(wg_inbounds.listing(self.base)))
        self.assertEqual(wg_inbounds.listing(self.base)[0]["outbound_name"],"VLESS-Germany")

    def test_many_inbounds_to_same_proxy(self):
        self.add()
        pair=dict(self.values,name="WG-MikroTik-2",listen_port="51831",
              server_address="10.230.2.1/30",client_address="10.230.2.2/30")
        self.add(pair)
        self.assertEqual(len(wg_inbounds.listing(self.base)),2)
        self.assertEqual({x["outbound_profile_id"] for x in wg_inbounds.listing(self.base)},
                         {self.output})
        with self.assertRaises(sqlite3.IntegrityError):
            self.add(pair)

    def test_profile_removed_keeps_inbound(self):
        id=self.add()
        proxy_profiles.delete(self.base,self.output)
        self.assertIsNone(wg_inbounds.detail(self.base,id)["outbound_profile_id"])

    def test_web_auth_and_crud(self):
        self.assertEqual(self.client.get("/admin/wg-inbounds").status_code,401)
        self.assertEqual(self.client.get("/admin/wg-inbounds",headers=self.header).status_code,200)
        values=dict(self.values,csrf=webapp.CSRF)
        with patch.object(wg_inbounds,"keys",side_effect=self.fake_keys):
            resp=self.client.post("/admin/wg-inbounds",data=values,headers=self.header)
        self.assertEqual(resp.status_code,303)
        id=wg_inbounds.listing(self.base)[0]["id"]
        self.assertEqual(self.client.get(f"/admin/wg-inbounds/{id}/export",headers=self.header).status_code,200)
        self.assertEqual(self.client.get(f"/admin/wg-inbounds/{id}/edit",headers=self.header).status_code,200)
        values["name"]="WG-MikroTik-New"
        self.assertEqual(self.client.post(f"/admin/wg-inbounds/{id}/edit",
                         data=values,headers=self.header).status_code,303)
        self.assertEqual(wg_inbounds.detail(self.base,id)["name"],"WG-MikroTik-New")
        self.assertEqual(self.client.post(f"/admin/wg-inbounds/{id}/delete",
            data={"csrf":webapp.CSRF},headers=self.header).status_code,303)
        self.assertEqual(wg_inbounds.listing(self.base),[])

    def test_bad_ip_and_missing_profile(self):
        with self.assertRaises(ValueError):
            wg_inbounds.fields(self.base,dict(self.values,client_address="10.230.9.2/30"))
        with self.assertRaises(LookupError):
            wg_inbounds.fields(self.base,dict(self.values,outbound_profile_id="9999999"))
        self.assertEqual(self.client.post("/admin/wg-inbounds",data=self.values,
                                         headers=self.header).status_code,403)


if __name__=="__main__":
    unittest.main()
