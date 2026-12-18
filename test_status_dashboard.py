import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import requests
import server


class StatusDashboardApiTests(unittest.TestCase):
    def test_missing_local_config_uses_shipped_example(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(server, "BASE", directory):
            example = {"router": {"host": "", "username": "admin", "password": ""},
                       "hosts": [], "ping_targets": {"Games": []}, "dns_presets": []}
            with open(os.path.join(directory, "config.example.json"), "w", encoding="utf-8") as file:
                json.dump(example, file)
            self.assertEqual(server.load_config(), example)

    def run_api(self, callback):
        with tempfile.TemporaryDirectory() as directory, patch.object(server, "BASE", directory):
            httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                callback(f"http://127.0.0.1:{httpd.server_port}", directory)
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join()

    def test_catalog_and_selected_local_samples(self):
        measured = []

        def tcp_ms(host, port):
            measured.append((host, port))
            return 37

        def check(base, directory):
            session = requests.Session()
            existing_marks = [{"name": "Existing", "url": "https://example.com"}]
            with open(os.path.join(directory, "settings.json"), "w", encoding="utf-8") as file:
                json.dump({"marks": existing_marks}, file)
            catalog = session.get(base + "/api/status/resources", timeout=5).json()
            self.assertEqual(catalog["selected"], server.DEFAULT_STATUS_RESOURCE_IDS)
            self.assertTrue(all(item["favicon_url"].endswith("/favicon.ico") for item in catalog["resources"]))
            self.assertEqual(session.post(base + "/api/status/resources", json={"selected": ["dota2", "discord"]},
                                          timeout=5).json()["selected"], ["dota2", "discord"])
            sample = session.get(base + "/api/status/sample?ids=dota2%2Cdiscord", timeout=5).json()
            self.assertEqual([item["id"] for item in sample["items"]], ["dota2", "discord"])
            self.assertTrue(all(item["up"] and item["ms"] == 37 for item in sample["items"]))
            self.assertEqual({host for host, _ in measured}, {"www.dota2.com", "discord.com"})
            with open(os.path.join(directory, "settings.json"), encoding="utf-8") as file:
                saved = json.load(file)
            self.assertEqual(saved["marks"], existing_marks)
            response = session.post(base + "/api/settings",
                                    json={"marks": existing_marks, "news_sources": []}, timeout=5)
            self.assertEqual(response.json(), {"ok": True})
            with open(os.path.join(directory, "settings.json"), encoding="utf-8") as file:
                final = json.load(file)
            self.assertEqual(final["status_resources"], ["dota2", "discord"])
            self.assertEqual(final["marks"], saved["marks"])
            session.close()

        with patch("server.tcp_ms", side_effect=tcp_ms):
            self.run_api(check)

    def test_unknown_resource_is_rejected_without_network_access(self):
        def check(base, _directory):
            response = requests.get(base + "/api/status/sample?ids=localhost", timeout=5)
            self.assertEqual(response.status_code, 400)
            self.assertIn("неизвестный", response.json()["error"])

        with patch("server.tcp_ms") as tcp:
            self.run_api(check)
            tcp.assert_not_called()


if __name__ == "__main__":
    unittest.main()
