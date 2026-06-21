# Network and protocol reference

**Author:** HAMAILI Ahmed-Imad

The runtime uses three communication layers: MQTT for telemetry, STOMP for alerts and HTTP/SSE for the dashboard view.

## MQTT

MQTT carries continuous machine measurements. Each machine acts as a publisher and sends JSON payloads to its own topic.

```text
factory/<machine_id>/telemetry
```

The AI gateway subscribes to all machine telemetry with:

```text
factory/+/telemetry
```

This is why a device can be added while the system is running. A new publisher starts sending to `factory/m4/telemetry`, and the gateway already receives it through the wildcard subscription.

## AI gateway

The gateway is both a MQTT subscriber and a STOMP publisher. It does not forward every MQTT message to STOMP. It reads each MQTT payload, computes an anomaly score, then decides whether the reading remains normal telemetry or becomes an operator alert.

```text
MQTT telemetry -> AI score -> decision -> optional STOMP alert
```

## STOMP

STOMP carries operator-level alerts only. When a reading is abnormal, the gateway sends a frame to:

```text
/topic/alerts
```

The operator dashboard subscribes to this destination and displays the alert stream. This separation keeps high-frequency telemetry traffic away from the alert channel.

## HTTP and SSE

HTTP serves the dashboard and exposes control endpoints for adding machines or injecting faults. Server-Sent Events are used to mirror the runtime state into the browser.

SSE event types:

```text
meta
telemetry
trace
alert
```

SSE is not the monitoring protocol. It is a browser presentation channel layered on top of the MQTT, AI scoring and STOMP runtime.
