"""Sentinel — a small IoT telemetry pipeline.

Machines publish telemetry over MQTT, the gateway scores abnormal behavior,
and operator alerts are forwarded over STOMP. The runtime uses TCP sockets for
the protocol path.
"""

from .mqtt_broker import Broker
from .mqtt_client import Client as MqttClient
from . import stomp, mqtt_packet, topics, sensors
from .detector import GaussianAnomalyDetector
from .gateway import Gateway

__all__ = [
    "Broker", "MqttClient", "stomp", "mqtt_packet", "topics", "sensors",
    "GaussianAnomalyDetector", "Gateway",
]
