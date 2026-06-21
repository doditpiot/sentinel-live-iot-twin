# Protocol notes

**Author:** HAMAILI Ahmed-Imad

Sentinel uses MQTT for telemetry, an AI scoring gateway for anomaly detection and STOMP for operator alerts. Keeping each stage visible makes the runtime easier to inspect: raw measurements, scoring decisions and alert frames can be followed from the dashboard.

## MQTT telemetry path

Each machine publishes a JSON reading on its own topic:

```text
factory/<machine_id>/telemetry
```

Example payload:

```json
{
  "machine": "m2",
  "status": "healthy",
  "temperature": 45.2,
  "vibration": 0.31
}
```

The gateway subscribes with a wildcard filter:

```text
factory/+/telemetry
```

This topic layout supports runtime device creation. Adding `m4` from the dashboard starts a publisher on `factory/m4/telemetry`, which is already covered by the gateway subscription.

## AI scoring path

For every MQTT reading, the gateway extracts:

```text
temperature, vibration
```

The detector is a multivariate Gaussian anomaly detector trained on healthy telemetry. The training step learns the normal mean vector, the covariance between temperature and vibration, and a threshold taken from the upper tail of the training scores.

At runtime, the gateway computes a squared Mahalanobis distance. Low scores stay close to the healthy distribution. High scores are far from the baseline after accounting for the relationship between both sensors. This lets the system detect combined drift, such as a machine heating up while vibration rises, even when each value alone could still look plausible.

Decision rule:

```text
score <= threshold -> normal telemetry
score > threshold  -> anomaly alert
```

Default threshold behavior:

```text
contamination = 0.01
threshold = 99th percentile of healthy training scores
```

The dashboard displays the last score, the threshold and the decision so the AI layer can be inspected during normal and faulty runs.

## STOMP alert path

Only abnormal readings are converted into STOMP messages:

```text
SEND /topic/alerts
```

The alert body contains:

```json
{
  "machine": "m3",
  "reading": {
    "temperature": 57.2,
    "vibration": 0.82
  },
  "score": 188.4,
  "threshold": 8.5,
  "reason": "score_above_threshold"
}
```

Normal telemetry stays on MQTT. STOMP carries operator-level events only.

## Dashboard stream

The browser receives Server-Sent Events from the Python web server. The stream contains four event families:

- `meta` for machines, threshold and active faults.
- `telemetry` for live values shown above each machine.
- `trace` for MQTT, AI scoring and STOMP activity.
- `alert` for operator alerts displayed in the alert panel.

The SSE stream is a presentation layer. The monitored path still runs through MQTT and STOMP sockets inside the runtime.
