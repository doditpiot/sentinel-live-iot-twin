"""End to end: telemetry in over MQTT, an alert out over STOMP for a fault, and
silence for a healthy reading. Exercises both protocols and the model together
over real loopback sockets.
"""

import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sentinel.mqtt_broker import Broker
from sentinel.mqtt_client import Client as MqttClient
from sentinel import stomp
from sentinel.detector import GaussianAnomalyDetector
from sentinel.sensors import sample_normal
from sentinel.gateway import Gateway


def wait_until(predicate, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class TestPipeline(unittest.TestCase):
    def test_fault_raises_alert_normal_does_not(self):
        broker = Broker(port=0).start()
        stomp_server = stomp.Server(port=0).start()
        try:
            detector = GaussianAnomalyDetector(contamination=0.01).fit(sample_normal(2000, seed=0))

            alerts = []
            monitor = stomp.Client().connect(port=stomp_server.port)
            monitor.subscribe("/topic/alerts", lambda body: alerts.append(json.loads(body)))

            gateway = Gateway(
                detector,
                MqttClient("gateway").connect(port=broker.port),
                stomp.Client().connect(port=stomp_server.port),
            ).start()

            machine = MqttClient("machine-1").connect(port=broker.port)
            time.sleep(0.4)  # let the gateway's subscription register

            # healthy reading: no alert
            machine.publish("factory/m1/telemetry", json.dumps({"temperature": 45.0, "vibration": 0.30}))
            time.sleep(0.3)
            self.assertEqual(len(alerts), 0)

            # fault reading: one alert, over STOMP, carrying the machine id
            machine.publish("factory/m1/telemetry", json.dumps({"temperature": 62.0, "vibration": 0.85}))
            self.assertTrue(wait_until(lambda: len(alerts) >= 1))
            self.assertEqual(len(alerts), 1)
            self.assertEqual(alerts[0]["machine"], "m1")
            self.assertGreater(alerts[0]["score"], detector.threshold_)

            self.assertEqual(gateway.seen, 2)
            self.assertEqual(gateway.alerts, 1)

            machine.disconnect()
            gateway.mqtt.disconnect()
            gateway.stomp.disconnect()
            monitor.disconnect()
        finally:
            broker.stop()
            stomp_server.stop()


if __name__ == "__main__":
    unittest.main()
