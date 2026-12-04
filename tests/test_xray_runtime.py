import base64
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch, MagicMock
import xray_runtime as runtime
import proxy_profiles as store
import webapp

UID="6e3d4286-6194-4bf0-877f-347b6af5d450"


class XrayCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.data=Path(self.tmp.name)
        self.old_data,self.old_pass=webapp.DATA,webapp.PASSWORD_FILE
        webapp.DATA=self.data
        webapp.PASSWORD_FILE=self.data/"admin-password.hash"
        webapp.save_admin_password("testpass")
        self.client=webapp.app.test_client()
        self.auth={"Authorization":"Basic "+base64.b64encode(b"admin:testpass").decode()}

    def tearDown(self):
        webapp.DATA,self_pass=self.old_data,self.old_pass
        webapp.PASSWORD_FILE=self_pass
        self.tmp.cleanup()

    def profile(self,link,protocol="vless"):
        p=store.parse_share(link)
        return store.save(self.data,dict(name="Test-1",engine="xray",
              protocol=protocol,address=p["address"],port=p["port"],
              transport=p["transport"],security=p["security"],
              sni=p["sni"],raw=link,remark="",
              ingress_label="test",output_label="Germany"))

    def test_vless_reality_from_share(self):
        raw=f"vless://{UID}@de.example.com:443?security=reality&type=tcp&pbk=AAA_public_key&sid=ab12&sni=front.example.net&fp=chrome#DE"
        pid=self.profile(raw)
        cfg=runtime.build_config([store.detail(self.data,pid)])
        ob=cfg["outbounds"][0]
        self.assertEqual(ob["protocol"],"vless")
        self.assertEqual(ob["streamSettings"]["realitySettings"]["publicKey"],"AAA_public_key")
        self.assertEqual(cfg["inbounds"][0]["port"],runtime.listener_port(pid))
        self.assertEqual(cfg["routing"]["rules"][0]["outboundTag"],f"ems-out-{pid}")
        self.assertEqual(cfg["outbounds"][-1]["protocol"],"blackhole")
        self.assertNotIn('"freedom"',json.dumps(cfg))

    def test_vmess_ws_tls(self):
        obj={"v":"2","ps":"UK","add":"uk.example.com","port":"443",
             "id":UID,"aid":"0","net":"ws","type":"none","host":"www.example.net",
             "path":"/websocket","tls":"tls","sni":"www.example.net"}
        raw="vmess://"+base64.b64encode(json.dumps(obj).encode()).decode()
        pid=self.profile(raw,"vmess")
        ob=runtime.make_outbound(store.detail(self.data,pid))
        self.assertEqual(ob["protocol"],"vmess")
        self.assertEqual(ob["streamSettings"]["wsSettings"]["path"],"/websocket")
        self.assertEqual(ob["streamSettings"]["security"],"tls")

    def test_incomplete_profile_refused_instead_of_direct_fallback(self):
        p={"id":4,"protocol":"vless","engine":"xray","raw":"",
           "address":"de.example.com","port":443}
        with self.assertRaises(ValueError):
            runtime.make_outbound(p)

    def test_paqet_socks_outbound_as_intermediate(self):
        p={"id":9,"protocol":"socks","engine":"paqet",
           "address":"127.0.0.1","port":1090}
        self.assertEqual(runtime.make_outbound(p)["settings"]["servers"][0]["port"],1090)

    def test_web_routes_protected(self):
        self.assertEqual(self.client.get("/admin/xray").status_code,401)
        self.assertEqual(self.client.get("/admin/xray",headers=self.auth).status_code,200)
        self.assertEqual(self.client.post("/admin/xray/start",data={"profiles":["1"]},
              headers=self.auth).status_code,403)
        self.assertEqual(self.client.post("/admin/xray/probe/1",
              headers=self.auth).status_code,403)

    def test_real_validation_requires_core(self):
        raw=f"vless://{UID}@de.example.com:443?security=tls&type=tcp&sni=www.example.com"
        pid=self.profile(raw)
        cfg=runtime.build_config([store.detail(self.data,pid)])
        if Path(runtime.BIN).exists():
            path=runtime.validate(cfg,self.data)
            self.assertTrue(path.exists())
        else:
            with self.assertRaises(RuntimeError):
                runtime.validate(cfg,self.data)


if __name__=="__main__":
    unittest.main()
