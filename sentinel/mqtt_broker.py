"""A minimal MQTT broker that speaks the real protocol over real TCP.

One thread accepts connections; each client gets its own thread. The broker
keeps the subscription table and any retained messages, and routes every publish
to the clients whose filters match. Messages are delivered to subscribers at
QoS 0 (a broker may downgrade to the smaller of the publish and subscription
QoS); the publisher side still gets its PUBACK for QoS 1.
"""

import socket
import threading

from . import mqtt_packet as mp
from .topics import topic_matches


class _Conn:
    def __init__(self, sock):
        self.sock = sock
        self.client_id = None
        self.filters = []  # list of (filter, qos)
        self._lock = threading.Lock()

    def send(self, data):
        with self._lock:
            self.sock.sendall(data)


class Broker:
    def __init__(self, host="127.0.0.1", port=1883):
        self.host = host
        self.port = port
        self._clients = []
        self._retained = {}  # topic -> payload
        self._lock = threading.Lock()
        self._server = None
        self._running = False

    def start(self):
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.port))
        self.port = self._server.getsockname()[1]  # resolve an ephemeral port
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
        with self._lock:
            for c in self._clients:
                try:
                    c.sock.close()
                except OSError:
                    pass
            self._clients.clear()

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
        try:
            hello = mp.read_packet(sock)
            if not hello or hello.type != mp.CONNECT:
                return
            conn.client_id = hello.client_id
            sock.sendall(mp.encode_connack(False, 0))
            with self._lock:
                self._clients.append(conn)

            while self._running:
                pkt = mp.read_packet(sock)
                if pkt is None or pkt.type == mp.DISCONNECT:
                    break
                if pkt.type == mp.PUBLISH:
                    self._on_publish(conn, pkt)
                elif pkt.type == mp.SUBSCRIBE:
                    self._on_subscribe(conn, pkt)
                elif pkt.type == mp.UNSUBSCRIBE:
                    with self._lock:
                        conn.filters = [(f, q) for (f, q) in conn.filters if f not in pkt.topics]
                    conn.send(mp.encode_unsuback(pkt.packet_id))
                elif pkt.type == mp.PINGREQ:
                    conn.send(mp.encode_pingresp())
        except OSError:
            pass
        finally:
            with self._lock:
                if conn in self._clients:
                    self._clients.remove(conn)
            try:
                sock.close()
            except OSError:
                pass

    def _on_subscribe(self, conn, pkt):
        retained_hits = []
        with self._lock:
            for f, qos in pkt.topics:
                conn.filters.append((f, qos))
            conn.send(mp.encode_suback(pkt.packet_id, [0] * len(pkt.topics)))
            for topic, payload in self._retained.items():
                if any(topic_matches(f, topic) for f, _ in pkt.topics):
                    retained_hits.append((topic, payload))
        for topic, payload in retained_hits:
            try:
                conn.send(mp.encode_publish(topic, payload, qos=0, retain=True))
            except OSError:
                pass

    def _on_publish(self, conn, pkt):
        if pkt.retain:
            with self._lock:
                if pkt.payload:
                    self._retained[pkt.topic] = pkt.payload
                else:
                    self._retained.pop(pkt.topic, None)
        if pkt.qos == 1 and pkt.packet_id is not None:
            conn.send(mp.encode_puback(pkt.packet_id))

        with self._lock:
            targets = [c for c in self._clients
                       if any(topic_matches(f, pkt.topic) for f, _ in c.filters)]
        wire = mp.encode_publish(pkt.topic, pkt.payload, qos=0, retain=False)
        for c in targets:
            try:
                c.send(wire)
            except OSError:
                pass
