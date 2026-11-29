import unittest
from unittest.mock import Mock, patch

import requests
import server


class ServiceStatusTests(unittest.TestCase):
    def test_incident_details_and_component_status(self):
        response = Mock(status_code=200)
        response.json.return_value = {
            "page": {"updated_at": "2026-01-02T03:04:05Z"},
            "status": {"indicator": "major"},
            "components": [{"name": "API", "status": "partial_outage"},
                           {"name": "Web", "status": "operational"}],
            "incidents": [{"name": "API issue", "status": "investigating",
                           "updated_at": "2026-01-02T03:00:00Z",
                           "incident_updates": [{"body": "Investigating the cause."}]}],
        }
        with patch("server.requests.get", return_value=response) as get:
            result = server.service_status("discord.com")
        self.assertTrue(result["available"])
        self.assertEqual(result["source"], "Discord Status (официальный)")
        self.assertEqual(result["updated_at"], "2026-01-02T03:04:05Z")
        self.assertTrue(result["checked_at"])
        self.assertEqual(result["incidents"][0]["details"], "Investigating the cause.")
        self.assertEqual(result["components"], [{"name": "API", "status": "partial_outage"}])
        get.assert_called_once_with("https://discordstatus.com/api/v2/summary.json",
                                    timeout=(3, 5), allow_redirects=False)

    def test_no_active_incidents_is_not_a_failure(self):
        response = Mock(status_code=200)
        response.json.return_value = {"page": {}, "status": {"indicator": "none"},
                                      "incidents": [], "components": []}
        with patch("server.requests.get", return_value=response):
            result = server.service_status("discord.com")
        self.assertTrue(result["available"])
        self.assertEqual(result["incidents"], [])
        self.assertEqual(result["indicator"], "none")

    def test_unavailable_or_malformed_source_is_unknown(self):
        for response in (Mock(status_code=403), Mock(status_code=200, json=Mock(return_value={})),
                         Mock(status_code=200, json=Mock(return_value={
                             "page": {}, "status": {}, "incidents": [], "components": []}))):
            with patch("server.requests.get", return_value=response):
                result = server.service_status("discord.com")
            self.assertFalse(result["available"])
            self.assertIn("неизвестны", result["message"])
        with patch("server.requests.get", side_effect=requests.Timeout()):
            self.assertFalse(server.service_status("discord.com")["available"])

    def test_no_arbitrary_or_unavailable_remote_fetch(self):
        with patch("server.requests.get") as get:
            unknown = server.service_status("https://localhost/admin")
            steam = server.service_status("store.steampowered.com")
            get.assert_not_called()
        self.assertFalse(unknown["available"])
        self.assertIsNone(unknown["url"])
        self.assertFalse(steam["available"])
        self.assertIn("неофициальный", steam["source"])

    def test_all_current_services_have_sources(self):
        hosts = ["store.steampowered.com", "api.steampowered.com", "steamcommunity.com",
                 "www.dota2.com", "www.counter-strike.net", "www.faceit.com", "www.epicgames.com",
                 "www.riotgames.com", "www.blizzard.com", "www.ea.com", "www.xbox.com",
                 "www.playstation.com", "discord.com", "www.youtube.com", "telegram.org", "vk.com",
                 "www.instagram.com", "web.whatsapp.com", "www.tiktok.com", "x.com", "www.twitch.tv",
                 "www.facebook.com", "www.reddit.com"]
        self.assertTrue(all(host in server.SERVICE_SOURCES for host in hosts))


if __name__ == "__main__":
    unittest.main()
