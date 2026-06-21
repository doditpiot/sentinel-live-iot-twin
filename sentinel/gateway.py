"""MQTT-to-scoring-to-STOMP gateway.

Author: HAMAILI Ahmed-Imad

The gateway is the point where the live communication path becomes visible:
telemetry is received over MQTT, scored by the AI anomaly detector, and alerts
are published over STOMP when the score crosses the learned threshold.
"""

from __future__ import annotations

import json
import time
from typing import Callable, Optional

from .sensors import features

TraceCallback = Optional[Callable[[dict], None]]


class Gateway:
    """Routes MQTT telemetry through AI scoring and emits STOMP alerts."""

    def __init__(
        self,
        detector,
        mqtt_client,
        stomp_client,
        telemetry_filter: str = "factory/+/telemetry",
        alert_dest: str = "/topic/alerts",
        trace_callback: TraceCallback = None,
    ):
        self.detector = detector
        self.mqtt = mqtt_client
        self.stomp = stomp_client
        self.telemetry_filter = telemetry_filter
        self.alert_dest = alert_dest
        self.trace_callback = trace_callback
        self.seen = 0
        self.alerts = 0

    def start(self):
        """Subscribe to telemetry and start processing incoming readings."""

        self.mqtt.subscribe(self.telemetry_filter, self._on_telemetry)
        self._trace("mqtt.subscribe", protocol="MQTT", topic=self.telemetry_filter, detail="gateway subscribed")
        return self

    def _on_telemetry(self, topic, payload):
        try:
            reading = json.loads(payload)
        except (ValueError, TypeError):
            self._trace("mqtt.decode_error", protocol="MQTT", topic=topic, detail="invalid JSON payload")
            return

        self.seen += 1
        machine = topic.split("/")[1] if "/" in topic else topic
        x = features(reading)
        score = self.detector.score(x)
        is_anomaly = score > self.detector.threshold_

        self._trace(
            "mqtt.telemetry",
            protocol="MQTT",
            topic=topic,
            machine=machine,
            detail=f"temperature={reading.get('temperature')} vibration={reading.get('vibration')}",
        )
        self._trace(
            "ai.score",
            protocol="AI",
            machine=machine,
            score=round(score, 2),
            threshold=round(self.detector.threshold_, 2),
            anomaly=is_anomaly,
            detail="Mahalanobis score compared with learned threshold",
        )

        if is_anomaly:
            self.alerts += 1
            alert = {
                "machine": machine,
                "reading": reading,
                "score": round(score, 1),
                "threshold": round(self.detector.threshold_, 1),
                "reason": "score_above_threshold",
            }
            self.stomp.send(self.alert_dest, json.dumps(alert))
            self._trace(
                "stomp.alert",
                protocol="STOMP",
                destination=self.alert_dest,
                machine=machine,
                score=round(score, 2),
                detail="alert frame sent to subscribers",
            )

    def _trace(self, event_type: str, **payload) -> None:
        if not self.trace_callback:
            return
        payload.update({"type": "trace", "event": event_type, "ts": time.time()})
        self.trace_callback(payload)
