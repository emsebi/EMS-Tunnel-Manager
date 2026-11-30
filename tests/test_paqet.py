import base64
import tempfile
import unittest
from pathlib import Path
import webapp
import paqet_clients as paqet
import proxy_profiles
import wg_inbounds
from unittest.mock import patch


class PaqetUITests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.base=Path(self.temp.name)
        self.old_data,self.old_pwd=webapp.DATA,webapp.PASSWORD_FILE
        webapp.DATA=self.base
        webapp.PASSWORD_FILE=self.base/"admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client=webapp.app.test_client()
        self.header={"Authorization":"Basic "+base64.b64encode(b"admin:testpass").decode()}
        self.values=dict(name="Paqet-Germany",remote_host="203.0.113.15",
              remote_port="9999",local_socks_port="1090",
              interface_name="eth0",local_ip="172.24.0.2",
              gateway_mac="aa:bb:cc:dd:ee:ff",kcp_key="session-secret-example-1234",
              kcp_mode="fast",connections="2",
              server_reference='role: "server"\nlisten:\n  addr: ":9999"')

    def tearDown(self):
        webapp.DATA,self_pwd=self.old_data,self.old_pwd
        webapp.PASSWORD_FILE=self_pwd
        self.temp.cleanup()

    def test_create_maps_socks_outbound_and_masked_list(self):
        pid=paqet.create(self.base,self.values)
        saved=paqet.detail(self.base,pid)
        ref=proxy_profiles.detail(self.base,saved["output_profile_id"])
        self.assertEqual(ref["engine"],"paqet")
        self.assertEqual(ref["protocol"],"socks")
        self.assertEqual(ref["address"],"127.0.0.1")
        self.assertEqual(ref["port"],1090)
        self.assertNotIn("kcp_key",str(paqet.listing(self.base)))
        self.assertNotIn("server_reference",str(paqet.listing(self.base)))
        yaml=paqet.client_yaml(self.base,pid)
        self.assertIn("server:\n  addr: \"203.0.113.15:9999\"",yaml)
        self.assertIn("key: \"session-secret-example-1234\"",yaml)
        self.assertIn('listen: "127.0.0.1:1090"',yaml)
        self.assertIn('router_mac: "aa:bb:cc:dd:ee:ff"',yaml)

    def test_edit_preserves_secret_and_output_id(self):
        pid=paqet.create(self.base,self.values)
        old=paqet.detail(self.base,pid)
        vals=dict(self.values,name="Paqet-Turkey",kcp_key="",
                  local_socks_port="1091")
        paqet.update(self.base,pid,vals)
        after=paqet.detail(self.base,pid)
        self.assertEqual(after["kcp_key"],old["kcp_key"])
        self.assertEqual(after["output_profile_id"],old["output_profile_id"])
        self.assertEqual(proxy_profiles.detail(self.base,old["output_profile_id"])["port"],1091)

    def test_paqet_can_be_selected_as_wg_inbound_outbound(self):
        pid=paqet.create(self.base,self.values)
        output=paqet.detail(self.base,pid)["output_profile_id"]
        with patch.object(wg_inbounds,"keys",side_effect=[
          ("A"*43+"=","B"*43+"="),("C"*43+"=","D"*43+"=")]):
            wid=wg_inbounds.create(self.base,dict(name="WG-MikroTik",
                   endpoint_host="10.1.1.5",listen_port="51830",
                   server_address="10.230.1.1/30",
                   client_address="10.230.1.2/30",
                   outbound_profile_id=str(output),enabled="1",note=""))
        self.assertEqual(wg_inbounds.listing(self.base)[0]["outbound_engine"],"paqet")
        self.assertEqual(wg_inbounds.routing_preview(self.base,wid)["outbound"],"Paqet · Paqet-Germany")
        paqet.delete(self.base,pid)
        self.assertIsNone(wg_inbounds.detail(self.base,wid)["outbound_profile_id"])

    def test_auth_csrf_create_edit_export_delete(self):
        self.assertEqual(self.client.get("/admin/paqet").status_code,401)
        self.assertEqual(self.client.get("/admin/paqet",headers=self.header).status_code,200)
        self.assertEqual(self.client.post("/admin/paqet",headers=self.header,data=self.values).status_code,403)
        values=dict(self.values,csrf=webapp.CSRF)
        response=self.client.post("/admin/paqet",headers=self.header,data=values)
        self.assertEqual(response.status_code,303)
        pid=paqet.listing(self.base)[0]["id"]
        page=self.client.get("/admin/paqet",headers=self.header).data.decode("utf-8")
        self.assertNotIn("session-secret-example-1234",page)
        self.assertEqual(self.client.get(f"/admin/paqet/{pid}/edit",
                          headers=self.header).status_code,200)
        self.assertEqual(self.client.get(f"/admin/paqet/{pid}/config.yaml",
                          headers=self.header).status_code,200)
        values["name"]="Paqet-New"
        values["kcp_key"]=""
        self.assertEqual(self.client.post(f"/admin/paqet/{pid}/edit",
                         data=values,headers=self.header).status_code,303)
        self.assertEqual(paqet.detail(self.base,pid)["name"],"Paqet-New")
        self.assertEqual(self.client.post(f"/admin/paqet/{pid}/delete",
                         data={"csrf":webapp.CSRF},headers=self.header).status_code,303)
        self.assertEqual(paqet.listing(self.base),[])


    def test_import_paqet_server_yaml_and_no_private_ip_overwrite(self):
        yaml='''role: "server"
listen:
  addr: ":9999"
network:
  interface: "eth0"
  ipv4:
    addr: "10.0.0.100:9999"
transport:
  protocol: "kcp"
  conn: 3
  kcp:
    mode: "fast2"
    key: "shared-kcp-secret"
'''
        parsed=paqet.import_server_reference(yaml)
        self.assertEqual(parsed["remote_port"],"9999")
        self.assertEqual(parsed["kcp_key"],"shared-kcp-secret")
        self.assertEqual(parsed["kcp_mode"],"fast2")
        self.assertEqual(parsed["connections"],"3")
        self.assertNotIn("remote_host",parsed)
        values=dict(self.values,csrf=webapp.CSRF,server_reference=yaml,kcp_key="")
        result=self.client.post("/admin/paqet/import",
                      headers=self.header,data=values)
        self.assertEqual(result.status_code,200)
        html=result.data.decode("utf-8")
        self.assertIn('value="shared-kcp-secret"',html)
        self.assertEqual(paqet.listing(self.base),[])
        with self.assertRaises(ValueError):
            paqet.import_server_reference('role: "client"\nserver:\n  addr: "x:99"\n')

    def test_network_autodetect_is_readonly_and_does_not_save(self):
        values=dict(self.values,csrf=webapp.CSRF,kcp_key="")
        with patch.object(paqet,"detect_local_network",return_value={
             "interface_name":"eth1","local_ip":"10.99.99.2","gateway_mac":"aa:bb:cc:dd:ee:ff"}):
            result=self.client.post("/admin/paqet/detect",
                                   headers=self.header,data=values)
        self.assertEqual(result.status_code,200)
        self.assertIn('value="eth1"',result.data.decode("utf-8"))
        self.assertEqual(paqet.listing(self.base),[])

    def test_outbound_page_displays_paqet_as_managed(self):
        paqet.create(self.base,self.values)
        result=self.client.get("/admin/profiles",headers=self.header)
        self.assertEqual(result.status_code,200)
        self.assertIn("تنظیم Paqet",result.data.decode("utf-8"))

    def test_validation_prevents_remote_misconfiguration(self):
        for key,value in (("remote_port","65536"),("local_socks_port","80"),
                          ("connections","257"),("gateway_mac","bad-mac")):
            with self.assertRaises(ValueError):
                paqet.normalized(self.base,dict(self.values,**{key:value}))
        p=paqet.create(self.base,dict(self.values,local_ip="",gateway_mac=""))
        with self.assertRaises(ValueError):
            paqet.client_yaml(self.base,p)


if __name__=="__main__":
    unittest.main()
