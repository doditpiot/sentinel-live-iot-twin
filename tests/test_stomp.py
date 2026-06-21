"""STOMP frame round-trips and a server/client exchange over real TCP."""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sentinel import stomp


def wait_until(predicate, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class TestFrames(unittest.TestCase):
    def test_roundtrip(self):
        f = stomp.Frame("SEND", {"destination": "/topic/alerts", "content-type": "application/json"}, '{"x":1}')
        back = stomp.parse(stomp.serialize(f).rstrip(b"\x00"))
        self.assertEqual(back.command, "SEND")
        self.assertEqual(back.headers["destination"], "/topic/alerts")
        self.assertEqual(back.body, '{"x":1}')


class TestServerClient(unittest.TestCase):
    def test_send_reaches_subscriber(self):
        server = stomp.Server(port=0).start()
        try:
            got = []
            sub = stomp.Client().connect(port=server.port)
            sub.subscribe("/topic/alerts", lambda body: got.append(body))
            time.sleep(0.2)

            pub = stomp.Client().connect(port=server.port)
            pub.send("/topic/alerts", '{"machine":"m1"}')
            pub.send("/topic/other", "ignored")  # different destination

            wait_until(lambda: len(got) >= 1)
            self.assertEqual(got, ['{"machine":"m1"}'])

            pub.disconnect()
            sub.disconnect()
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
