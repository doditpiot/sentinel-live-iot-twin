"""STOMP 1.2 over real TCP: frames, a small server, and a client.

STOMP is a text protocol, which is why it's so much shorter than the MQTT side.
A frame is a command line, some `key:value` headers, a blank line, the body, and
a NUL terminator:

    SEND\n
    destination:/topic/alerts\n
    \n
    {"machine": "m1"}\x00

The server routes a SEND to every client subscribed to that destination, wrapping
it in a MESSAGE frame. Header-value escaping and heartbeats aren't implemented;
the bodies here are plain JSON with no embedded NULs.
"""

import itertools
import socket
import threading
from dataclasses import dataclass, field


@dataclass
class Frame:
    command: str
    headers: dict = field(default_factory=dict)
    body: str = ""


def serialize(frame):
    out = [frame.command]
    for k, v in frame.headers.items():
        out.append(f"{k}:{v}")
    return ("\n".join(out) + "\n\n" + frame.body + "\x00").encode("utf-8")


def parse(raw):
    text = raw.decode("utf-8")
    head, _, body = text.partition("\n\n")
    lines = head.split("\n")
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers.setdefault(k, v)
    return Frame(lines[0], headers, body)


class FrameReader:
    """Pulls complete NUL-terminated frames out of a socket byte stream."""

    def __init__(self, sock):
        self.sock = sock
        self.buf = b""

    def read(self):
        while b"\x00" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                return None
            self.buf += chunk
        raw, self.buf = self.buf.split(b"\x00", 1)
        raw = raw.lstrip(b"\r\n")  # ignore inter-frame newlines / heartbeats
        if not raw:
            return self.read()
        return parse(raw)


class _Conn:
    def __init__(self, sock):
        self.sock = sock
        self._lock = threading.Lock()

    def send(self, frame):
        with self._lock:
            self.sock.sendall(serialize(frame))


class Server:
    def __init__(self, host="127.0.0.1", port=61613):
        self.host = host
        self.port = port
        self._subs = []  # list of (conn, destination, subscription_id)
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._server = None
        self._running = False

    def start(self):
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.port))
        self.port = self._server.getsockname()[1]
        self._server.listen(64)
        self._server.settimeout(0.3)
        self._running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()
        return self

    def stop(self):
        self._running = False
        try:
            self._server.close()
        except OSError:
            pass

    def _accept_loop(self):
        while self._running:
            try:
                sock, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(sock,), daemon=True).start()

    def _handle(self, sock):
        conn = _Conn(sock)
        reader = FrameReader(sock)
        try:
            hello = reader.read()
            if not hello or hello.command not in ("CONNECT", "STOMP"):
                return
            conn.send(Frame("CONNECTED", {"version": "1.2", "server": "sentinel"}))
            while self._running:
                frame = reader.read()
                if frame is None or frame.command == "DISCONNECT":
                    break
                if frame.command == "SUBSCRIBE":
                    with self._lock:
                        self._subs.append((conn, frame.headers.get("destination"), frame.headers.get("id", "0")))
                elif frame.command == "SEND":
                    self._route(frame)
        except OSError:
            pass
        finally:
            with self._lock:
                self._subs = [s for s in self._subs if s[0] is not conn]
            try:
                sock.close()
            except OSError:
                pass

    def _route(self, frame):
        dest = frame.headers.get("destination")
        with self._lock:
            targets = [(conn, subid) for (conn, d, subid) in self._subs if d == dest]
        for conn, subid in targets:
            msg = Frame("MESSAGE", {
                "subscription": subid,
                "message-id": str(next(self._ids)),
                "destination": dest,
                "content-type": frame.headers.get("content-type", "text/plain"),
            }, frame.body)
            try:
                conn.send(msg)
            except OSError:
                pass


class Client:
    def __init__(self):
        self.sock = None
        self._subs = []  # (destination, callback)
        self._send_lock = threading.Lock()
        self._running = False
        self._sub_ids = itertools.count(1)

    def connect(self, host="127.0.0.1", port=61613, timeout=5):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(None)
        self._reader = FrameReader(self.sock)
        self._send(Frame("CONNECT", {"accept-version": "1.2", "host": host}))
        ack = self._reader.read()
        if not ack or ack.command != "CONNECTED":
            raise ConnectionError("STOMP connection refused")
        return self

    def _send(self, frame):
        with self._send_lock:
            self.sock.sendall(serialize(frame))

    def send(self, destination, body, content_type="application/json"):
        self._send(Frame("SEND", {"destination": destination, "content-type": content_type}, body))

    def subscribe(self, destination, callback):
        self._subs.append((destination, callback))
        sub_id = str(next(self._sub_ids))
        self._send(Frame("SUBSCRIBE", {"destination": destination, "id": sub_id, "ack": "auto"}))
        if not self._running:
            self._running = True
            threading.Thread(target=self._read_loop, daemon=True).start()

    def _read_loop(self):
        while self._running:
            try:
                frame = self._reader.read()
            except OSError:
                break
            if frame is None:
                break
            if frame.command == "MESSAGE":
                dest = frame.headers.get("destination")
                for d, cb in list(self._subs):
                    if d == dest:
                        cb(frame.body)

    def disconnect(self):
        self._running = False
        try:
            self._send(Frame("DISCONNECT"))
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
