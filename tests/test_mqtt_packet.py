"""MQTT wire-format round-trips and topic matching."""

import os
import socket
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sentinel import mqtt_packet as mp
from sentinel.topics import topic_matches, valid_filter


def roundtrip(encoded):
    a, b = socket.socketpair()
    try:
        a.sendall(encoded)
        return mp.read_packet(b)
    finally:
        a.close()
        b.close()


class TestPacketCodec(unittest.TestCase):
    def test_connect(self):
        p = roundtrip(mp.encode_connect("sensor-1", keepalive=30))
        self.assertEqual(p.type, mp.CONNECT)
        self.assertEqual(p.client_id, "sensor-1")
        self.assertEqual(p.keepalive, 30)

    def test_connack(self):
        p = roundtrip(mp.encode_connack(False, 0))
        self.assertEqual(p.type, mp.CONNACK)
        self.assertEqual(p.return_code, 0)

    def test_publish_qos0_retain(self):
        p = roundtrip(mp.encode_publish("factory/m1/telemetry", b'{"t":42}', qos=0, retain=True))
        self.assertEqual(p.topic, "factory/m1/telemetry")
        self.assertEqual(p.payload, b'{"t":42}')
        self.assertTrue(p.retain)
        self.assertEqual(p.qos, 0)

    def test_publish_qos1_packet_id(self):
        p = roundtrip(mp.encode_publish("a/b", b"x", qos=1, packet_id=1234))
        self.assertEqual(p.qos, 1)
        self.assertEqual(p.packet_id, 1234)

    def test_subscribe_and_suback(self):
        p = roundtrip(mp.encode_subscribe(7, [("factory/+/telemetry", 0), ("alerts/#", 1)]))
        self.assertEqual(p.packet_id, 7)
        self.assertEqual(p.topics, [("factory/+/telemetry", 0), ("alerts/#", 1)])
        s = roundtrip(mp.encode_suback(7, [0, 1]))
        self.assertEqual(s.topics, [0, 1])

    def test_header_only_packets(self):
        self.assertEqual(roundtrip(mp.encode_pingreq()).type, mp.PINGREQ)
        self.assertEqual(roundtrip(mp.encode_disconnect()).type, mp.DISCONNECT)

    def test_multibyte_remaining_length(self):
        # payload > 127 bytes forces the variable-length field across a byte boundary
        p = roundtrip(mp.encode_publish("t", b"P" * 300, qos=0))
        self.assertEqual(p.payload, b"P" * 300)


class TestTopicMatching(unittest.TestCase):
    def test_plus_wildcard(self):
        self.assertTrue(topic_matches("factory/+/telemetry", "factory/m1/telemetry"))
        self.assertFalse(topic_matches("factory/+/telemetry", "factory/m1/door"))
        self.assertFalse(topic_matches("factory/+/telemetry", "factory/m1/sub/telemetry"))

    def test_hash_wildcard(self):
        self.assertTrue(topic_matches("factory/#", "factory"))
        self.assertTrue(topic_matches("factory/#", "factory/m1/telemetry"))
        self.assertTrue(topic_matches("#", "anything/at/all"))

    def test_exact(self):
        self.assertTrue(topic_matches("a/b/c", "a/b/c"))
        self.assertFalse(topic_matches("a/b", "a/b/c"))

    def test_valid_filter(self):
        self.assertTrue(valid_filter("factory/+/telemetry"))
        self.assertTrue(valid_filter("factory/#"))
        self.assertFalse(valid_filter("factory/#/more"))  # # must be last
        self.assertFalse(valid_filter("factory/a+b"))      # + must be a whole level


if __name__ == "__main__":
    unittest.main()
