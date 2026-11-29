import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import requests
import server

try:
    from websockets.sync.client import connect
except ImportError:
    connect = None


CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


class TestHandler(server.Handler):
    reject_theme = False

    def do_GET(self):
        stub = {
            "/api/traffic": {"down": 0, "up": 0},
            "/api/hosts": [],
            "/api/pingtest": {},
            "/api/dnsnow": {"pc": [], "router": []},
            "/api/servers": [],
            "/api/history": {"t": [], "down": [], "up": [], "ping": []},
            "/api/events": [],
            "/api/settings": {},
            "/api/ai": {"providers": [], "presets": [], "active": 0},
        }
        path = self.path.split("?")[0]
        if path in stub:
            return self.send_json(stub[path])
        return super().do_GET()

    def do_POST(self):
        if self.path == "/api/theme" and self.reject_theme:
            return self.send_json({"error": "test failure"}, 500)
        return super().do_POST()


@unittest.skipUnless(CHROME.is_file() and connect, "Headless Chrome or websockets is unavailable")
class ThemeBrowserTests(unittest.TestCase):
    def test_browser_mode(self):
        self.run_scenario("")

    def test_wallpaper_engine_mode(self):
        self.run_scenario("?we=1")

    def run_scenario(self, query):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "static").mkdir()
            shutil.copyfile(Path(server.BASE) / "static" / "index.html", root / "static" / "index.html")
            profile = root / "profile"
            httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            with patch.object(server, "BASE", str(root)), patch.object(server, "PORT", httpd.server_port):
                thread.start()
                proc = subprocess.Popen(
                    [str(CHROME), "--headless=new", "--disable-gpu", "--no-first-run",
                     "--no-default-browser-check", "--disable-background-networking",
                     "--remote-debugging-port=0", "--remote-allow-origins=*",
                     f"--user-data-dir={profile}", "about:blank"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                session = requests.Session()
                session.trust_env = False
                try:
                    port_file = profile / "DevToolsActivePort"
                    for _ in range(150):
                        if port_file.exists():
                            break
                        if proc.poll() is not None:
                            self.fail("Headless Chrome exited before becoming ready")
                        time.sleep(.1)
                    self.assertTrue(port_file.exists(), "Headless Chrome did not start")
                    debug_port = int(port_file.read_text().splitlines()[0])
                    pages = session.get(f"http://127.0.0.1:{debug_port}/json/list", timeout=5).json()
                    ws_url = next(page["webSocketDebuggerUrl"] for page in pages if page["type"] == "page")
                    with connect(ws_url, open_timeout=10, max_size=5 * 1024 * 1024, proxy=None) as ws:
                        next_id = 0

                        def command(method, **params):
                            nonlocal next_id
                            next_id += 1
                            ws.send(json.dumps({"id": next_id, "method": method, "params": params}))
                            while True:
                                result = json.loads(ws.recv(timeout=15))
                                if result.get("id") == next_id:
                                    if "error" in result:
                                        self.fail(str(result["error"]))
                                    return result["result"]

                        def evaluate(expression):
                            result = command("Runtime.evaluate", expression=expression,
                                             awaitPromise=True, returnByValue=True)
                            if "exceptionDetails" in result:
                                self.fail(str(result["exceptionDetails"]))
                            return result["result"].get("value")

                        def wait_for(expression):
                            for _ in range(100):
                                if evaluate(expression):
                                    return
                                time.sleep(.1)
                            self.fail("Timed out waiting for: " + expression)

                        command("Page.enable")

                        def reload():
                            command("Page.reload")
                            while True:
                                event = json.loads(ws.recv(timeout=15))
                                if event.get("method") == "Page.loadEventFired":
                                    break
                            wait_for("document.querySelector('#theme-save') && !document.querySelector('#theme-save').disabled")

                        url = f"http://127.0.0.1:{httpd.server_port}/{query}"
                        command("Page.navigate", url=url)
                        wait_for("document.querySelector('#theme-save') && !document.querySelector('#theme-save').disabled")
                        evaluate("document.querySelector('[data-p=theme]').click()")
                        self.assertTrue(evaluate("document.querySelector('#p-theme').classList.contains('act')"))
                        evaluate("document.querySelectorAll('#chips .chip')[3].click()")
                        self.assertIn("не сохранены", evaluate("document.querySelector('#theme-status').textContent"))
                        self.assertFalse((root / "theme.json").exists())
                        evaluate("document.querySelector('#theme-save').click()")
                        wait_for("document.querySelector('#theme-status').textContent.includes('сохранена на сервере')")
                        self.assertEqual(json.loads((root / "theme.json").read_text(encoding="utf-8"))["accent"], "#ff2bd6")

                        reload()
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#ff2bd6")

                        evaluate("""(() => {
                          const input=document.querySelector('#panel [data-k=accent]');
                          input.value='#ab1234';input.dispatchEvent(new Event('input'));
                        })()""")
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#ab1234")
                        evaluate("document.querySelector('#theme-save').click()")
                        wait_for("document.querySelector('#theme-status').textContent.includes('сохранена на сервере')")
                        reload()
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#ab1234")

                        png = base64.b64encode(base64.b64decode(
                            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l1sAAAAASUVORK5CYII=")).decode()
                        evaluate("""(() => {
                          const bytes=Uint8Array.from(atob('%s'), c=>c.charCodeAt(0));
                          const dt=new DataTransfer();dt.items.add(new File([bytes],'wall.png',{type:'image/png'}));
                          const input=document.querySelector('#bgfile');input.files=dt.files;input.dispatchEvent(new Event('change'));
                        })()""" % png)
                        wait_for("!document.querySelector('#theme-save').disabled && document.querySelector('#theme-status').textContent.includes('не сохранены')")
                        evaluate("document.querySelector('#theme-save').click()")
                        wait_for("document.querySelector('#theme-status').textContent.includes('сохранена на сервере')")
                        image = json.loads((root / "theme.json").read_text(encoding="utf-8"))["bgurl"]
                        self.assertTrue((root / "static" / image.lstrip("/")).exists())
                        reload()
                        self.assertIn(image, evaluate("getComputedStyle(document.documentElement).getPropertyValue('--bgimg')"))

                        evaluate("""(() => {
                          const dt=new DataTransfer();dt.items.add(new File([JSON.stringify({accent:'#123456',bgurl:''})],'theme.json',{type:'application/json'}));
                          const input=document.querySelector('#theme-file');input.files=dt.files;input.dispatchEvent(new Event('change'));
                        })()""")
                        wait_for("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()==='#123456'")
                        evaluate("document.querySelector('#theme-save').click()")
                        wait_for("document.querySelector('#theme-status').textContent.includes('сохранена на сервере')")
                        reload()
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#123456")

                        evaluate("""localStorage.setItem('theme', JSON.stringify({accent:'#ff2bd6'}));
                                    localStorage.setItem('theme.pending', '1')""")
                        reload()
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#123456")
                        self.assertEqual(json.loads((root / "theme.json").read_text(encoding="utf-8"))["accent"], "#123456")
                        self.assertFalse(evaluate("document.querySelector('#theme-restore').hidden"))

                        TestHandler.reject_theme = True
                        evaluate("document.querySelectorAll('#chips .chip')[0].click();document.querySelector('#theme-save').click()")
                        wait_for("document.querySelector('#theme-status').textContent.includes('не сохранена')")
                        self.assertEqual(json.loads((root / "theme.json").read_text(encoding="utf-8"))["accent"], "#123456")
                        TestHandler.reject_theme = False
                        reload()
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#123456")
                        self.assertFalse(evaluate("document.querySelector('#theme-restore').hidden"))
                        evaluate("document.querySelector('#theme-restore').click();document.querySelector('#theme-save').click()")
                        wait_for("document.querySelector('#theme-status').textContent.includes('сохранена на сервере')")
                        reload()
                        self.assertEqual(evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()"), "#0078d4")
                finally:
                    TestHandler.reject_theme = False
                    session.close()
                    proc.terminate()
                    proc.wait(timeout=15)
                    httpd.shutdown()
                    httpd.server_close()
                    thread.join()


if __name__ == "__main__":
    unittest.main()
