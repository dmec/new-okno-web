import json
import os
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import requests

import news
import server


RSS = b"""<rss version="2.0"><channel><title>Example</title>
<item><title>First &amp; second</title><link>/article</link><guid>id-1</guid><pubDate>Sat, 28 Nov 2026 10:00:00 GMT</pubDate></item>
<item><title>Duplicate</title><guid>id-1</guid></item>
<item><title>Unsafe link</title><link>javascript:alert(1)</link></item>
</channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom source</title>
<entry><title>New article</title><id>urn:one</id><link href="/story"/><updated>2026-11-28T10:00:00Z</updated></entry></feed>"""


class NewsTests(unittest.TestCase):
    def test_rss_and_atom_entries(self):
        source, items = news.parse_feed(RSS, "https://example.com/feed")
        self.assertEqual(source, "Example")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["id"], "id-1")
        self.assertEqual(items[0]["url"], "https://example.com/article")
        self.assertEqual(items[0]["published"], "2026-11-28T10:00:00+00:00")
        self.assertEqual(items[1]["url"], "")
        source, items = news.parse_feed(ATOM, "https://example.com/feed")
        self.assertEqual((source, items[0]["id"], items[0]["url"]),
                         ("Atom source", "urn:one", "https://example.com/story"))

    def test_rejects_xml_entities_and_utf16(self):
        for content in (b'<!DOCTYPE rss [<!ENTITY x "x">]><rss>&x;</rss>',
                        '<!DOCTYPE rss><rss/>'.encode("utf-16")):
            with self.subTest(content=content), self.assertRaises(news.NewsError):
                news.parse_feed(content, "https://example.com/")

    def test_limits_items(self):
        content = b"<rss><channel>" + b"".join(
            f"<item><title>Item {n}</title></item>".encode() for n in range(25)) + b"</channel></rss>"
        self.assertEqual(len(news.parse_feed(content, "https://example.com/")[1]), 20)

    def test_rejects_unsafe_urls_and_addresses(self):
        for url in ("http://example.com/", "https://user:pass@example.com/", "https://127.0.0.1/",
                    "https://localhost/", "https://example.com:8443/", "https://example.com/\n"):
            with self.subTest(url=url), self.assertRaises(news.NewsError):
                news.news_url(url)
        for address in ("127.0.0.1", "192.168.0.1", "::1", "169.254.169.254", "224.0.0.1"):
            with self.subTest(address=address), patch("news.socket.getaddrinfo", return_value=[
                    (None, None, None, None, (address, 443))]), self.assertRaises(news.NewsError):
                news.public_addresses("example.com")

    def test_discovery_and_explicit_missing_feed(self):
        html = b'<html><head><link rel="alternate" type="application/rss+xml" href="/rss"></head></html>'
        with patch("news.download", side_effect=[("https://example.com/", "text/html", html),
                                                  ("https://example.com/rss", "text/xml", RSS)]) as download:
            result = news.fetch_news("https://example.com/")
        self.assertTrue(result["available"])
        self.assertEqual(download.call_args_list[1].args[0], "https://example.com/rss")
        with patch("news.download", return_value=("https://example.com/", "text/html", b"<html></html>")):
            result = news.fetch_news("https://example.com/")
        self.assertFalse(result["available"])
        self.assertIn("RSS/Atom", result["error"])

    def test_connection_is_pinned_and_redirect_is_revalidated(self):
        response = Mock(status=302, headers={"Location": "https://internal.example/"})
        pool = Mock()
        pool.request.return_value = response
        with patch("news.public_addresses", side_effect=[["93.184.216.34"], news.NewsError("blocked")]), \
                patch("news.urllib3.HTTPSConnectionPool", return_value=pool) as connection:
            with self.assertRaisesRegex(news.NewsError, "blocked"):
                news.download("https://example.com/")
        self.assertEqual(connection.call_args.args[0], "93.184.216.34")
        self.assertEqual(connection.call_args.kwargs["server_hostname"], "example.com")
        self.assertEqual(connection.call_args.kwargs["assert_hostname"], "example.com")
        self.assertEqual(pool.request.call_args.kwargs["headers"]["Host"], "example.com")
        self.assertEqual(connection.call_count, 1)

    def test_large_response_is_rejected(self):
        response = Mock(status=200, headers={"Content-Type": "application/rss+xml"})
        response.stream.return_value = [b"x" * (news.MAX_BYTES + 1)]
        pool = Mock()
        pool.request.return_value = response
        with patch("news.public_addresses", return_value=["93.184.216.34"]), \
                patch("news.urllib3.HTTPSConnectionPool", return_value=pool):
            with self.assertRaisesRegex(news.NewsError, "1 МБ"):
                news.download("https://example.com/")

    def test_compressed_response_is_rejected_before_decompression(self):
        response = Mock(status=200, headers={"Content-Encoding": "gzip"})
        pool = Mock()
        pool.request.return_value = response
        with patch("news.public_addresses", return_value=["93.184.216.34"]), \
                patch("news.urllib3.HTTPSConnectionPool", return_value=pool):
            with self.assertRaisesRegex(news.NewsError, "сжатие"):
                news.download("https://example.com/")
        response.stream.assert_not_called()

    def test_only_saved_sources_can_be_requested(self):
        with tempfile.TemporaryDirectory() as directory:
            with open(os.path.join(directory, "settings.json"), "w", encoding="utf-8") as file:
                json.dump({"news_sources": ["https://example.com/"]}, file)
            httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.object(server, "BASE", directory), patch("server.news.fetch_news", return_value={"available": True}) as fetch:
                    endpoint = f"http://127.0.0.1:{httpd.server_port}/api/news"
                    with requests.Session() as session:
                        session.trust_env = False
                        denied = session.get(endpoint, params={"url": "https://other.example/"}, timeout=5)
                        self.assertEqual(denied.status_code, 400)
                        fetch.assert_not_called()
                        allowed = session.get(endpoint, params={"url": "https://example.com/"}, timeout=5)
                        self.assertTrue(allowed.json()["available"])
                        fetch.assert_called_once_with("https://example.com/")
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join()


if __name__ == "__main__":
    unittest.main()
