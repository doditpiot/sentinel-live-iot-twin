# Sentinel IoT Twin

**Author:** HAMAILI Ahmed-Imad

Sentinel IoT Twin is a live monitoring system for a small machine floor. It collects machine telemetry over MQTT, passes every reading through an AI scoring gateway, forwards abnormal events over STOMP, and renders the full runtime path in a browser dashboard.

The anomaly detection layer uses a multivariate Gaussian model fitted on healthy temperature and vibration readings. Each incoming MQTT payload is converted into a feature vector, scored with a squared Mahalanobis distance, then compared with a learned threshold. Normal telemetry stays on MQTT; only high-risk readings become STOMP alert frames for the operator.

The project focuses on the parts that matter in an IoT monitoring chain: device topics, live measurements, AI-based anomaly scoring, gateway decisions, alert routing, protocol traces, runtime device creation, and a clear operator view.

![Sentinel IoT Twin dashboard](docs/screenshots/dashboard-live.png)

## Features

- Live machine telemetry over MQTT topics such as `factory/m1/telemetry`.
- Wildcard gateway subscription with `factory/+/telemetry`.
- AI anomaly scoring based on a Gaussian baseline trained from healthy temperature and vibration readings.
- Squared Mahalanobis distance scoring to detect combined sensor drift instead of simple one-value limits.
- STOMP alert publishing on `/topic/alerts` when the AI score crosses the learned threshold.
- Browser dashboard with the machine floor, live values, protocol trace and alert stream.
- Runtime device creation from the dashboard or REST API.
- Fault injection controls for checking the alert pipeline.
- Self-contained Python runtime with MQTT and STOMP implementations over TCP sockets.
- Unit and integration tests covering packets, topics, STOMP frames, scoring, dashboard events and runtime controls.

## Dashboard

The dashboard shows both the machine state and the communication path. Normal telemetry stays on MQTT. Only high-scoring abnormal readings are sent as STOMP alerts.

![Sentinel IoT Twin alert view](docs/screenshots/dashboard-fault-and-protocol-trace.png)

## Runtime architecture

![Runtime architecture](docs/figures/runtime-architecture.png)

```text
Machine publishers
  -> MQTT broker
  -> Edge gateway
  -> Anomaly scoring
  -> STOMP alert server
  -> Operator dashboard
```

The browser also receives a Server-Sent Events stream from the Python web server. This stream is used for visualization only. The internal monitoring path still runs through MQTT and STOMP sockets.

## Network behavior

The runtime is intentionally split into protocol roles:

| Layer | Role | Runtime behavior |
| --- | --- | --- |
| Machine publisher | MQTT client | Sends JSON telemetry to `factory/<id>/telemetry`. |
| MQTT broker | TCP broker | Routes telemetry topics and wildcard subscriptions. |
| AI gateway | MQTT subscriber + STOMP publisher | Scores every reading and decides whether it is normal or abnormal. |
| STOMP server | Alert broker | Delivers alert frames to subscribers on `/topic/alerts`. |
| Operator dashboard | HTTP + SSE client | Displays telemetry, AI scores, protocol trace and alerts. |

MQTT is used for continuous device measurements. STOMP is used only after the AI gateway has detected an abnormal reading. The dashboard trace panel exposes both paths so the difference between telemetry traffic and alert traffic stays clear.

## Protocol path

![Protocol flow](docs/figures/protocol-flow.png)

### MQTT telemetry

Each machine publishes JSON readings on its own topic:

```text
factory/<machine_id>/telemetry
```

Example:

```json
{
  "machine": "m2",
  "status": "healthy",
  "temperature": 45.2,
  "vibration": 0.31
}
```

The gateway subscribes with:

```text
factory/+/telemetry
```

A new device such as `m4` can be added while the runtime is active because `factory/m4/telemetry` already matches the wildcard subscription.

### AI anomaly scoring

The gateway extracts two features from each reading:

```text
temperature, vibration
```

The detector is fitted on healthy telemetry and learns three values from that baseline:

```text
mean vector, covariance matrix, anomaly threshold
```

At runtime, every MQTT payload is scored with a squared Mahalanobis distance. The score rises when a reading moves away from the healthy operating area, especially when temperature and vibration drift together. This is more useful than a fixed `temperature > X` rule because the detector accounts for how both sensors normally vary together.

The default threshold is learned from the upper tail of the training scores with a `0.01` contamination value. A reading below the threshold is published only as normal telemetry. A reading above the threshold is marked as an anomaly and forwarded as an operator alert.

Example decision path:

```text
MQTT payload -> [temperature, vibration] -> Mahalanobis score -> threshold check -> normal | anomaly
```

The dashboard shows the latest score, the learned threshold, and the current decision so the AI layer is visible instead of hidden behind a generic alert counter.

### STOMP alerts

Only abnormal readings are converted into STOMP messages. This keeps MQTT responsible for raw telemetry and STOMP responsible for operator-level events:

```text
/topic/alerts
```

The alert body contains the machine id, original reading, score, threshold and reason.

## Run locally

### Windows

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python serve.py
```

### Linux or macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 serve.py
```

Open the dashboard:

```text
http://127.0.0.1:8000
```

## Dashboard controls

### Add a device

Use the input at the top-left of the dashboard and enter a device id such as:

```text
m4
```

The same operation is available through the API:

```bash
curl -X POST http://127.0.0.1:8000/api/machines \
  -H "Content-Type: application/json" \
  -d '{"machine":"m4"}'
```

### Inject a fault

Click a machine in the dashboard to switch it to the fault profile. The following readings move away from the healthy baseline, the score rises, and the gateway emits STOMP alerts.

API equivalent:

```bash
curl -X POST http://127.0.0.1:8000/api/inject \
  -H "Content-Type: application/json" \
  -d '{"machine":"m2"}'
```

Clear the fault:

```bash
curl -X POST http://127.0.0.1:8000/api/clear \
  -H "Content-Type: application/json" \
  -d '{"machine":"m2"}'
```

## API reference

| Method | Path | Body | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/meta` | none | Return machines, threshold, faulting devices and protocol endpoints. |
| `POST` | `/api/machines` | `{"machine":"m4"}` | Add a device to the telemetry publishing loop. |
| `DELETE` | `/api/machines/<id>` | none | Remove a device from the telemetry publishing loop. |
| `POST` | `/api/inject` | `{"machine":"m2"}` | Switch a machine to the fault profile. |
| `POST` | `/api/clear` | `{"machine":"m2"}` | Return a machine to the healthy profile. |
| `GET` | `/events` | none | Server-Sent Events stream used by the dashboard. |

More details are available in [`docs/reference/api.md`](docs/reference/api.md).

## Project structure

```text
sentinel/
  mqtt_packet.py      MQTT 3.1.1 packet encoding and decoding
  mqtt_broker.py      threaded MQTT broker with wildcard subscriptions
  mqtt_client.py      minimal MQTT client used by machines and gateway
  stomp.py            STOMP frame handling, server and client
  detector.py         AI anomaly detector based on a Gaussian baseline
  sensors.py          healthy and fault telemetry profiles
  runner.py           runtime machine publisher with add/remove support
  gateway.py          MQTT to AI scoring to STOMP path
  web.py              HTTP API, static files and SSE stream
  system.py           runtime wiring
web/
  index.html          dashboard layout
  app.js              live SVG rendering and controls
  styles.css          dashboard styling
docs/
  figures/            architecture and protocol diagrams
  screenshots/        dashboard screenshots
  notes/              protocol notes
  reference/          API, AI scoring, network and development notes
tests/                unit and integration tests
tools/                repository validation and documentation asset scripts
scripts/              Windows and Linux helpers
```

## Tests and validation

Run the test suite:

```bash
python -m unittest discover -s tests -v
```

Run the repository validator:

```bash
python tools/validate_project.py
```

Current validation status:

```text
21 tests passed
```

The validation script checks required files, repository wording, project metadata, Python syntax and the full test suite.

## Helper scripts

Windows:

```bat
scripts\windows\start.bat
scripts\windows\test.bat
scripts\windows\validate.bat
```

Linux:

```bash
scripts/linux/start.sh
scripts/linux/test.sh
scripts/linux/validate.sh
```

Makefile:

```bash
make run
make test
make validate
make docs
```

## Documentation

- [`docs/notes/protocol.md`](docs/notes/protocol.md) explains the MQTT, AI scoring and STOMP path.
- [`docs/reference/ai-scoring.md`](docs/reference/ai-scoring.md) documents the anomaly detection model, threshold and runtime decision path.
- [`docs/reference/network-protocols.md`](docs/reference/network-protocols.md) documents the MQTT and STOMP responsibilities.
- [`docs/reference/api.md`](docs/reference/api.md) documents the HTTP endpoints and event stream.
- [`docs/reference/development.md`](docs/reference/development.md) lists the local workflow and validation steps.

## Scope

The repository keeps the transport logic small enough to read and test. It does not implement every MQTT or STOMP feature.

Current limits:

- MQTT does not implement TLS, authentication, QoS 2 or persistent sessions.
- STOMP does not implement transactions, receipts or heartbeats.
- The detector is a compact Gaussian model, not a deep-learning model.
- The dashboard is intended for a local operator view, not public internet exposure.

## Repository description

```text
Real-time IoT digital twin with MQTT telemetry, AI anomaly scoring, STOMP alert delivery and a live operator dashboard.
```

## License

MIT
