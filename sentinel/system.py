"""Runtime wiring for the live Sentinel system.

Author: HAMAILI Ahmed-Imad

This module starts the MQTT broker, the STOMP alert server, the anomaly detector,
the telemetry publisher, and the web dashboard. The dashboard is not a static
mock-up: it observes the same MQTT and STOMP streams as the gateway and exposes
controls that can add devices or inject faults while the system is running.
"""

from __future__ import annotations

import json
import os
import time

from . import stomp
from .detector import GaussianAnomalyDetector
from .gateway import Gateway
from .mqtt_broker import Broker
from .mqtt_client import Client as MqttClient
from .runner import SensorRunner
from .sensors import NORMAL_TEMP, NORMAL_VIB, features, sample_normal
from .web import Broadcaster, start_web

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class System:
    """Complete in-process system used by the dashboard and tests."""

    def __init__(self, machines=("m1", "m2", "m3"), web_host="127.0.0.1", web_port=8000):
        self.initial_machines = list(machines)
        self.web_host = web_host
        self.web_port = web_port

    def start(self):
        """Start every service and return ``self`` for convenient chaining."""

        self.broker = Broker(port=0).start()
        self.stomp_server = stomp.Server(port=0).start()
        self.detector = GaussianAnomalyDetector(contamination=0.01).fit(sample_normal(2000, seed=0))
        self.broadcaster = Broadcaster()

        self.gateway = Gateway(
            self.detector,
            MqttClient("gateway").connect(port=self.broker.port),
            stomp.Client().connect(port=self.stomp_server.port),
            trace_callback=self._publish_trace,
        ).start()

        self.runner = SensorRunner(
            MqttClient("sensors").connect(port=self.broker.port),
            self.initial_machines,
        ).start()

        self._obs_mqtt = MqttClient("dashboard").connect(port=self.broker.port)
        self._obs_mqtt.subscribe("factory/+/telemetry", self._on_telemetry)
        self._obs_stomp = stomp.Client().connect(port=self.stomp_server.port)
        self._obs_stomp.subscribe("/topic/alerts", self._on_alert)

        self.httpd = start_web(
            self.web_host,
            self.web_port,
            WEB_DIR,
            self.broadcaster,
            self.runner,
            self._meta,
            self._add_machine,
            self._remove_machine,
        )
        self.web_port = self.httpd.server_address[1]
        self._publish_trace(
            {
                "type": "trace",
                "event": "system.ready",
                "protocol": "SYSTEM",
                "detail": f"MQTT:{self.broker.port} STOMP:{self.stomp_server.port} HTTP:{self.web_port}",
                "ts": time.time(),
            }
        )
        return self

    def _meta(self):
        machines = self.runner.machines() if hasattr(self, "runner") else list(self.initial_machines)
        return {
            "machines": machines,
            "threshold": round(self.detector.threshold_, 2),
            "faulting": sorted(self.runner.faulting()),
            "normal": {"temperature": NORMAL_TEMP[0], "vibration": NORMAL_VIB[0]},
            "protocols": {
                "mqtt": {"port": self.broker.port, "topic": "factory/+/telemetry"},
                "stomp": {"port": self.stomp_server.port, "destination": "/topic/alerts"},
            },
        }

    def _add_machine(self, machine):
        added = self.runner.add_machine(machine)
        self.broadcaster.publish({"type": "meta", **self._meta()})
        self._publish_trace({
            "type": "trace",
            "event": "device.added" if added else "device.exists",
            "protocol": "SYSTEM",
            "machine": machine,
            "detail": "device added to the MQTT publishing loop" if added else "device already exists",
            "ts": time.time(),
        })
        return {"ok": True, "added": added, **self._meta()}

    def _remove_machine(self, machine):
        removed = self.runner.remove_machine(machine)
        self.broadcaster.publish({"type": "meta", **self._meta()})
        self._publish_trace({
            "type": "trace",
            "event": "device.removed" if removed else "device.missing",
            "protocol": "SYSTEM",
            "machine": machine,
            "detail": "device removed from the MQTT publishing loop" if removed else "device not found",
            "ts": time.time(),
        })
        return {"ok": True, "removed": removed, **self._meta()}

    def _on_telemetry(self, topic, payload):
        try:
            reading = json.loads(payload)
        except ValueError:
            return
        machine = topic.split("/")[1]
        score = self.detector.score(features(reading))
        self.broadcaster.publish({
            "type": "telemetry",
            "machine": machine,
            "temperature": reading["temperature"],
            "vibration": reading["vibration"],
            "score": round(score, 1),
            "threshold": round(self.detector.threshold_, 1),
            "anomaly": score > self.detector.threshold_,
            "topic": topic,
            "ts": time.time(),
        })

    def _on_alert(self, body):
        try:
            alert = json.loads(body)
        except ValueError:
            return
        alert["type"] = "alert"
        alert["ts"] = time.time()
        self.broadcaster.publish(alert)

    def _publish_trace(self, event):
        self.broadcaster.publish(event)

    def stop(self):
        """Stop all background services."""

        for closer in (
            lambda: self.runner.stop(),
            lambda: self._obs_mqtt.disconnect(),
            lambda: self._obs_stomp.disconnect(),
            lambda: self.gateway.mqtt.disconnect(),
            lambda: self.gateway.stomp.disconnect(),
            lambda: self.httpd.shutdown(),
            lambda: self.broker.stop(),
            lambda: self.stomp_server.stop(),
        ):
            try:
                closer()
            except Exception:
                pass
