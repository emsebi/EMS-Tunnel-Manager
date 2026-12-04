import base64
import json
from pathlib import Path
import tempfile
import unittest
import connection_model as model
import proxy_profiles as outputs
import transport_configs as native
import webapp
import xray_runtime

UUID="6e3d4286-6194-4bf0-877f-347b6af5d450"

class SimplePanelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old_data,self.old_pw=webapp.DATA,webapp.PASSWORD_FILE
        webapp.DATA=Path(self.tmp.name)
        webapp.PASSWORD_FILE=webapp.DATA/"admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client=webapp.app.test_client()
        self.auth={"Authorization":"Basic "+base64.b64encode(b"admin:testpass").decode()}
        self.data=webapp.DATA

    def tearDown(self):
        webapp.DATA,webapp.PASSWORD_FILE=self.old_data,self.old_pw
        self.tmp.cleanup()

    def post(self,tab,**fields):
        return self.client.post("/admin/manage/"+tab,headers=self.auth,
            data=dict(csrf=webapp.CSRF,**fields))

    def test_four_sections_and_auth(self):
        self.assertEqual(self.client.get("/admin/manage/users").status_code,401)
        self.assertEqual(self.client.get("/admin",headers=self.auth).location,"/admin/manage/users")
        for tab in ("users","tunnels","outputs","routing"):
            r=self.client.get("/admin/manage/"+tab,headers=self.auth)
            self.assertEqual(r.status_code,200)
            for path in ("users","tunnels","outputs","routing"):
                self.assertIn(("/admin/manage/"+path).encode(),r.data)
        self.assertEqual(self.client.post("/admin/manage/users",headers=self.auth,data={"action":"save_profile"}).status_code,403)

    def test_config_generation_and_endpoint_override(self):
        raw=f"vless://{UUID}@destination.example:443?security=tls&type=tcp"
        self.assertEqual(self.post("outputs",action="save_output",raw=raw,name="DE",
             address="127.0.0.1",port="8443",sni="destination.example").status_code,303)
        oid=outputs.listing(self.data)[0]["id"]
        ob=xray_runtime.make_outbound(outputs.detail(self.data,oid))
        self.assertEqual(ob["settings"]["vnext"][0]["address"],"127.0.0.1")
        self.assertEqual(ob["settings"]["vnext"][0]["port"],8443)
        self.assertEqual(ob["streamSettings"]["tlsSettings"]["serverName"],"destination.example")
        self.assertEqual(self.post("users",action="save_profile",name="VPN",protocol="vless",
            listen="127.0.0.1",port=14000,transport="tcp",security="none",stream="{}").status_code,303)
        pid=model.profiles(self.data)[0]["id"]
        self.assertEqual(self.post("users",action="save_user",name="Alice",connection_id=pid).status_code,303)
        uid=model.users(self.data)[0]["id"]
        model.assign_output(self.data,"profile",pid,oid)
        model.assign_output(self.data,"user",uid,oid)
        cfg=model.compile_xray(self.data)
        self.assertEqual(cfg["outbounds"][0]["protocol"],"blackhole")
        self.assertEqual(cfg["routing"]["rules"][0]["user"],[f"ems-user-{uid}@ems.invalid"])
        self.assertEqual(cfg["routing"]["rules"][1]["inboundTag"],[f"ems-connection-{pid}"])
        self.assertEqual(cfg["inbounds"][0]["settings"]["clients"][0]["id"],model.user_detail(self.data,uid)["uuid"])
        response=self.post("routing",action="export_xray")
        self.assertEqual(response.status_code,200)
        self.assertEqual(json.loads(response.data),cfg)

    def test_paqet_files_saved_and_protected(self):
        f={"kind":"paqet","name":"lab","server_host":"server.example",
           "server_port":"9999","server_ip":"192.0.2.10","client_ip":"192.0.2.20",
           "server_nic":"eth0","client_nic":"eth0","server_mac":"02:00:00:00:00:01",
           "client_mac":"02:00:00:00:00:02","token":"test-only-secret",
           "socks_port":"1080","forwards":"8443=127.0.0.1:443\n9443=127.0.0.1:9443"}
        self.assertEqual(self.post("tunnels",action="create_tunnel",**f).status_code,303)
        t=native.listing(self.data)[0]
        path=native.file_path(self.data,t["id"],"client.yaml")
        cfg=json.loads(path.read_text())
        self.assertEqual(len(cfg["forward"]),2)
        self.assertEqual(cfg["socks5"][0]["listen"],"127.0.0.1:1080")
        self.assertEqual(path.stat().st_mode&0o777,0o600)
        self.assertEqual(self.client.get(f"/admin/manage/tunnels/{t['id']}/client.yaml").status_code,401)
        r=self.client.get(f"/admin/manage/tunnels/{t['id']}/client.yaml",headers=self.auth)
        self.assertEqual(r.status_code,200)
        r.close()
