import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import policyctl
import multipath


class RoutingTests(unittest.TestCase):
    def test_identity_mapping_is_stable(self):
        self.assertEqual(str(policyctl.identity(1)), "10.250.0.10")
        self.assertEqual(str(policyctl.identity(2)), "10.250.0.20")
        self.assertEqual(policyctl.routing_preview("wg2")["table"], 102)
        with self.assertRaises(ValueError):
            policyctl.slot_from_interface("eth0")

    def test_rule_is_fail_closed_before_activation(self):
        commands=[]
        def fake(*argv):
            commands.append(argv)
            if argv==("ip","-4","rule","show"):
                return ""
            return ""
        with patch.object(policyctl,"command",side_effect=fake):
            policyctl.activate("wg1")
            policyctl.deactivate("wg1")
        self.assertEqual(commands[0],("ip","-4","route","replace","unreachable","default","table","101","metric","427"))
        self.assertIn(("ip","-4","rule","add","from","10.250.0.10/32",
                       "table","101","priority","1101"),commands)
        self.assertIn(("ip","-4","route","replace","default","dev","wg1",
                       "table","101","metric","10"),commands)
        self.assertIn(("ip","-4","rule","show"),commands)
        self.assertIn(("ip","-4","route","del","default","dev","wg1","table","101","metric","10"), commands)

    def test_full_tunnel_configs_and_destination_forwarding(self):
        with tempfile.TemporaryDirectory() as path:
            with patch.object(multipath,"keypair",return_value=("A"*43+"=","B"*43+"=")):
                entry=multipath.init_pair(path,name="T1",host="198.51.100.55",
                    port=51820,local="10.222.1.1/30",remote="10.222.1.2")
            cfg=(Path(path)/"tunnels"/"wg1.conf").read_text()
            remote=multipath.export_remote(path,"wg1")
            self.assertIn("AllowedIPs = 0.0.0.0/0",cfg)
            self.assertIn("10.250.0.10/32",remote)
            self.assertIn("MASQUERADE",remote)
            self.assertFalse(entry["desired_up"])
            script=multipath.destination_script(path,"wg1")
            self.assertIn("ip_forward",script)

    def test_no_ip_rule_when_tunnel_not_created(self):
        with tempfile.TemporaryDirectory() as path:
            with self.assertRaises(ValueError):
                multipath.start(path,"wg1")


if __name__=="__main__":
    unittest.main()
