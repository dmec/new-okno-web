import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import requests
import server


class ThemeApiTests(unittest.TestCase):
    def test_theme_and_uploaded_images_survive_server_restart(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(server, "BASE", directory):
            session = requests.Session()
            session.trust_env = False

            def start():
                httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                return httpd, thread, f"http://127.0.0.1:{httpd.server_port}"

            def stop(httpd, thread):
                httpd.shutdown()
                httpd.server_close()
                thread.join()

            httpd, thread, base = start()
            try:
                first = session.post(base + "/api/bgupload", headers={"X-Ext": "png"}, data=b"first", timeout=5).json()["url"]
                second = session.post(base + "/api/bgupload", headers={"X-Ext": "png"}, data=b"second", timeout=5).json()["url"]
                self.assertNotEqual(first, second)
                self.assertEqual(session.get(base + first, timeout=5).content, b"first")
                theme = {"accent": "#abcdef", "bgurl": second, "custom": "сохранено"}
                response = session.post(base + "/api/theme", json=theme, timeout=5)
                self.assertEqual(response.json(), {"ok": True})
                self.assertEqual(session.get(base + "/api/theme", timeout=5).json(), theme)
                invalid = session.post(base + "/api/theme", json=["invalid"], timeout=5)
                self.assertEqual(invalid.status_code, 400)
                self.assertEqual(session.get(base + "/api/theme", timeout=5).json(), theme)
            finally:
                stop(httpd, thread)
            httpd, thread, base = start()
            try:
                self.assertEqual(session.get(base + "/api/theme", timeout=5).json(), theme)
                self.assertEqual(session.get(base + second, timeout=5).content, b"second")
                with open(os.path.join(directory, "theme.json"), encoding="utf-8") as file:
                    self.assertEqual(json.load(file), theme)
            finally:
                stop(httpd, thread)
                session.close()


if __name__ == "__main__":
    unittest.main()
