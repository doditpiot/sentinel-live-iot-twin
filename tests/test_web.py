"""The dashboard layer: static assets serve, the event stream pushes telemetry,
and injecting a fault over the HTTP API produces an alert on the stream.
"""

import json
import os
import sys
import threading
import time
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sentinel.system import System


class TestDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.system = System(web_port=0).start()
        cls.base = f"http://127.0.0.1:{cls.system.web_port}"
        time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        cls.system.stop()

    def test_static_assets_served(self):
        for path, marker in [("/", b"Sentinel"), ("/app.js", b"EventSource"), ("/styles.css", b"floor-top")]:
            r = urllib.request.urlopen(self.base + path)
            self.assertEqual(r.status, 200)
            self.assertIn(marker, r.read())

    def test_meta_lists_machines(self):
        meta = json.load(urllib.request.urlopen(self.base + "/api/meta"))
        self.assertIn("m1", meta["machines"])
        self.assertGreater(meta["threshold"], 0)


    def test_add_machine_api_updates_meta(self):
        payload = json.dumps({"machine": "m4"}).encode()
        response = urllib.request.urlopen(urllib.request.Request(
            self.base + "/api/machines",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        ))
        result = json.loads(response.read().decode())
        self.assertTrue(result["ok"])
        self.assertIn("m4", result["machines"])

        meta = json.load(urllib.request.urlopen(self.base + "/api/meta"))
        self.assertIn("m4", meta["machines"])

    def test_stream_and_fault_injection(self):
        events = []

        def reader():
            resp = urllib.request.urlopen(self.base + "/events", timeout=6)
            for raw in resp:
                line = raw.decode().strip()
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))

        threading.Thread(target=reader, daemon=True).start()
        time.sleep(0.6)

        # telemetry should already be flowing
        self.assertTrue(any(e["type"] == "telemetry" for e in events))

        # inject a fault via the API and expect an alert for that machine
        urllib.request.urlopen(urllib.request.Request(
            self.base + "/api/inject",
            data=json.dumps({"machine": "m1"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        ))

        deadline = time.time() + 3
        while time.time() < deadline:
            if any(e["type"] == "alert" and e.get("machine") == "m1" for e in events):
                break
            time.sleep(0.05)
        self.assertTrue(any(e["type"] == "alert" and e.get("machine") == "m1" for e in events))


if __name__ == "__main__":
    unittest.main()
