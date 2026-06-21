"""HTTP dashboard, REST controls, and Server-Sent Events.

Author: HAMAILI Ahmed-Imad

The browser receives live events through ``/events``. Control endpoints let the
operator inject faults, clear faults, and add or remove devices while the system
keeps running. The server is intentionally based on the Python standard library
so the project remains easy to run on a small machine.
"""

from __future__ import annotations

import json
import os
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
}


class Broadcaster:
    """Fans JSON events out to every connected SSE client."""

    def __init__(self):
        self._queues = set()
        self._lock = threading.Lock()

    def subscribe(self):
        q = queue.Queue(maxsize=2000)
        with self._lock:
            self._queues.add(q)
        return q

    def unsubscribe(self, q) -> None:
        with self._lock:
            self._queues.discard(q)

    def publish(self, event: dict) -> None:
        data = json.dumps(event)
        with self._lock:
            targets = list(self._queues)
        for q in targets:
            try:
                q.put_nowait(data)
            except queue.Full:
                pass


def make_handler(static_dir, broadcaster, runner, meta, add_machine, remove_machine):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                return self._serve_file("index.html")
            if parsed.path in ("/app.js", "/styles.css"):
                return self._serve_file(parsed.path.lstrip("/"))
            if parsed.path == "/events":
                return self._serve_events()
            if parsed.path == "/api/meta":
                return self._json(meta())
            self.send_error(404)

        def do_POST(self):
            parsed = urlparse(self.path)
            body = self._read_json()
            machine = body.get("machine")

            try:
                if parsed.path == "/api/inject" and machine:
                    runner.inject(machine)
                    broadcaster.publish({"type": "status", "machine": machine, "faulting": machine in runner.faulting()})
                    return self._json({"ok": True})
                if parsed.path == "/api/clear" and machine:
                    runner.clear(machine)
                    broadcaster.publish({"type": "status", "machine": machine, "faulting": machine in runner.faulting()})
                    return self._json({"ok": True})
                if parsed.path == "/api/machines" and machine:
                    return self._json(add_machine(machine))
            except ValueError as exc:
                return self._json({"ok": False, "error": str(exc)}, status=400)

            self.send_error(404)

        def do_DELETE(self):
            parsed = urlparse(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "machines":
                try:
                    return self._json(remove_machine(parts[2]))
                except ValueError as exc:
                    return self._json({"ok": False, "error": str(exc)}, status=400)
            self.send_error(404)

        def _read_json(self):
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            try:
                return json.loads(raw or b"{}")
            except ValueError:
                return {}

        def _serve_file(self, name):
            path = os.path.normpath(os.path.join(static_dir, name))
            if not path.startswith(static_dir):
                return self.send_error(403)
            try:
                with open(path, "rb") as f:
                    body = f.read()
            except OSError:
                return self.send_error(404)
            ctype = CONTENT_TYPES.get(os.path.splitext(path)[1], "application/octet-stream")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status=200):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _serve_events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = broadcaster.subscribe()
            try:
                self._send_event(json.dumps({"type": "meta", **meta()}))
                while True:
                    try:
                        data = q.get(timeout=15)
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                        continue
                    self._send_event(data)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                broadcaster.unsubscribe(q)

        def _send_event(self, data):
            self.wfile.write(b"data: " + data.encode("utf-8") + b"\n\n")
            self.wfile.flush()

    return Handler


def start_web(host, port, static_dir, broadcaster, runner, meta, add_machine, remove_machine):
    handler = make_handler(static_dir, broadcaster, runner, meta, add_machine, remove_machine)
    try:
        httpd = ThreadingHTTPServer((host, port), handler)
    except OSError:
        httpd = ThreadingHTTPServer((host, 0), handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd
