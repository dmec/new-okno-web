import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import server


class DnsTests(unittest.TestCase):
    def test_multiple_providers_and_gateway(self):
        presets = [{"name": "Cloudflare", "servers": ["1.1.1.1", "1.0.0.1", "2606:4700:4700::1111"]},
                   {"name": "Google", "servers": ["8.8.8.8"]}]
        actual = server.describe_dns(["192.168.0.1", "1.0.0.1", "8.8.8.8", "2606:4700:4700::1111",
                                      "9.9.9.9", "192.168.0.2"], presets, "192.168.0.1")
        self.assertEqual([x["provider"] for x in actual],
                         ["Локальный DNS роутера (прокси)", "Cloudflare", "Google", "Cloudflare",
                          "Провайдер неизвестен", "Локальный DNS, провайдер неизвестен"])

    def test_snapshot_handles_single_and_multiple_servers_and_errors(self):
        for addresses in (["1.1.1.1"], ["192.168.0.1", "2606:4700:4700::1111"], []):
            output = json.dumps({"adapter": "Ethernet", "gateway": "192.168.0.1", "servers": addresses})
            with patch("server.subprocess.run", return_value=SimpleNamespace(stdout=output)):
                self.assertEqual(server.pc_dns_snapshot()["servers"], addresses)
        with patch("server.subprocess.run", side_effect=subprocess.TimeoutExpired("powershell", 15)):
            self.assertIn("error", server.pc_dns_snapshot())

    def test_router_missing_credentials_or_wrong_gateway_never_connects(self):
        from tplinkrouterc6u import TplinkRouterProvider
        with patch.object(TplinkRouterProvider, "get_client_safe") as connect:
            missing = server.router_upstream_dns({"router": {"host": "http://192.168.0.1", "password": ""}}, "192.168.0.1")
            wrong = server.router_upstream_dns({"router": {"host": "http://192.168.0.2", "password": "private"}}, "192.168.0.1")
            self.assertIn("config.json", missing["error"])
            self.assertIn("не совпадает", wrong["error"])
            connect.assert_not_called()

    def test_router_reads_wan_dns_and_logs_out(self):
        from tplinkrouterc6u import TplinkRouterProvider
        status = SimpleNamespace(lan_ipv4_ipaddr="192.168.0.1", wan_ipv4_pridns="1.1.1.1", wan_ipv4_snddns="8.8.8.8")
        client = Mock()
        client.get_ipv4_status.return_value = status
        cfg = {"router": {"host": "http://192.168.0.1", "password": "private"}}
        with patch.object(TplinkRouterProvider, "get_client_safe", return_value=client):
            self.assertEqual(server.router_upstream_dns(cfg, "192.168.0.1")["servers"], ["1.1.1.1", "8.8.8.8"])
            client.logout.assert_called_once()
            status.lan_ipv4_ipaddr = "192.168.0.2"
            self.assertIn("не совпадает", server.router_upstream_dns(cfg, "192.168.0.1")["error"])
            status.lan_ipv4_ipaddr = "192.168.0.1"
            status.wan_ipv4_pridns = "0.0.0.0"
            status.wan_ipv4_snddns = None
            self.assertIn("не сообщил", server.router_upstream_dns(cfg, "192.168.0.1")["error"])

    def test_router_errors_do_not_expose_secrets(self):
        from tplinkrouterc6u import TplinkRouterProvider
        cfg = {"router": {"host": "http://192.168.0.1", "password": "private"}}
        with patch.object(TplinkRouterProvider, "get_client_safe", side_effect=RuntimeError("private")):
            result = server.router_upstream_dns(cfg, "192.168.0.1")
            self.assertNotIn("private", result["error"])
            self.assertEqual(result["servers"], [])

    def test_dns_now_keeps_pc_and_router_separate(self):
        cfg = {"dns_presets": [{"name": "Cloudflare", "servers": ["1.1.1.1"]}]}
        pc = {"adapter": "Ethernet", "gateway": "192.168.0.1", "servers": ["192.168.0.1"]}
        with patch("server.load_config", return_value=cfg), patch("server.pc_dns_snapshot", return_value=pc), \
             patch("server.router_upstream_dns", return_value={"servers": ["1.1.1.1"], "error": None}):
            result = server.dns_now()
        self.assertIn("прокси", result["pc"][0]["provider"])
        self.assertEqual(result["router"][0]["provider"], "Cloudflare")


if __name__ == "__main__":
    unittest.main()
