"""Run the whole pipeline on one machine, over real TCP loopback.

    python demo.py

It starts an MQTT broker and a STOMP server, fits the detector on healthy data,
attaches a gateway (MQTT in, STOMP out) and a monitor (STOMP in), then has three
machines publish telemetry. Machine m3 starts overheating halfway through, and
you'll see the alerts arrive over STOMP.
"""

import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sentinel.mqtt_broker import Broker
from sentinel.mqtt_client import Client as MqttClient
from sentinel import stomp
from sentinel.detector import GaussianAnomalyDetector
from sentinel.sensors import sample_normal, normal_reading, fault_reading
from sentinel.gateway import Gateway


def main():
    broker = Broker(port=0).start()
    stomp_server = stomp.Server(port=0).start()
    print(f"MQTT broker on 127.0.0.1:{broker.port}   |   STOMP server on 127.0.0.1:{stomp_server.port}\n")

    detector = GaussianAnomalyDetector(contamination=0.01).fit(sample_normal(2000, seed=0))
    print(f"scoring: anomaly detector fitted on 2000 healthy readings (threshold {detector.threshold_:.1f})\n")

    # monitor: receives alerts over STOMP
    monitor = stomp.Client().connect(port=stomp_server.port)

    def on_alert(body):
        a = json.loads(body)
        r = a["reading"]
        print(f"   ALERT  {a['machine']}  temp {r['temperature']}C  vib {r['vibration']}g   (anomaly score {a['score']})")

    monitor.subscribe("/topic/alerts", on_alert)

    # gateway: MQTT in -> scoring -> STOMP out
    gateway = Gateway(
        detector,
        MqttClient("gateway").connect(port=broker.port),
        stomp.Client().connect(port=stomp_server.port),
    ).start()
    time.sleep(0.3)

    machines = ["m1", "m2", "m3"]
    pubs = {m: MqttClient(f"machine-{m}").connect(port=broker.port) for m in machines}
    rng = np.random.default_rng(7)
    rounds = 40

    print("machines publishing telemetry over MQTT (m3 starts to overheat at the halfway point):\n")
    for i in range(rounds):
        for m in machines:
            failing = m == "m3" and i >= rounds // 2
            reading = fault_reading(rng, severity=1.0) if failing else normal_reading(rng)
            pubs[m].publish(f"factory/{m}/telemetry", json.dumps(reading))
        time.sleep(0.05)

    time.sleep(0.5)
    print(f"\nprocessed {gateway.seen} readings, raised {gateway.alerts} alerts over STOMP")

    for p in pubs.values():
        p.disconnect()
    gateway.mqtt.disconnect()
    gateway.stomp.disconnect()
    monitor.disconnect()
    broker.stop()
    stomp_server.stop()


if __name__ == "__main__":
    main()
