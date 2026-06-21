"""A small MQTT client. Connect, publish, and subscribe with a callback.

Subscribing starts a background reader thread that turns incoming PUBLISH packets
into callback calls. Publishing is straightforward; QoS 1 sends a packet id and
the broker answers with PUBACK (which the reader, if running, simply ignores).
"""

import socket
import threading

from . import mqtt_packet as mp
from .topics import topic_matches


class Client:
    def __init__(self, client_id):
        self.client_id = client_id
        self.sock = None
        self._subs = []  # (filter, callback)
        self._send_lock = threading.Lock()
        self._running = False
        self._pid = 0

    def connect(self, host="127.0.0.1", port=1883, timeout=5):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(None)
        self._send(mp.encode_connect(self.client_id))
        ack = mp.read_packet(self.sock)
        if not ack or ack.type != mp.CONNACK or ack.return_code != 0:
            raise ConnectionError("MQTT connection refused")
        return self

    def _send(self, data):
        with self._send_lock:
            self.sock.sendall(data)

    def _next_pid(self):
        self._pid = self._pid % 65535 + 1
        return self._pid

    def publish(self, topic, payload, qos=0, retain=False):
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        pid = self._next_pid() if qos > 0 else None
        self._send(mp.encode_publish(topic, payload, qos=qos, packet_id=pid, retain=retain))

    def subscribe(self, filter_, callback, qos=0):
        self._subs.append((filter_, callback))
        self._send(mp.encode_subscribe(self._next_pid(), [(filter_, qos)]))
        self.loop_start()

    def loop_start(self):
        if self._running:
            return
        self._running = True
        threading.Thread(target=self._read_loop, daemon=True).start()

    def _read_loop(self):
        while self._running:
            try:
                pkt = mp.read_packet(self.sock)
            except OSError:
                break
            if pkt is None:
                break
            if pkt.type == mp.PUBLISH:
                for f, cb in list(self._subs):
                    if topic_matches(f, pkt.topic):
                        cb(pkt.topic, pkt.payload)

    def disconnect(self):
        self._running = False
        try:
            self._send(mp.encode_disconnect())
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass
